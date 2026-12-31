"""Regression tests for conditional saves and source-owned behavioral statuses."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from combat_events import turn_start, turn_end, spend_budget, spend_movement
from engines.combat.persistent_effects import resolve_effect_event
from engines.rules.status_effects import direct_status, complete_status_movement
from state_manager import Character, PartyState, CombatState, Combatant


class BehaviorStatuses(unittest.TestCase):
    def setUp(self):
        self.sheet = Character(name="Eryn", **{"class": "Wizard"}, hp=20, max_hp=20,
                               ac=12, spell_save_dc=15)
        self.caster = Combatant(name="Eryn", initiative=20, is_player=True,
                                hp=20, max_hp=20, ac=12)
        self.victim = Combatant(name="Ghoul", initiative=10, is_player=False,
                                hp=22, max_hp=22, ac=12, saving_throws={"wis": -1})
        self.party = PartyState(current_node="hall", characters=[self.sheet])
        self.combat = CombatState(active=True, order=[self.caster, self.victim])
        self.party.combat = self.combat
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def cast(self, name, **args):
        with patch("combat_events.random.randint", return_value=1):
            return resolve_catalog_action(self.state, {"kind": "spell", "id": name,
                "actor": "Eryn", "targets": ["Ghoul"], **args})

    def test_catalog_entries_use_effects(self):
        from rules_catalog import load_entry
        for spell in ("fear", "confusion", "compulsion"):
            self.assertEqual(load_entry("spells", spell)["resolution"], "effects")

    def test_fear_only_saves_when_no_line_of_sight(self):
        self.cast("fear", targets_confirmed=True)
        self.assertIn("frightened", self.victim.conditions)
        self.combat.turn_index = 1
        turn_start(self.combat, self.victim)
        with self.assertRaisesRegex(ValueError, "Dash"):
            spend_budget(self.combat, self.victim, "action")
        self.assertEqual(spend_budget(self.combat, self.victim, "action", declared_action="Dash")["status"], "spent")
        turn_end(self.victim, self.combat)
        event = self.combat.effect_events[-1]
        with self.assertRaisesRegex(ValueError, "confirm"):
            resolve_effect_event(self.state, event["id"])
        result = resolve_effect_event(self.state, event["id"], gate_confirmed=False)
        self.assertFalse(result["gate_met"])
        self.assertIn("frightened", self.victim.conditions)
        with self.assertRaisesRegex(ValueError, "No unresolved"):
            resolve_effect_event(self.state, event["id"], gate_confirmed=True)
        # On a later turn the DM confirms the caster is out of sight.
        self.combat.round_num += 1
        turn_end(self.victim, self.combat)
        event = self.combat.effect_events[-1]
        with patch("combat_events.random.randint", return_value=20):
            result = resolve_effect_event(self.state, event["id"], gate_confirmed=True)
        self.assertTrue(result["save"]["success"])
        self.assertNotIn("frightened", self.victim.conditions)

    def test_confusion_start_behavior_and_end_save(self):
        self.cast("confusion", targets_confirmed=True)
        self.combat.turn_index = 1
        events = turn_start(self.combat, self.victim)
        self.assertEqual(events[0]["type"], "effect_behavior_due")
        with patch("engines.rules.status_effects.random.randint", side_effect=[1, 2]):
            result = resolve_effect_event(self.state, events[0]["id"])
        self.assertEqual(result["outcome"], "random_movement")
        self.assertEqual(result["direction"], "east")
        with self.assertRaisesRegex(ValueError, "restricts"):
            spend_budget(self.combat, self.victim, "action")
        turn_end(self.victim, self.combat)
        self.assertEqual(self.combat.effect_events[-1]["type"], "effect_save_due")
        with patch("combat_events.random.randint", return_value=20):
            result = resolve_effect_event(self.state, self.combat.effect_events[-1]["id"])
        self.assertTrue(result["save"]["success"])
        self.assertEqual(self.victim.effect_state["active_effects"], [])

    def test_compulsion_direction_requires_movement_then_save(self):
        self.cast("compulsion")
        instance = self.victim.effect_state["active_effects"][0]["id"]
        with self.assertRaisesRegex(ValueError, "confirm"):
            complete_status_movement(self.combat, self.victim, instance, confirmed=False)
        self.assertEqual(direct_status(self.combat, self.caster, instance, "north")["direction"], "north")
        self.combat.turn_index = 1
        turn_start(self.combat, self.victim)
        due = complete_status_movement(self.combat, self.victim, instance, confirmed=True)
        self.assertEqual(due["event"]["type"], "effect_save_due")
        with self.assertRaisesRegex(ValueError, "obligation"):
            complete_status_movement(self.combat, self.victim, instance, confirmed=True)
        with patch("combat_events.random.randint", return_value=20):
            result = resolve_effect_event(self.state, due["event"]["id"])
        self.assertTrue(result["save"]["success"])
        self.assertNotIn("charmed", self.victim.conditions)

    def test_unresolved_behavior_blocks_actions_and_movement(self):
        self.cast("confusion", targets_confirmed=True)
        self.combat.turn_index = 1
        events = turn_start(self.combat, self.victim)
        self.assertEqual(self.victim.effect_state["behavior_pending"], events[0]["id"])
        with self.assertRaisesRegex(ValueError, "behavior event"):
            spend_budget(self.combat, self.victim, "action")
        with self.assertRaisesRegex(ValueError, "behavior event"):
            spend_movement(self.combat, self.victim, 5)
        clone = self.party.model_copy(deep=True)
        self.assertEqual(clone.combat.order[1].effect_state["behavior_pending"], events[0]["id"])
        with patch("engines.rules.status_effects.random.randint", return_value=4):
            result = resolve_effect_event(self.state, events[0]["id"])
        self.assertEqual(result["outcome"], "no_action")
        self.assertNotIn("behavior_pending", self.victim.effect_state)
        with self.assertRaisesRegex(ValueError, "restricts"):
            spend_budget(self.combat, self.victim, "action")

    def test_confusion_does_not_double_queue_turn_behavior(self):
        self.cast("confusion", targets_confirmed=True)
        self.combat.turn_index = 1
        initial = turn_start(self.combat, self.victim)
        from engines.combat.persistent_effects import tick_effects
        repeated = tick_effects(self.combat, self.victim, "start")
        self.assertEqual(repeated, [])
        self.assertEqual(len([e for e in self.combat.effect_events
                              if e["type"] == "effect_behavior_due"]), 1)
        self.assertEqual(initial[0]["status"], "pending")

    def test_fear_dm_confirms_no_safe_route(self):
        self.cast("fear", targets_confirmed=True)
        self.combat.turn_index = 1
        turn_start(self.combat, self.victim)
        result = spend_budget(self.combat, self.victim, "action", declared_action="Other",
                              no_safe_route=True)
        self.assertEqual(result["status"], "spent")

    def test_source_specific_condition_survives_other_effect_removal(self):
        self.cast("compulsion")
        from engines.combat.persistent_effects import add_effect
        extra = add_effect(self.combat, self.victim, name="Other Charm", source="feature",
                           condition="charmed", rounds=3)
        instance = self.victim.effect_state["active_effects"][0]
        from engines.rules.status_effects import remove_status
        remove_status(self.victim, instance["id"])
        self.assertIn("charmed", self.victim.conditions)
        remove_status(self.victim, extra["id"])
        self.assertNotIn("charmed", self.victim.conditions)


if __name__ == "__main__":
    unittest.main()
