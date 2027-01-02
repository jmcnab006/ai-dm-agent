"""Group 2 StatusEffect engine: casting, source ownership and action resolution."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from combat_events import spend_budget, turn_start
from engines.combat.persistent_effects import add_effect, expire_caster_effects, tick_effects, resolve_effect_event
from engines.rules.status_effects import roll_modifier, active_statuses, escape_status
from engines.combat.event_ops import _combat_event
from rules_catalog import load_entry
from state_manager import Character, Combatant, CombatState, PartyState


class StatusSpellTests(unittest.TestCase):
    def setUp(self):
        self.sheet = Character(name="Eryn", **{"class": "Wizard"}, hp=20, max_hp=20,
                               ac=12, ability_scores=[10, 12, 12, 18, 12, 10], spell_save_dc=15)
        self.party = PartyState(current_node="hall", characters=[self.sheet])
        self.caster = Combatant(name="Eryn", initiative=20, is_player=True, hp=20,
                                max_hp=20, ac=12)
        self.target = Combatant(name="Ogre", initiative=10, is_player=False, hp=60,
                                max_hp=60, ac=13, speed=40, saving_throws={"cha": -3,"wis": -2,"str": 1,"dex": 0})
        self.party.combat = CombatState(active=True, order=[self.caster, self.target])
        self.saves = 0
        self.state = SimpleNamespace(party=self.party, save_party=lambda: setattr(self, "saves", self.saves + 1))

    def cast(self, spell, **kwargs):
        return resolve_catalog_action(self.state, {"kind": "spell", "id": spell,
               "actor": "Eryn", "targets": ["Ogre"], **kwargs})

    def test_catalog_definitions(self):
        for name in ("bane", "slow", "entangle"):
            entry = load_entry("spells", name)
            self.assertEqual(entry["resolution"], "effects")
            self.assertTrue(entry["effects"])

    def test_bane_monster_rolls_1d4_once_and_player_applies_engine_penalty(self):
        with patch("combat_events.random.randint", return_value=1):
            self.cast("bane")
        self.assertEqual(len(active_statuses(self.target)), 1)
        with patch("engines.rules.status_effects.random.randint", return_value=3) as dice:
            result = roll_modifier(self.state, self.target, "attack_roll", reported_total=17)
            self.assertEqual(result["total"], 14)
            self.assertEqual(len(result["breakdown"]), 1)
            self.assertEqual(result["breakdown"][0]["die"], 3)
            self.assertEqual(dice.call_count, 1)
        with patch("combat_events.random.randint", side_effect=[18, 4]):
            from combat_events import resolve_save
            result = resolve_save(self.state, self.target, "wis", 15)
        self.assertEqual(result["total"], 12)  # 18 - 2 WIS - 4 Bane
        self.assertFalse(result["success"])
        self.target.is_player = True
        with patch("engines.rules.status_effects.random.randint", return_value=3) as die:
            result = roll_modifier(self.state, self.target, "saving_throw", ability="con", reported_total=11)
        self.assertEqual(result["total"], 8)
        self.assertFalse(result["player_report_includes_modifiers"])
        die.assert_called_once()

    def test_slow_restricts_npc_actions_and_reactions_and_expires(self):
        with patch("combat_events.random.randint", return_value=1):
            self.cast("slow", targets_confirmed=True)
        self.assertEqual(self.target.ac, 11)
        self.assertEqual(len(active_statuses(self.target)), 1)
        with self.assertRaisesRegex(ValueError, "prevents reactions"):
            spend_budget(self.party.combat, self.target, "reaction")
        self.party.combat.turn_index = 1
        turn_start(self.state, self.target)
        self.assertEqual(self.target.effect_state["movement_remaining"], 20)
        spend_budget(self.party.combat, self.target, "bonus_action")
        with self.assertRaisesRegex(ValueError, "action or bonus"):
            spend_budget(self.party.combat, self.target, "action")
        self.assertEqual(self.target.ac, 11)
        # Repeat save is a persisted event; on success restore the exact AC.
        tick_effects(self.state, self.target, "end")
        event_id = self.party.combat.effect_events[-1]["id"]
        with patch("combat_events.random.randint", return_value=20):
            result = resolve_effect_event(self.state, event_id)
        self.assertEqual(result["effect_ended"], "Slow")
        self.assertEqual(self.target.ac, 13)
        self.assertFalse(active_statuses(self.target))

    def test_entangle_positioned_targets_share_area_membership(self):
        self.caster.position = (50, 50)
        self.target.position = (5, 5)
        with patch("combat_events.random.randint", return_value=1):
            result = self.cast("entangle", targets_confirmed=True,
                area_location="hall northeast corner", targets=None,
                area_geometry=[{"shape": "square", "center": [0, 0], "radius": 10}])
        self.assertEqual([target["target"] for target in result["targets"]], ["Ogre"])
        self.assertIn("restrained", self.target.conditions)
        self.assertEqual(len(active_statuses(self.caster)), 1)

    def test_entangle_terrain_persists_even_on_success(self):
        with patch("combat_events.random.randint", return_value=20):
            outcome = self.cast("entangle", targets_confirmed=True, area_location="hall northeast corner")
        self.assertEqual(len(active_statuses(self.caster)), 1)
        area = active_statuses(self.caster)[0]
        self.assertEqual(area["terrain"]["location"], "hall northeast corner")
        self.assertEqual(area["terrain"]["type"], "difficult")
        self.assertFalse(active_statuses(self.target))
        self.assertNotIn("restrained", self.target.conditions)
        self.caster.concentration = None
        expire_caster_effects(self.party.combat, self.caster)
        self.assertFalse(active_statuses(self.caster))

    def test_entangle_escape_action_removes_only_one_source(self):
        with patch("combat_events.random.randint", return_value=1):
            self.cast("entangle", targets_confirmed=True, area_location="hall floor")
        self.assertIn("restrained", self.target.conditions)
        entry = active_statuses(self.target)[0]
        self.assertEqual(entry["escape"]["dc"], 15)
        # A second source maintains the same condition after Entangle is escaped.
        add_effect(self.party.combat, self.target, name="Other binding", source="trap",
                   rounds=3, condition="restrained")
        self.party.combat.turn_index = 1
        with patch("engines.rules.status_effects.random.randint", return_value=20):
            result = _combat_event({"operation": "escape_status", "actor": "Ogre",
                                    "effect_id": entry["id"], "check_bonus": 0}, self.state)
        self.assertTrue(result["success"])
        self.assertIn("restrained", self.target.conditions)
        self.assertEqual(len(active_statuses(self.target)), 1)
        self.assertTrue(self.target.action_used)
        self.assertEqual(len(active_statuses(self.caster)), 1)  # terrain remains
        with self.assertRaises(ValueError):
            _combat_event({"operation": "escape_status", "actor": "Ogre",
                           "effect_id": entry["id"], "check_bonus": 0}, self.state)

    def test_player_escape_requires_roll_and_preserves_action_on_error(self):
        self.caster.effect_state.setdefault("active_effects", []).append({
            "id": "bind1", "name": "Entangle", "source": "spell",
            "escape": {"kind": "athletics", "cost": "action", "dc": 15},
            "condition": "restrained", "condition_added": True})
        self.caster.conditions.append("restrained")
        with self.assertRaisesRegex(ValueError, "must report"):
            escape_status(self.party.combat, self.caster, "bind1")
        self.assertFalse(self.caster.action_used)
        result = escape_status(self.party.combat, self.caster, "bind1", player_total=17)
        self.assertTrue(result["success"])
        self.assertNotIn("restrained", self.caster.conditions)

    def test_invalid_area_does_not_mutate(self):
        with self.assertRaisesRegex(ValueError, "area_location"):
            self.cast("entangle", targets_confirmed=True)
        self.assertFalse(active_statuses(self.caster))
        self.assertFalse(self.caster.action_used)

    def test_serialization_preserves_statuses(self):
        with patch("combat_events.random.randint", return_value=1):
            self.cast("entangle", targets_confirmed=True, area_location="northeast")
        fresh = PartyState.model_validate_json(self.party.model_dump_json())
        self.assertEqual(fresh.combat.order[0].effect_state["active_effects"][0]["terrain"]["location"], "northeast")
        self.assertEqual(fresh.combat.order[1].effect_state["active_effects"][0]["escape"]["dc"], 15)

    def test_difficult_terrain_movement_cost_is_dm_confirmed(self):
        from combat_events import spend_movement
        self.party.combat.turn_index = 1
        self.target.effect_state["movement_remaining"] = 30
        result = spend_movement(self.party.combat, self.target, 10, difficult_terrain_feet=6)
        self.assertEqual(result["movement_cost"], 16)
        self.assertEqual(result["remaining"], 14)
        with self.assertRaises(ValueError):
            spend_movement(self.party.combat, self.target, 15, difficult_terrain_feet=15)
        self.assertEqual(self.target.effect_state["movement_remaining"], 14)
        with self.assertRaises(ValueError):
            spend_movement(self.party.combat, self.target, 10, difficult_terrain_feet=11)

    def test_slow_somatic_failure_spends_action_without_effects(self):
        self.party.combat.turn_index = 1
        self.party.combat.turn_phase = "active_turn"
        self.target.effect_state["active_effects"] = [{"id":"slow-1", "name":"Slow",
             "source":"spell", "restrictions":["somatic_failure_25"]}]
        self.party.combat.order = [self.target, self.caster]
        self.party.combat.turn_index = 0
        with patch("random.randint", return_value=1):
            result = resolve_catalog_action(self.state, {"kind":"spell", "id":"fire_bolt",
                  "actor":"Ogre", "targets":["Eryn"], "hit_total":16})
        self.assertEqual(result["status"], "spell_failed")
        self.assertEqual(result["d4_roll"], 1)
        self.assertTrue(self.target.action_used)
        self.assertEqual(self.caster.hp, 20)

    def test_status_rejected_invalid_modifier_before_cast(self):
        from effect_handlers import validate_effects
        with self.assertRaises(ValueError):
            validate_effects([{"op":"start_persistent_effect", "name":"Bad",
                "triggers": [{'event': 'after_roll', 'activation': 'automatic', 'conditions': {'all': [{'field': 'kind', 'equals': 'saving_throw'}]}, 'effects': [{'op': 'roll_modifier', 'dice': '-1d100'}]}]}])
        with self.assertRaises(ValueError):
            validate_effects([{"op":"start_persistent_effect", "name":"Bad",
                "restrictions":["execute_python"]}])

    def test_two_sources_of_same_spell_do_not_double_ac_and_transfer_owner(self):
        other = Combatant(name="Other caster", initiative=5, is_player=False, hp=20,
                          max_hp=20, ac=12)
        self.party.combat.order.append(other)
        one = add_effect(self.party.combat, self.target, name="Slow", source="spell",
                         caster=self.caster, concentration=True, group_id="one", rounds=10,
                         ac_bonus=-2)
        self.assertEqual(self.target.ac, 11)
        two = add_effect(self.party.combat, self.target, name="Slow", source="spell",
                         caster=other, concentration=True, group_id="two", rounds=10,
                         ac_bonus=-2)
        self.assertEqual(self.target.ac, 11)
        self.assertEqual(len(active_statuses(self.target)), 2)
        self.caster.concentration = None
        expire_caster_effects(self.party.combat, self.caster)
        self.assertEqual(self.target.ac, 11)
        self.assertEqual(len(active_statuses(self.target)), 1)
        self.assertEqual(active_statuses(self.target)[0]["id"], two["id"])
        other.concentration = None
        expire_caster_effects(self.party.combat, other)
        self.assertEqual(self.target.ac, 13)
        self.assertFalse(active_statuses(self.target))


if __name__ == "__main__":
    unittest.main()
