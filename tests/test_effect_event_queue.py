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



    def test_queue_survives_combat_serialization(self):
        add_effect(self.combat, self.target, name="Hexlike", source="spell", trigger_at="end",
                   repeat_save={"ability": "wis", "dc": 13})
        event = tick_effects(self.state, self.target, "end")[0]
        restored = CombatState.model_validate(json.loads(self.combat.model_dump_json()))
        self.assertEqual(restored.effect_events[0]["id"], event["id"])
        self.assertEqual(restored.effect_events[0]["status"], "pending")
        self.assertEqual(tick_effects(SimpleNamespace(party=SimpleNamespace(combat=restored, characters=[])), restored.order[1], "end"), [])


    def test_monster_save_uses_engine_not_player_roll(self):
        self.combat.turn_index = 2
        add_effect(self.combat, self.monster, name="Entangling", source="spell",
                   trigger_at="end", repeat_save={"ability": "str", "dc": 14})
        event = tick_effects(self.state, self.monster, "end")[0]
        with patch("combat_events.random.randint", return_value=16):
            result = resolve_effect_event(self.state, event["id"])
        self.assertTrue(result["save"]["success"])
        self.assertEqual(self.monster.hp, 40)





    def test_recurring_damage_executes_without_queue(self):
        add_effect(self.combat, self.target, name="Fire", source="spell", triggers=[{
            "event": "turn_ended", "activation": "automatic", "conditions": {"always": True},
            "effects": [{"op": "apply_damage", "amount": 5, "damage_type": "fire"}]}])
        tick_effects(self.state, self.target, "end")
        self.assertEqual(self.target.hp, 35)
        tick_effects(self.state, self.target, "end")
        self.assertEqual(self.target.hp, 35)
        self.combat.round_num += 1
        tick_effects(self.state, self.target, "end")
        self.assertEqual(self.target.hp, 30)
        self.assertEqual(self.party.characters[0].hp, 30)
        self.assertEqual(self.combat.effect_events, [])

    def test_save_request_still_requires_player_input(self):
        add_effect(self.combat, self.target, name="Hold", source="spell", trigger_at="end",
                   repeat_save={"ability": "wis", "dc": 15})
        event = tick_effects(self.state, self.target, "end")[0]
        with self.assertRaises(ValueError):
            resolve_effect_event(self.state, event["id"])
        self.assertTrue(resolve_effect_event(self.state, event["id"], player_total=16)["save"]["success"])
        with self.assertRaises(ValueError):
            resolve_effect_event(self.state, event["id"], player_total=16)


if __name__ == "__main__":
    unittest.main()
