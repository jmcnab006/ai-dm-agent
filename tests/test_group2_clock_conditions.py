"""End-to-end clock, DM damage reduction, and recurring-save contracts."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from combat_engine import _defense_damage
from engines.combat.persistent_effects import tick_effects, resolve_effect_event
from engines.narrative.exploration_clock import advance_exploration
from state_manager import Character, Combatant, CombatState, PartyState
from tools import execute_tool
from rules_catalog import load_entry


class Group2ClockTests(unittest.TestCase):
    def setUp(self):
        self.caster = Character(name="Eryn", **{"class": "Cleric"}, hp=18, max_hp=20,
                                ac=12, ability_scores=[10, 10, 12, 12, 18, 10],
                                spell_save_dc=15)
        self.ally = Character(name="Mara", **{"class": "Fighter"}, hp=20, max_hp=20, ac=16)
        self.party = PartyState(current_node="hall", characters=[self.caster, self.ally])
        self.saved = 0
        self.state = SimpleNamespace(party=self.party, save_party=lambda: setattr(self, "saved", self.saved + 1))

    def cast(self, spell, targets=None, **kwargs):
        return resolve_catalog_action(self.state, {"kind": "spell", "id": spell, "actor": "Eryn",
                                                   "targets": targets or ["Mara"], **kwargs})

    def test_dialogue_free_search_advances_clock_and_expires_buff(self):
        self.cast("shield_of_faith")
        self.assertEqual(self.ally.ac, 18)
        self.assertEqual(advance_exploration(self.state, activity="dialogue")["elapsed_seconds"], 0)
        self.assertEqual(self.ally.ac, 18)
        advance_exploration(self.state, activity="search", seconds=599)
        self.assertEqual(self.ally.ac, 18)
        result = advance_exploration(self.state, activity="search", seconds=1)
        self.assertEqual(self.ally.ac, 16)
        self.assertEqual(result["expired"][0]["effect"], "Shield of Faith")
        self.assertIsNone(self.caster.concentration)
        self.assertEqual(PartyState.model_validate_json(self.party.model_dump_json()).exploration_seconds, 600)

    def test_longstrider_reverses_speed_after_hour(self):
        self.cast("longstrider")
        self.assertEqual(self.ally.speed, 40)
        advance_exploration(self.state, activity="travel", seconds=3599)
        self.assertEqual(self.ally.speed, 40)
        advance_exploration(self.state, activity="move", seconds=1)
        self.assertEqual(self.ally.speed, 30)

    def test_invalid_clock_activities_are_atomic(self):
        for activity, sec in [("dialogue", 1), ("search", -1), ("interact", True), ("travel", 100000), ("sleep", 10)]:
            with self.assertRaises(ValueError):
                advance_exploration(self.state, activity=activity, seconds=sec)
        self.assertEqual(self.party.exploration_seconds, 0)
        self.assertEqual(self.saved, 0)

    def test_clock_rejects_active_combat(self):
        self.party.combat.active = True
        with self.assertRaisesRegex(ValueError, "during combat"):
            advance_exploration(self.state, activity="search")

    def test_tool_dispatch_for_exploration(self):
        out = json.loads(execute_tool("advance_exploration", {"activity": "search"}, self.state))
        self.assertEqual(out["elapsed_seconds"], 600)
        out = json.loads(execute_tool("advance_exploration", {"activity": "dialogue"}, self.state))
        self.assertEqual(out["advanced_seconds"], 0)

    def test_dm_d4_reduction_once_per_turn_and_visible(self):
        self.cast("resistance", effect_choice="fire")
        unit = Combatant(name="Mara", is_player=True, initiative=10, hp=20, max_hp=20, ac=16,
                         effect_state=self.ally.effect_state)
        unit.effect_state["current_turn_token"] = "1:0"
        with patch("combat_engine.random.randint", return_value=3) as dice:
            dealt, events = _defense_damage(unit, 9, "fire")
            self.assertEqual(dealt, 6)
            self.assertEqual(events[-1]["d4_roll"], 3)
            self.assertEqual(events[-1]["remaining_damage"], 6)
            self.assertEqual(_defense_damage(unit, 9, "fire")[0], 9)
            unit.effect_state["current_turn_token"] = "1:1"
            self.assertEqual(_defense_damage(unit, 2, "fire")[0], 0)
            self.assertEqual(dice.call_count, 2)
            self.assertEqual(_defense_damage(unit, 9, "cold")[0], 9)

    def begin_fight(self):
        cleric = Combatant(name="Eryn", initiative=12, is_player=True, hp=18, max_hp=20, ac=12)
        enemy = Combatant(name="Enemy", initiative=10, is_player=False, hp=20, max_hp=20,
                          ac=10, creature_type="humanoid", saving_throws={"wis": -2, "con": 0})
        self.party.combat = CombatState(active=True, order=[cleric, enemy])
        return enemy

    def test_hold_person_failed_then_repeated_save_ends_exact_effect(self):
        enemy = self.begin_fight()
        with patch("combat_events.random.randint", side_effect=[5, 20]):
            cast = self.cast("hold_person", targets=["Enemy"])
            self.assertIn("paralyzed", enemy.conditions)
            self.assertEqual(self.party.combat.order[0].concentration["effect"], "Hold Person")
            tick_effects(self.state, enemy, "end")
            eid = self.party.combat.effect_events[-1]["id"]
            outcome = resolve_effect_event(self.state, eid)
        self.assertTrue(outcome["save"]["success"])
        self.assertEqual(outcome["effect_ended"], "Hold Person")
        self.assertNotIn("paralyzed", enemy.conditions)
        self.assertEqual(enemy.effect_state.get("active_effects", []), [])
        with self.assertRaises(ValueError):
            resolve_effect_event(self.state, eid)

    def test_initial_success_creates_no_condition(self):
        enemy = self.begin_fight()
        with patch("combat_events.random.randint", return_value=20):
            self.cast("hold_monster", targets=["Enemy"])
        self.assertNotIn("paralyzed", enemy.conditions)

    def test_hold_person_requires_humanoid(self):
        enemy = self.begin_fight()
        enemy.creature_type = "undead"
        with self.assertRaisesRegex(ValueError, "eligible creature type"):
            self.cast("hold_person", targets=["Enemy"])

    def test_blindness_requires_condition_choice(self):
        enemy = self.begin_fight()
        with self.assertRaisesRegex(ValueError, "condition"):
            self.cast("blindness_deafness", targets=["Enemy"])
        with patch("combat_events.random.randint", return_value=1):
            self.cast("blindness_deafness", targets=["Enemy"], effect_choice="deafened")
        self.assertIn("deafened", enemy.conditions)

    def test_save_failure_leaves_effect_due_next_round(self):
        enemy = self.begin_fight()
        with patch("combat_events.random.randint", return_value=1):
            self.cast("hold_monster", targets=["Enemy"])
            tick_effects(self.state, enemy, "end")
            event_id = self.party.combat.effect_events[-1]["id"]
            result = resolve_effect_event(self.state, event_id)
        self.assertFalse(result["save"]["success"])
        self.assertIn("paralyzed", enemy.conditions)
        self.assertTrue(enemy.effect_state.get("active_effects"))


if __name__ == "__main__":
    unittest.main()

class Group2CombatClockRegression(unittest.TestCase):
    def test_combat_end_tracks_elapsed_time_and_anchors_new_buff(self):
        mage = Character(name="Eryn", **{"class": "Cleric"}, hp=20, max_hp=20, ac=12)
        ally = Character(name="Mara", **{"class": "Fighter"}, hp=20, max_hp=20, ac=16)
        party = PartyState(current_node="hall", characters=[mage, ally],
                           combat=CombatState(active=True, round_num=2, order=[
                               Combatant(name="Eryn", initiative=15, is_player=True, hp=20, max_hp=20, ac=12),
                               Combatant(name="Mara", initiative=10, is_player=True, hp=20, max_hp=20, ac=16)]))
        state = SimpleNamespace(party=party, save_party=lambda: None)
        result = resolve_catalog_action(state, {"kind": "spell", "id": "longstrider", "actor": "Eryn",
                                                "targets": ["Mara"]})
        self.assertEqual(result["id"], "longstrider")
        self.assertEqual(party.combat.order[1].speed, 40)
        end = json.loads(execute_tool("end_combat", {}, state))
        self.assertEqual(end["combat_seconds"], 12)
        self.assertEqual(party.exploration_seconds, 12)
        self.assertEqual(ally.speed, 40)
        self.assertEqual(ally.effect_state["active_effects"][0]["expires_at_seconds"], 3612)
        advance_exploration(state, activity="travel", seconds=3600)
        self.assertEqual(ally.speed, 30)

    def test_concentration_cleared_when_last_target_saves(self):
        mage = Character(name="Eryn", **{"class": "Cleric"}, hp=20, max_hp=20, ac=12,
                         spell_save_dc=14)
        party = PartyState(current_node="hall", characters=[mage], combat=CombatState(active=True, order=[
            Combatant(name="Eryn", initiative=15, is_player=True, hp=20, max_hp=20, ac=12),
            Combatant(name="Enemy", initiative=10, is_player=False, hp=10, max_hp=10, ac=10,
                      creature_type="humanoid", saving_throws={"wis": 0})]))
        state = SimpleNamespace(party=party, save_party=lambda: None)
        with patch("combat_events.random.randint", side_effect=[1, 20]):
            resolve_catalog_action(state, {"kind": "spell", "id": "hold_person", "actor": "Eryn", "targets": ["Enemy"]})
            enemy = party.combat.order[1]
            tick_effects(SimpleNamespace(party=SimpleNamespace(combat=party.combat, characters=[])), enemy, "end")
            resolve_effect_event(state, party.combat.effect_events[-1]["id"])
        self.assertIsNone(party.combat.order[0].concentration)
        self.assertIsNone(mage.concentration)

class PlayerDamageReductionIntegration(unittest.TestCase):
    def test_damage_player_applies_dm_d4_to_actual_hp_and_uses_type(self):
        mage = Character(name="Eryn", **{"class": "Cleric"}, hp=20, max_hp=20, ac=12)
        ally = Character(name="Mara", **{"class": "Fighter"}, hp=20, max_hp=20, ac=16)
        combat = CombatState(active=True, order=[
            Combatant(name="Eryn", initiative=12, is_player=True, hp=20, max_hp=20, ac=12),
            Combatant(name="Mara", initiative=10, is_player=True, hp=20, max_hp=20, ac=16)])
        party = PartyState(current_node="hall", characters=[mage, ally], combat=combat)
        state = SimpleNamespace(party=party, save_party=lambda: None)
        resolve_catalog_action(state, {"kind": "spell", "id": "resistance", "actor": "Eryn",
                                       "targets": ["Mara"], "effect_choice": "fire"})
        victim = combat.order[1]
        victim.effect_state["current_turn_token"] = "1:0"
        self.assertIn("error", json.loads(execute_tool("combat_event", {"operation": "damage_player",
            "actor": "Eryn", "target": "Mara", "damage": 8}, state)))
        self.assertEqual(victim.hp, 20)
        with patch("combat_engine.random.randint", return_value=4):
            outcome = json.loads(execute_tool("combat_event", {"operation": "damage_player",
                "actor": "Eryn", "target": "Mara", "damage": 8, "damage_type": "fire"}, state))
        self.assertEqual(outcome["damage_applied"], 4)
        self.assertEqual(outcome["defense_events"][0]["d4_roll"], 4)
        self.assertEqual(state.party.characters[1].hp, 16)
        outcome = json.loads(execute_tool("combat_event", {"operation": "damage_player",
            "actor": "Eryn", "target": "Mara", "damage": 2, "damage_type": "fire"}, state))
        self.assertEqual(outcome["damage_applied"], 2)
