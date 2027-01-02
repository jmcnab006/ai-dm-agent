"""Regression tests for restart-safe, exactly-once pending effect processing."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from engines.combat.persistent_effects import (
    add_effect, pending_effect_events, resolve_effect_event, tick_effects,
)
from state_manager import Character, Combatant, CombatState, PartyState
from tools import execute_tool


class EffectEventQueueTests(unittest.TestCase):
    def setUp(self):
        self.caster = Combatant(name="Eryn", initiative=20, hp=30, max_hp=30, ac=12, is_player=True)
        self.target = Combatant(name="Mara", initiative=10, hp=40, max_hp=40, ac=15, is_player=True)
        self.monster = Combatant(name="Ghoul", initiative=5, hp=40, max_hp=40, ac=12, is_player=False)
        self.combat = CombatState(active=True, round_num=1, turn_index=1,
            order=[self.caster, self.target, self.monster])
        self.party = PartyState(current_node="room", combat=self.combat,
            characters=[Character(name="Mara", **{"class": "Fighter"}, hp=40, max_hp=40, ac=15)])
        self.saves = 0
        self.state = SimpleNamespace(party=self.party, save_party=self._save)

    def _save(self):
        self.saves += 1

    def test_recurring_event_unique_each_round_and_no_duplicate_tick(self):
        add_effect(self.combat, self.target, name="Flame aura", source="spell",
                   trigger_at="end", damage={"type": "fire", "amount": None})
        first = tick_effects(self.state, self.target, "end")
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["type"], "effect_damage_due")
        self.assertEqual(tick_effects(self.state, self.target, "end"), [])
        self.assertEqual(len(pending_effect_events(self.combat)), 1)
        self.combat.round_num += 1
        second = tick_effects(self.state, self.target, "end")
        self.assertNotEqual(first[0]["id"], second[0]["id"])
        self.assertEqual(len(pending_effect_events(self.combat)), 2)

    def test_save_and_damage_are_atomic_and_player_reports_roll(self):
        add_effect(self.combat, self.target, name="Radiant aura", source="spell",
                   trigger_at="end", repeat_save={"ability": "con", "dc": 15},
                   damage={"type": "radiant", "amount": None, "half_on_success": True})
        event = tick_effects(self.state, self.target, "end")[0]
        self.assertEqual(event["type"], "effect_save_damage_due")
        for kw in ({}, {"player_total": 16}, {"damage": 13}, {"player_total": 16, "damage": -1}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                resolve_effect_event(self.state, event["id"], **kw)
        self.assertEqual(self.target.hp, 40)
        self.assertEqual(self.saves, 0)
        result = resolve_effect_event(self.state, event["id"], player_total=16, damage=13)
        self.assertTrue(result["save"]["success"])
        self.assertEqual(self.target.hp, 34) # 13 // 2
        self.assertEqual(self.party.characters[0].hp, 34)
        with self.assertRaisesRegex(ValueError, "No unresolved"):
            resolve_effect_event(self.state, event["id"], player_total=16, damage=13)
        self.assertEqual(self.saves, 1)

    def test_queue_survives_combat_serialization(self):
        add_effect(self.combat, self.target, name="Hexlike", source="spell", trigger_at="end",
                   repeat_save={"ability": "wis", "dc": 13})
        event = tick_effects(self.state, self.target, "end")[0]
        restored = CombatState.model_validate(json.loads(self.combat.model_dump_json()))
        self.assertEqual(restored.effect_events[0]["id"], event["id"])
        self.assertEqual(restored.effect_events[0]["status"], "pending")
        self.assertEqual(tick_effects(SimpleNamespace(party=SimpleNamespace(combat=restored, characters=[])), restored.order[1], "end"), [])

    def test_damage_event_is_fixed_when_amount_established(self):
        add_effect(self.combat, self.target, name="Acid Arrow", source="spell", rounds=1,
                   trigger_at="end", damage={"type": "acid", "amount": 7})
        event = tick_effects(self.state, self.target, "end")[0]
        with self.assertRaisesRegex(ValueError, "differs"):
            resolve_effect_event(self.state, event["id"], damage=9)
        result = resolve_effect_event(self.state, event["id"])
        self.assertEqual(result["remaining_hp"], 33)
        self.assertEqual(self.combat.effect_events[0]["status"], "resolved")

    def test_monster_save_uses_engine_not_player_roll(self):
        self.combat.turn_index = 2
        add_effect(self.combat, self.monster, name="Entangling", source="spell",
                   trigger_at="end", repeat_save={"ability": "str", "dc": 14})
        event = tick_effects(self.state, self.monster, "end")[0]
        with patch("combat_events.random.randint", return_value=16):
            result = resolve_effect_event(self.state, event["id"])
        self.assertTrue(result["save"]["success"])
        self.assertEqual(self.monster.hp, 40)

    def test_dismiss_requires_confirmation_and_preserves_hp(self):
        add_effect(self.combat, self.target, name="Aura", source="spell", trigger_at="end",
                   damage={"type": "fire", "amount": 5})
        event = tick_effects(self.state, self.target, "end")[0]
        result = resolve_effect_event(self.state, event["id"], dismiss=True)
        self.assertEqual(result["status"], "dismissed")
        self.assertEqual(self.target.hp, 40)
        self.assertEqual(pending_effect_events(self.combat), [])

    def test_concentration_loss_stops_future_triggers_but_keeps_due_work(self):
        add_effect(self.combat, self.target, name="Aura", source="spell", caster=self.caster,
                   concentration=True, trigger_at="end", damage={"type": "fire", "amount": 5})
        event = tick_effects(self.state, self.target, "end")[0]
        self.caster.concentration = None
        self.combat.round_num += 1
        expiry = tick_effects(self.state, self.target, "end")
        self.assertEqual([e["type"] for e in expiry], ["effect_expired"])
        self.assertEqual(len(pending_effect_events(self.combat)), 1)
        self.assertEqual(resolve_effect_event(self.state, event["id"])["remaining_hp"], 35)

    def test_registered_tool_dispatches_and_rejects_second_use(self):
        add_effect(self.combat, self.target, name="Ray", source="spell", trigger_at="end",
                   damage={"type": "cold", "amount": 3})
        event = tick_effects(self.state, self.target, "end")[0]
        first = json.loads(execute_tool("resolve_effect_event", {"event_id": event["id"]}, self.state))
        self.assertEqual(first["remaining_hp"], 37)
        second = json.loads(execute_tool("resolve_effect_event", {"event_id": event["id"]}, self.state))
        self.assertIn("error", second)
        self.assertEqual(self.target.hp, 37)

    def test_invalid_target_and_extra_roll_do_not_mutate(self):
        add_effect(self.combat, self.target, name="Ray", source="spell", trigger_at="end",
                   damage={"type": "cold", "amount": 3})
        event = tick_effects(self.state, self.target, "end")[0]
        with self.assertRaises(ValueError):
            resolve_effect_event(self.state, event["id"], target_name="Ghoul")
        with self.assertRaises(ValueError):
            resolve_effect_event(self.state, event["id"], player_total=10)
        self.assertEqual(self.target.hp, 40)
        self.assertEqual(event["status"], "pending")


if __name__ == "__main__":
    unittest.main()
