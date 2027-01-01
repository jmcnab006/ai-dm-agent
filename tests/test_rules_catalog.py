"""Integration and failure-mode tests for the 2024 rules data layer."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from rules_catalog import load_entry, resolve_monster_template, validate_catalog
from effect_handlers import MechanicalContext, execute_effects, validate_effects
from catalog_actions import resolve_catalog_action, trigger_monster_effects
from state_manager import CombatState, Combatant, Character, PartyState, Monster
from tools import execute_tool


class RulesCatalogTests(unittest.TestCase):
    def setUp(self):
        self.player = Combatant(name="Lyra", initiative=18, is_player=True,
                                hp=24, max_hp=24, ac=12)
        self.zombie = Combatant(name="Zombie 1", initiative=10, is_player=False,
                                hp=22, max_hp=22, ac=8, saving_throws={"dex":0})
        self.party = PartyState(current_node="entry", characters=[Character(
            name="Lyra", **{"class": "Wizard"}, hp=24, max_hp=24, ac=12,
            spell_save_dc=14)],
            combat=CombatState(active=True, round_num=1, turn_index=0,
                               order=[self.player, self.zombie]))
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def test_catalog_validates(self):
        counts = validate_catalog()
        self.assertGreaterEqual(counts["spells"], 12)
        self.assertGreaterEqual(counts["monsters"], 3)

    def test_reject_path_traversal(self):
        with self.assertRaises(ValueError):
            load_entry("spells", "../secrets")
        with self.assertRaises(ValueError):
            load_entry("../../", "fireball")

    def test_monster_template_overrides(self):
        m = Monster(**{"template":"zombie", "name":"Drowned Sailor", "hp":28})
        self.assertEqual(m.hp, 28)
        self.assertEqual(m.name, "Drowned Sailor")
        self.assertEqual(m.abilities[0].id, "undead_fortitude")
        # SRD 5.2.1 (2024) zombie has 15 HP; legacy XML stat block had 22.
        self.assertEqual(Monster(**{"template":"zombie"}).hp, 15)

    def test_spell_uses_sheet_dc_and_shared_roll(self):
        args = dict(kind="spell", id="burning_hands", actor="Lyra",
                    targets=["Zombie 1"], targets_confirmed=True)
        with patch('catalog_actions.roll_damage', return_value=6), patch('combat_events.random.randint', return_value=8):
            output = resolve_catalog_action(self.state, args)
        self.assertEqual(output["shared_damage_roll"], 6)
        self.assertEqual(self.zombie.hp, 16)
        self.assertFalse(self.player.action_used)  # Honor-system player actions.

    def test_fails_on_missing_player_save_without_spending_action(self):
        self.party.combat.turn_index = 1
        self.zombie.action_used = False
        args = dict(kind="spell", id="fireball", actor="Zombie 1",
                    targets=["Lyra"], save_dc=14, targets_confirmed=True)
        result = json.loads(execute_tool("catalog_action", args, self.state))
        self.assertIn('error', result)
        self.assertEqual(self.player.hp, 24)
        self.assertFalse(self.zombie.action_used)

    def test_fire_bolt_reported_hit_applies_damage_once(self):
        args = dict(kind="spell", id="firebolt", actor="Lyra",
                    targets=["Zombie 1"], hit_total=10, damage=8)
        with patch("catalog_actions.roll_damage", side_effect=AssertionError("player damage was rerolled")):
            outcome = resolve_catalog_action(self.state, args)
        self.assertEqual(outcome["id"], "fire_bolt")
        self.assertTrue(outcome["targets"][0]["hit"])
        self.assertEqual(self.zombie.hp, 14)

    def test_fire_bolt_miss_does_not_roll_or_apply_damage(self):
        args = dict(kind="spell", id="fire_bolt", actor="Lyra",
                    targets=["Zombie 1"], hit_total=7, damage=8)
        with patch("catalog_actions.roll_damage", side_effect=AssertionError("miss rolled damage")):
            outcome = resolve_catalog_action(self.state, args)
        self.assertFalse(outcome["targets"][0]["hit"])
        self.assertEqual(self.zombie.hp, 22)

    def test_fire_bolt_requires_attack_total(self):
        outcome = resolve_catalog_action(self.state, dict(
            kind="spell", id="fire_bolt", actor="Lyra", targets=["Zombie 1"]))
        self.assertEqual(outcome["status"], "pending_attack")
        self.assertEqual(self.zombie.hp, 22)

    def test_fire_bolt_level_scaling(self):
        self.party.characters[0].level = 11
        with patch("catalog_actions.roll_damage", return_value=13) as roller:
            resolve_catalog_action(self.state, dict(
                kind="spell", id="fire_bolt", actor="Lyra", targets=["Zombie 1"],
                hit_total=12))
        roller.assert_called_once_with("3d10")
        self.assertEqual(self.zombie.hp, 9)

    def test_fire_bolt_natural_one_misses(self):
        result = resolve_catalog_action(self.state, dict(
            kind="spell", id="fire_bolt", actor="Lyra", targets=["Zombie 1"],
            hit_total=30, natural=1, damage=8))
        self.assertFalse(result["targets"][0]["hit"])
        self.assertEqual(self.zombie.hp, 22)

    def test_manual_spell_fails_closed(self):
        result = json.loads(execute_tool("catalog_action", {
            "kind":"spell", "id":"shield", "actor":"Lyra",
            "targets":["Lyra"], "targets_confirmed":True}, self.state))
        self.assertEqual(result['status'], 'narrative_adjudication')

    def test_effect_operations(self):
        ctx = MechanicalContext(state=self.state, actor=self.player, target=self.player)
        execute_effects(ctx, [
            {"op":"set_movement", "feet":30},
            {"op":"apply_movement", "feet":10},
            {"op":"set_advantage", "scope":"attack", "mode":"advantage"},
            {"op":"set_resource", "id":"slots", "amount":2},
            {"op":"modify_resource", "id":"slots", "amount":-1},
            {"op":"grant_temp_hp", "amount":5},
            {"op":"set_effect", "id":"blessed", "value":True},
            {"op":"get_effect"},
        ])
        self.assertEqual(self.player.effect_state["movement_remaining"],20)
        self.assertEqual(self.player.effect_state["resources"]["slots"],1)
        self.assertEqual(self.player.effect_state["temporary_hp"],5)

    def test_reject_unknown_effects(self):
        with self.assertRaises(ValueError):
            validate_effects([{"op":"execute_python", "code":"print(1)"}])

    def test_generic_passive_ability_once(self):
        monster = Monster(name="Guard", ac=14, hp=10, attack_bonus=3,
            damage_dice="1d6", abilities=[{"catalog_ref":"last_stand"}])
        self.zombie.abilities = monster.abilities
        self.zombie.hp = 0
        first = trigger_monster_effects(self.state, self.zombie,"on_zero_hp")
        self.assertEqual(self.zombie.hp,1)
        self.assertEqual(len(first),1)
        self.zombie.hp = 0
        second = trigger_monster_effects(self.state,self.zombie,"on_zero_hp")
        self.assertEqual(second,[])

    def test_explicit_ability_catalog(self):
        self.zombie.abilities = [Monster(name="Guard", ac=14, hp=10,
            attack_bonus=3, damage_dice="1d6", abilities=[{"catalog_ref":"battle_cry"}]).abilities[0]]
        self.party.combat.turn_index=1
        r=resolve_catalog_action(self.state, dict(kind="ability",id="battle_cry",actor="Zombie 1",
                   targets=["Zombie 1"],targets_confirmed=True))
        self.assertEqual(self.zombie.effect_state["temporary_hp"],4)


if __name__ == '__main__':
    unittest.main()

class GenericSrdTraitsTests(unittest.TestCase):
    """SRD-derived declarative mechanics and backwards compatibility."""

    def setUp(self):
        self.monster = Monster(**{"template": "zombie", "name": "Zombie Sailor"})
        self.unit = Combatant(name="Zombie Sailor", initiative=10, is_player=False,
            hp=3, max_hp=22, ac=self.monster.ac, saving_throws=self.monster.saving_throws,
            abilities=self.monster.abilities)
        self.party = PartyState(current_node="entry", characters=[],
            combat=CombatState(active=True, turn_index=0, order=[self.unit]))
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def test_generic_fortitude_survives_on_success(self):
        with patch('combat_events.random.randint', return_value=20):
            result = json.loads(execute_tool('damage_monster', {
                'monster_name':'Zombie Sailor', 'damage':4,
                'damage_type':'slashing'},self.state))
        self.assertEqual(self.unit.hp,1)
        self.assertFalse(result['defeated'])
        self.assertEqual(result['triggered_abilities'][0]['ability'],'undead_fortitude')

    def test_generic_fortitude_bypassed_by_radiant(self):
        with patch('combat_events.random.randint', side_effect=AssertionError('should not roll')):
            result = json.loads(execute_tool('damage_monster', {
                'monster_name':'Zombie Sailor', 'damage':5,
                'damage_type':'radiant'},self.state))
        self.assertEqual(self.unit.hp,0)
        self.assertTrue(result['defeated'])

    def test_generic_fortitude_bypassed_by_critical(self):
        with patch('combat_events.random.randint', side_effect=AssertionError('should not roll')):
            result = json.loads(execute_tool('damage_monster', {
                'monster_name':'Zombie Sailor', 'damage':5,
                'critical':True, 'damage_type':'slashing'},self.state))
        self.assertEqual(self.unit.hp,0)
        self.assertTrue(result['defeated'])

    def test_resistance_on_monster(self):
        ctx = MechanicalContext(self.state,self.unit,self.unit)
        execute_effects(ctx,[{'op':'apply_resistance','damage_type':'fire'},
                             {'op':'apply_damage','amount':4,'damage_type':'fire'}])
        self.assertEqual(self.unit.hp,1)

    def test_state_round_trip(self):
        self.unit.effect_state={'movement_remaining':12,'resources':{'charges':2}}
        reconstructed=PartyState.model_validate_json(self.party.model_dump_json())
        self.assertEqual(reconstructed.combat.order[0].effect_state['resources']['charges'],2)
