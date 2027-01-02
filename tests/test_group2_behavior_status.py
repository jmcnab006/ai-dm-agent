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
        turn_start(self.state, self.victim)
        with self.assertRaisesRegex(ValueError, "Dash"):
            spend_budget(self.combat, self.victim, "action")
        self.assertEqual(spend_budget(self.combat, self.victim, "action", declared_action="Dash")["status"], "spent")
        turn_end(self.state, self.victim)
        from engines.rules.action_engine import submit_resolution
        args = {"request_id": self.party.pending.id, "outcome": "no_effect", "summary": "Caster remains visible."}
        result = submit_resolution(self.state, args, operation="submit_dm_adjudication")
        self.assertIn("frightened", self.victim.conditions)
        self.assertEqual(submit_resolution(self.state, args, operation="submit_dm_adjudication"), result)
        self.assertFalse(self.combat.effect_events)
        self.combat.round_num += 1
        turn_end(self.state, self.victim)
        self.state.party = PartyState.model_validate_json(self.party.model_dump_json())
        args = {"request_id": self.state.party.pending.id, "outcome": "success", "summary": "Caster is out of sight."}
        with patch("combat_events.random.randint", return_value=20):
            result = submit_resolution(self.state, args, operation="submit_dm_adjudication")
        self.victim = self.state.party.combat.order[1]
        self.assertFalse(self.state.party.execution_stack)
        self.assertNotIn("frightened", self.victim.conditions)

    def test_confusion_start_behavior_and_end_save(self):
        self.cast("confusion", targets_confirmed=True)
        self.combat.turn_index = 1
        with patch("engines.rules.status_effects.random.randint", side_effect=[1, 2]):
            turn_start(self.state, self.victim)
        result = self.victim.effect_state["turn_behavior"]
        self.assertEqual(result["outcome"], "random_movement")
        self.assertEqual(result["direction"], "east")
        with self.assertRaisesRegex(ValueError, "restricts"):
            spend_budget(self.combat, self.victim, "action")
        with patch("combat_events.random.randint", return_value=20):
            turn_end(self.state, self.victim)
        self.assertEqual(self.victim.effect_state["active_effects"], [])
        self.assertFalse(self.combat.effect_events)

    def test_compulsion_direction_requires_movement_then_save(self):
        self.cast("compulsion")
        instance = self.victim.effect_state["active_effects"][0]["id"]
        with self.assertRaisesRegex(ValueError, "confirm"):
            complete_status_movement(self.state, self.victim, instance, confirmed=False)
        direct_status(self.combat, self.caster, instance, "north")
        self.combat.turn_index = 1
        turn_start(self.state, self.victim)
        with patch("combat_events.random.randint", return_value=20):
            complete_status_movement(self.state, self.victim, instance, confirmed=True)
        self.assertNotIn("charmed", self.victim.conditions)
        self.assertFalse(self.combat.effect_events)
        with self.assertRaisesRegex(ValueError, "obligation"):
            complete_status_movement(self.state, self.victim, instance, confirmed=True)

    def test_confusion_does_not_repeat_turn_behavior(self):
        self.cast("confusion", targets_confirmed=True)
        self.combat.turn_index = 1
        with patch("engines.rules.status_effects.random.randint", return_value=4) as roll:
            turn_start(self.state, self.victim)
            from engines.combat.persistent_effects import tick_effects
            self.assertEqual(tick_effects(self.state, self.victim, "start"), [])
            roll.assert_called_once()
        with self.assertRaisesRegex(ValueError, "restricts"):
            spend_budget(self.combat, self.victim, "action")
        self.assertFalse(self.combat.effect_events)

    def test_fear_dm_confirms_no_safe_route(self):
        self.cast("fear", targets_confirmed=True)
        self.combat.turn_index = 1
        turn_start(self.state, self.victim)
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
