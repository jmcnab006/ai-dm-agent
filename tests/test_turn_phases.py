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

    def test_end_turn_suspends_and_blocks_advance_until_roll(self):
        from state_manager import Character
        self.state.party.characters.append(Character(name="Mara", class_name="Fighter", hp=30, max_hp=30, ac=15))
        add_effect(self.combat, self.hero, name="Lingering fire", source="spell", rounds=2,
                   triggers=[{"event": "turn_ended", "activation": "automatic", "conditions": {"always": True},
                              "effects": [{"op": "saving_throw", "ability": "con", "dc": 15}]}])
        first = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(first["status"], "awaiting_resolution")
        ident = self.state.party.pending.id
        self.assertEqual(self.state.party.combat.turn_index, 0)
        self.assertIn("error", json.loads(execute_tool("next_turn", {}, self.state)))
        self.assertIn("error", json.loads(execute_tool("end_combat", {}, self.state)))
        self.assertEqual(self.state.party.pending.id, ident)
        self.state.party = PartyState.model_validate_json(self.state.party.model_dump_json())
        result = json.loads(execute_tool("submit_resolution", {"operation": "submit_check", "inputs": {"resolution_id": ident, "total": 16}}, self.state))
        self.assertNotIn("error", result)
        self.assertFalse(self.state.party.execution_stack)
        moved = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(moved["active_combatant"]["name"], "Ghoul")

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

    def test_start_turn_monster_save_executes_automatically(self):
        add_effect(self.combat, self.enemy, name="Ice aura", source="spell", rounds=2,
                   triggers=[{"event": "turn_started", "activation": "automatic", "conditions": {"always": True},
                              "effects": [{"op": "saving_throw", "ability": "con", "dc": 15}]}])
        with patch("combat_events.random.randint", return_value=16):
            result = json.loads(execute_tool("next_turn", {}, self.state))
        self.assertEqual(result["active_combatant"]["name"], "Ghoul")
        self.assertIsNone(self.state.party.pending)
        self.assertFalse(self.state.party.execution_stack)


if __name__ == "__main__":
    unittest.main()
