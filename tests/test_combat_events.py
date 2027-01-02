from types import SimpleNamespace as _TestNamespace
test_state = _TestNamespace(party=_TestNamespace())
"""Deterministic checks for the SRD encounter-event extension."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from state_manager import Combatant, CombatState, Character, MonsterAbility
from combat_events import (apply_condition, begin_concentration, concentration_after_damage,
    death_save, find_unit, next_multiattack_strike, begin_multiattack, take_reaction,
    attack_condition_modes,
    resolve_save, resolve_spell, tick_conditions, turn_start, turn_end)
from tools import execute_tool


def unit(name="Valen", player=True, hp=20):
    return Combatant(name=name, is_player=player, initiative=12, hp=hp, max_hp=20, ac=15)


def state(*members):
    return CombatState(active=True, order=list(members), turn_index=0)


class CombatEventTests(unittest.TestCase):
    def test_timed_condition_expiration_and_immunity(self):
        u = unit()
        self.assertEqual(apply_condition(u, "poisoned", rounds=2)["status"], "applied")
        self.assertEqual(tick_conditions(u, "start"), [])
        self.assertEqual(tick_conditions(u, "end"), [])
        self.assertEqual(tick_conditions(u, "end")[0]["type"], "condition_expired")
        self.assertNotIn("poisoned", u.conditions)
        u.condition_immunities = ["poisoned"]
        self.assertEqual(apply_condition(u, "poisoned")["status"], "immune")

    def test_repeat_save_requests_remain_until_reported(self):
        u = unit()
        apply_condition(u, "frightened", save_ability="wis", save_dc=14)
        self.assertEqual(tick_conditions(u, "end")[0]["type"], "repeat_save_due")
        with self.assertRaisesRegex(ValueError, "Player saving throw total"):
            resolve_save(test_state, u, "wis", 14)
        check = resolve_save(test_state, u, "wis", 14, player_total=15, end_condition="frightened")
        self.assertTrue(check["success"])
        self.assertEqual(u.conditions, [])

    def test_incapacitated_breaks_concentration(self):
        u = unit()
        begin_concentration(u, "Bless", 10)
        apply_condition(u, "stunned")
        self.assertIsNone(u.concentration)

    def test_concentration_player_pending_then_success(self):
        u = unit()
        begin_concentration(u, "Web", 10)
        request = concentration_after_damage(test_state, u, 26)
        self.assertEqual(request["dc"], 13)
        self.assertEqual(u.pending_concentration_dc, 13)
        from combat_events import submit_concentration_save
        outcome = submit_concentration_save(test_state, u, 13)
        self.assertEqual(outcome["status"], "maintained")
        self.assertIsNone(u.pending_concentration_dc)

    def test_concentration_monster_save_failure(self):
        u = unit("Mage", False)
        begin_concentration(u, "Hold Person", 5)
        with patch("combat_events.random.randint", return_value=2):
            result = concentration_after_damage(test_state, u, 45)
        self.assertEqual(result["save"]["dc"], 22)
        self.assertEqual(result["status"], "broken")

    def test_reaction_once_and_reset_at_start(self):
        a, b = unit(), unit("Guard", False)
        combat = state(a, b)
        self.assertEqual(take_reaction(combat, b, "leaves reach", "opportunity attack")["status"], "spent")
        with self.assertRaisesRegex(ValueError, "already used"):
            take_reaction(combat, b, "leaves reach", "opportunity attack")
        turn_start(SimpleNamespace(party=SimpleNamespace(combat=combat, characters=[])), b)
        self.assertFalse(b.reaction_used)

    def test_multiattack_two_strikes_and_budget(self):
        m, p = unit("Hobgoblin", False), unit()
        combat = state(m, p)
        attacks = [{"name": "Sword", "attack_bonus": 5, "damage_dice": "1d6+2", "damage_type": "slashing"}] * 2
        m.abilities = [MonsterAbility(id="multiattack", name="Multiattack", type="action", mechanics={"attacks": attacks})]
        begin_multiattack(combat, m, "multiattack")
        with self.assertRaisesRegex(ValueError, "already used"):
            begin_multiattack(combat, m, "multiattack")
        with patch("combat_events.random.randint", side_effect=[16, 4, 3, 2]):
            first = next_multiattack_strike(test_state, combat, m, p)
            second = next_multiattack_strike(test_state, combat, m, p)
        self.assertTrue(first["hit"])
        self.assertEqual(second["remaining_strikes"], 0)
        with self.assertRaises(ValueError):
            next_multiattack_strike(test_state, combat, m, p)

    def test_attack_condition_advantage_and_distance(self):
        a, b = unit("Guard", False), unit("Hero")
        apply_condition(a, "poisoned")
        apply_condition(b, "prone")
        advantage, disadvantage, critical = attack_condition_modes(a, b, within_five_feet=True)
        self.assertTrue(advantage)
        self.assertTrue(disadvantage)
        self.assertFalse(critical)
        apply_condition(b, "paralyzed")
        self.assertTrue(attack_condition_modes(a, b, within_five_feet=True)[2])
        self.assertFalse(attack_condition_modes(a, b, within_five_feet=False)[2])

    def test_zero_hp_regeneration_in_turn_scheduler(self):
        from state_manager import MonsterAbility, PartyState
        from combat_engine import apply_monster_damage
        t = unit("Troll", False, hp=12)
        t.abilities = [MonsterAbility(id="regeneration", name="Regeneration", mechanics={"hp": 5, "allow_at_zero": True, "blocked_by": ["fire"]})]
        t.hp = 0
        hero = unit("Hero")
        game = SimpleNamespace(party=PartyState(current_node="room", combat=CombatState(active=True, order=[hero, t]),
            characters=[Character(name="Hero", **{"class": "Fighter"}, hp=20, max_hp=20, ac=15)]), save_party=lambda: None)
        result = json.loads(execute_tool("next_turn", {}, game))
        self.assertEqual(result["active_combatant"]["name"], "Troll")
        self.assertEqual(t.hp, 5)
        self.assertEqual(result["turn_events"][0]["type"], "regeneration")

    def test_spell_requires_player_saves_before_consumption(self):
        m, p = unit("Wizard", False), unit()
        combat = state(m, p)
        with self.assertRaisesRegex(ValueError, "Player save total"):
            resolve_spell(test_state, combat, m, spell="Burning Hands", targets=["Valen"],
                          damage_dice="3d6", damage_type="fire", save_ability="dex", save_dc=13)
        self.assertFalse(m.action_used)

    def test_spell_one_roll_and_half_on_success(self):
        m, p = unit("Wizard", False), unit()
        combat = state(m, p)
        with patch("combat_events.random.randint", side_effect=[3, 4, 5]):
            out = resolve_spell(test_state, combat, m, spell="Burning Hands", targets=["Valen"],
                damage_dice="3d6", damage_type="fire", save_ability="dex", save_dc=13,
                player_saves={"Valen": 15}, half_on_success=True)
        self.assertEqual(out["targets"][0]["damage"], 6)
        self.assertEqual(p.hp, 14)
        self.assertTrue(m.action_used)

    def test_death_saves(self):
        p = unit(hp=0)
        self.assertEqual(death_save(p, 1)["failures"], 2)
        self.assertEqual(death_save(p, 14)["successes"], 1)
        self.assertEqual(death_save(p, 19)["successes"], 2)
        self.assertEqual(death_save(p, 12)["status"], "stable")
        q = unit(hp=0)
        self.assertEqual(death_save(q, 20)["status"], "revived")

    def test_tool_integration_save_and_resume(self):
        m, p = unit("Mage", False), unit()
        combat = state(m, p)
        saves = []
        party = SimpleNamespace(combat=combat, characters=[Character(name="Valen", **{"class": "Fighter"}, hp=20, max_hp=20, ac=15)])
        game = SimpleNamespace(party=party, save_party=lambda: saves.append(True))
        # The dispatcher requires model_copy (normal Pydantic PartyState).
        from state_manager import PartyState
        game.party = PartyState(current_node="room", combat=combat, characters=party.characters)
        result = json.loads(execute_tool("combat_event", {"operation": "spell", "actor": "Mage", "spell": "Fire",
            "targets": ["Valen"], "damage_dice": "1d6", "damage_type": "fire",
            "save_ability": "dex", "save_dc": 13}, game))
        self.assertIn("error", result)
        self.assertFalse(game.party.combat.order[0].action_used)
        with patch("combat_events.random.randint", return_value=4):
            outcome = json.loads(execute_tool("combat_event", {"operation": "spell", "actor": "Mage", "spell": "Fire",
                "targets": ["Valen"], "damage_dice": "1d6", "damage_type": "fire",
                "save_ability": "dex", "save_dc": 13, "player_saves": {"Valen": 7}}, game))
        self.assertEqual(outcome["targets"][0]["damage"], 4)
        self.assertEqual(game.party.characters[0].hp, 16)
        self.assertEqual(len(saves), 1)
        restored = PartyState.model_validate_json(game.party.model_dump_json())
        self.assertTrue(restored.combat.order[0].action_used)

if __name__ == "__main__":
    unittest.main()
