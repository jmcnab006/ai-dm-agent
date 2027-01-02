"""Turn boundaries, flexible action economy, and durable due-event gating."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from combat_events import set_turn_phase, spend_budget, spend_movement, take_reaction
from engines.combat.persistent_effects import add_effect
from state_manager import Combatant, CombatState, PartyState
from tools import execute_tool


class TurnLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.hero = Combatant(name="Mara", initiative=16, hp=30, max_hp=30,
                               ac=15, is_player=True, speed=30)
        self.enemy = Combatant(name="Ghoul", initiative=8, hp=25, max_hp=25,
                                ac=12, speed=30, is_player=False)
        self.combat = CombatState(active=True, order=[self.hero, self.enemy],
                                  turn_phase="start_turn")
        self.saves = 0
        self.state = SimpleNamespace(party=PartyState(current_node="crypt", combat=self.combat, characters=[]),
                                     save_party=lambda: setattr(self, "saves", self.saves + 1))

    def test_action_bonus_and_movement_interleave(self):
        self.assertEqual(set_turn_phase(self.combat, "active_turn")["status"], "phase_changed")
        self.assertEqual(spend_movement(self.combat, self.hero, 10)["remaining"], 20)
        self.assertEqual(spend_budget(self.combat, self.hero, "bonus_action")["kind"], "bonus_action")
        self.assertEqual(spend_movement(self.combat, self.hero, 5)["remaining"], 15)
        self.assertEqual(spend_budget(self.combat, self.hero, "action")["kind"], "action")
        self.assertEqual(spend_movement(self.combat, self.hero, 15)["remaining"], 0)
        self.assertFalse(self.hero.reaction_used)

    def test_reaction_can_interrupt_another_turn_and_is_reset_on_own_start(self):
        self.assertEqual(take_reaction(self.combat, self.enemy, "Mara leaves reach", "opportunity attack")["status"], "spent")
        with self.assertRaisesRegex(ValueError, "already used"):
            take_reaction(self.combat, self.enemy, "Mara leaves reach", "opportunity attack")
        result = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(result["active_combatant"]["name"], "Ghoul")
        self.assertFalse(self.enemy.reaction_used)
        self.assertEqual(result["phase"], "start_turn")

    def test_end_turn_queues_once_and_blocks_advance_until_ack(self):
        add_effect(self.combat, self.hero, name="Lingering fire", source="spell", rounds=2,
                   trigger_at="end", repeat_save={"ability": "con", "dc": 15})
        first = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(first["status"], "awaiting_effect_events")
        self.assertEqual(first["phase"], "end_turn")
        self.assertEqual(len(first["pending_events"]), 1)
        event_id = first["pending_events"][0]["id"]
        self.assertEqual(self.combat.turn_index, 0)
        self.assertEqual(self.combat.order[0].effect_state["active_effects"][0]["rounds"], 1)
        again = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(again["status"], "awaiting_effect_events")
        self.assertEqual(again["pending_events"][0]["id"], event_id)
        self.assertEqual(self.combat.order[0].effect_state["active_effects"][0]["rounds"], 1)
        resolved = json.loads(execute_tool("resolve_effect_event", {"event_id": event_id, "player_total": 16}, self.state))
        self.assertEqual(resolved["remaining_hp"], 30)
        moved = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(moved["active_combatant"]["name"], "Ghoul")
        self.assertEqual(moved["phase"], "start_turn")
        self.assertEqual(len(self.combat.effect_events), 1)

    def test_explicit_phase_is_idempotent_and_saved(self):
        first = json.loads(execute_tool("combat_event", {"operation": "phase", "actor": "Mara", "phase": "active_turn"}, self.state))
        self.assertEqual(first["phase"], "active_turn")
        self.assertEqual(json.loads(execute_tool("combat_event", {"operation": "phase", "actor": "Mara", "phase": "active_turn"}, self.state))["status"], "unchanged")
        json.loads(execute_tool("combat_event", {"operation": "phase", "actor": "Mara", "phase": "end_turn"}, self.state))
        self.assertEqual(self.combat.turn_phase, "end_turn")
        denied = json.loads(execute_tool("combat_event", {"operation": "action", "actor": "Mara", "kind": "action"}, self.state))
        self.assertIn("error", denied)
        restored = CombatState.model_validate_json(self.combat.model_dump_json())
        self.assertEqual(restored.turn_phase, "end_turn")

    def test_monster_movement_over_budget_rejected_player_honor_mode_advisory(self):
        self.combat.turn_index = 1
        self.combat.turn_phase = "active_turn"
        self.enemy.effect_state["movement_remaining"] = 5
        with self.assertRaisesRegex(ValueError, "exceeds"):
            spend_movement(self.combat, self.enemy, 10)
        self.assertEqual(self.enemy.effect_state["movement_remaining"], 5)
        self.combat.turn_index = 0
        self.hero.effect_state["movement_remaining"] = 5
        result = spend_movement(self.combat, self.hero, 10)
        self.assertTrue(result["over_budget"])
        self.assertEqual(result["remaining"], 0)

    def test_start_turn_due_event_blocks_advancement(self):
        add_effect(self.combat, self.enemy, name="Ice aura", source="spell", rounds=2,
                   trigger_at="start", repeat_save={"ability": "con", "dc": 15})
        result = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(result["status"], "awaiting_effect_events")
        self.assertEqual(result["phase"], "start_turn")
        self.assertEqual(result["pending_events"][0]["target"], "Ghoul")
        self.assertEqual(self.combat.turn_index, 1)
        with patch("combat_events.random.randint", return_value=10):
            json.loads(execute_tool("resolve_effect_event", {"event_id": result["pending_events"][0]["id"]}, self.state))
        next_result = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertIn("active_combatant", next_result)


if __name__ == "__main__":
    unittest.main()
