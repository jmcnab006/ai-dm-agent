from types import SimpleNamespace as _TestNamespace
test_state = _TestNamespace(party=_TestNamespace())
"""Shared attack outcomes, status preflight and safe area membership."""
import unittest
from unittest.mock import patch
from state_manager import Combatant, CombatState
from engines.rules.action_resolution import resolve_attack, preflight_action
from engines.rules.area_targeting import resolve_area_membership, positioned_area_membership


def unit(name, *, player=False, position=None):
    return Combatant(name=name, initiative=0, is_player=player, hp=10,
                     max_hp=10, ac=12, position=position)


class ActionResolutionTests(unittest.TestCase):
    def test_npc_bane_modifier_and_natural_faces(self):
        npc = unit("Mage")
        npc.effect_state["active_effects"] = [{"id": "s1", "name": "Bane", "source": "bane",
            "triggers": [{'event': 'after_roll', 'activation': 'automatic', 'conditions': {'all': [{'field': 'kind', 'equals': 'attack_roll'}]}, 'effects': [{'op': 'roll_modifier', 'dice': '-1d4'}]}]}]
        with patch("engines.rules.status_effects.random.randint", return_value=3):
            attack = resolve_attack(test_state, npc, 15, 16, natural=12)
            self.assertEqual(attack["total"], 13)
            self.assertFalse(attack["hit"])
            self.assertEqual(attack["status_modifiers"][0]["die"], 3)
            self.assertFalse(resolve_attack(test_state, npc, 1, 50, natural=1)["hit"])
            self.assertTrue(resolve_attack(test_state, npc, 99, 1, natural=20)["hit"])

    def test_player_reported_total_automatically_modified(self):
        hero = unit("Mara", player=True)
        hero.effect_state["active_effects"] = [{"id": "s2", "name": "Bane", "source": "bane",
            "triggers": [{'event': 'after_roll', 'activation': 'automatic', 'conditions': {'all': [{'field': 'kind', 'equals': 'attack_roll'}]}, 'effects': [{'op': 'roll_modifier', 'dice': '-1d4'}]}]}]
        with patch("engines.rules.status_effects.random.randint", return_value=3):
            result = resolve_attack(test_state, hero, 14, 13)
        self.assertEqual(result["total"], 10)
        self.assertFalse(result["hit"])
        self.assertFalse(result["status_modifiers"][0]["player_applies"])

    def test_nonroll_capability_does_not_hide_roll_modifier(self):
        npc = unit("Ogre")
        npc.effect_state["active_effects"] = [
            {"id": "a", "name": "Bane", "source": "bane", "triggers": [{'event': 'after_roll', 'activation': 'automatic', 'conditions': {'all': [{'field': 'kind', 'equals': 'attack_roll'}]}, 'effects': [{'op': 'roll_modifier', 'dice': '-1d4'}]}]},
            {"id": "b", "name": "Bane", "source": "bane", "capability": "some_narrative_effect"},
            {"id": "c", "name": "Darkvision", "source": "darkvision"},
        ]
        with patch("engines.rules.status_effects.random.randint", return_value=2) as rolled:
            result = resolve_attack(test_state, npc, 15, 16)
        self.assertEqual(result["total"], 14)
        self.assertEqual(len(result["status_modifiers"]), 1)
        rolled.assert_called_once()

    def test_preflight_prevents_incapacitated_and_reactions(self):
        npc = unit("Ogre")
        npc.conditions.append("stunned")
        with self.assertRaises(ValueError):
            preflight_action(npc)
        npc.conditions.clear()
        npc.effect_state["active_effects"] = [{"id": "s3", "name": "Slow", "source": "slow",
                                                  "restrictions": ["no_reactions"]}]
        with self.assertRaises(ValueError):
            preflight_action(npc, "reaction")

    def test_areas_deduplicate_overlap_and_reject_unverified(self):
        combat = CombatState(active=True, order=[unit("A"), unit("B"), unit("C")])
        self.assertEqual(resolve_area_membership(combat, [["A", "B"], ["B", "C"]], expected_count=2),
                         ["A", "B", "C"])
        with self.assertRaises(ValueError):
            resolve_area_membership(combat, [["A", "a"]], expected_count=1)
        with self.assertRaises(ValueError):
            resolve_area_membership(combat, [["Unseen"]], expected_count=1)

    def test_dm_position_operation_persists_and_requires_confirmation(self):
        from types import SimpleNamespace
        from engines.combat.event_ops import _combat_event
        combat = CombatState(active=True, order=[unit("Mara", player=True), unit("Ogre")])
        party = SimpleNamespace(combat=combat)
        state = SimpleNamespace(party=party, save_party=lambda: None)
        recorded = _combat_event({"operation": "set_position", "actor": "Mara", "target": "Ogre",
                                  "x": 20, "y": -5, "confirmed": True}, state)
        self.assertEqual(recorded["status"], "position_recorded")
        self.assertEqual(combat.order[1].position, (20.0, -5.0))
        with self.assertRaisesRegex(ValueError, "DM must confirm"):
            _combat_event({"operation": "set_position", "actor": "Mara", "target": "Ogre",
                           "x": 0, "y": 0}, state)
        self.assertEqual(combat.order[1].position, (20.0, -5.0))

    def test_coordinates_are_opt_in_and_fail_closed(self):
        combat = CombatState(active=True, order=[unit("A", position=(0, 0)), unit("B", position=(10, 0))])
        self.assertEqual(positioned_area_membership(combat, center=(0, 0), radius=5), ["A"])
        combat.order[1].position = None
        with self.assertRaisesRegex(ValueError, "Unknown position"):
            positioned_area_membership(combat, center=(0, 0), radius=5)


if __name__ == "__main__":
    unittest.main()
