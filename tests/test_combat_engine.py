"""Unit/integration tests for the reusable combat mechanics.

Run without an API key: python -m unittest discover -s tests -v
"""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from combat_engine import (
    add_monster_condition, apply_monster_damage, initialize_monster_resources,
    start_monster_turn, use_monster_action, validate_monster_abilities,
)
from state_manager import Combatant, CombatState, Monster, MonsterAbility
from tools import execute_tool


def zombie(hp=8):
    ability = MonsterAbility(id="undead_fortitude", name="Undead Fortitude")
    return Combatant(name="Zombie 1", initiative=8, is_player=False, hp=hp,
        max_hp=hp, ac=8, saving_throws={"con": 3},
        damage_immunities=["poison"], condition_immunities=["poisoned"], abilities=[ability])


class CombatEngineTests(unittest.TestCase):
    def test_fortitude_survives_on_success(self):
        z = zombie()
        with patch("combat_engine.random.randint", return_value=14):
            outcome = apply_monster_damage(z, 9, "slashing", False)
        self.assertEqual(z.hp, 1)
        self.assertEqual(outcome["events"][-1]["dc"], 14)
        self.assertTrue(outcome["events"][-1]["success"])

    def test_fortitude_fails(self):
        z = zombie()
        with patch("combat_engine.random.randint", return_value=4):
            result = apply_monster_damage(z, 12, "bludgeoning", False)
        self.assertTrue(result["defeated"])
        self.assertEqual(z.hp, 0)

    def test_fortitude_bypassed_by_radiant_or_critical(self):
        for dtype, crit in [("radiant", False), ("slashing", True)]:
            with self.subTest(dtype=dtype, crit=crit):
                z = zombie()
                with patch("combat_engine.random.randint") as rng:
                    result = apply_monster_damage(z, 9, dtype, crit)
                    rng.assert_not_called()
                self.assertEqual(z.hp, 0)
                self.assertEqual(result["events"][-1]["type"], "undead_fortitude_bypassed")

    def test_missing_damage_metadata_does_not_mutate(self):
        z = zombie()
        # Omitted critical means an ordinary hit, so Undead Fortitude runs.
        with patch("combat_engine.random.randint", return_value=20):
            outcome = apply_monster_damage(z, 9, "slashing")
        self.assertEqual(z.hp, 1)
        self.assertEqual(outcome["events"][-1]["type"], "undead_fortitude")
        z.hp = 8
        with self.assertRaisesRegex(ValueError, "damage_type"):
            apply_monster_damage(z, 9, critical=False)
        self.assertEqual(z.hp, 8)

    def test_immunity_and_condition_immunity(self):
        z = zombie()
        result = apply_monster_damage(z, 90, "poison", False)
        self.assertEqual(result["effective_damage"], 0)
        self.assertEqual(z.hp, 8)
        self.assertEqual(add_monster_condition(z, "Poisoned")["status"], "immune")
        self.assertEqual(z.conditions, [])
        self.assertEqual(add_monster_condition(z, "Prone")["status"], "applied")

    def test_resistance_rounding_and_vulnerability_order(self):
        z = zombie(hp=50)
        z.abilities = []
        z.damage_resistances = ["fire"]
        z.damage_vulnerabilities = ["fire"]
        result = apply_monster_damage(z, 23, "fire")
        self.assertEqual(result["effective_damage"], 22)
        self.assertEqual(z.hp, 28)

    def test_bad_amount_and_already_dead(self):
        z = zombie()
        for amount in [-1, 1.5]:
            with self.assertRaises(ValueError):
                apply_monster_damage(z, amount, "slashing", False)
        z.hp = 0
        with self.assertRaisesRegex(ValueError, "already at 0"):
            apply_monster_damage(z, 3, "slashing", False)

    def test_regeneration_and_suppression(self):
        z = zombie(20)
        z.hp = 8
        z.abilities = [MonsterAbility(id="regeneration", name="Regeneration",
            mechanics={"hp": 5, "blocked_by": ["fire", "acid"]})]
        apply_monster_damage(z, 2, "fire")
        self.assertTrue(z.regeneration_suppressed)
        result = start_monster_turn(z)
        self.assertEqual(z.hp, 6)
        self.assertEqual(result[0]["type"], "regeneration_blocked")
        start_monster_turn(z)
        self.assertEqual(z.hp, 11)

    def test_recharge_and_limited_uses(self):
        z = zombie(20)
        z.abilities = [MonsterAbility(id="breath", name="Fire Breath", type="action",
            mechanics={"damage_dice": "2d6", "damage_type": "fire", "save_ability": "dex",
                       "save_dc": 12, "half_on_success": True, "recharge_min": 5})]
        initialize_monster_resources(z)
        with patch("combat_engine.random.randint", side_effect=[3, 4]):
            r = use_monster_action(z, "breath")
        self.assertEqual(r["damage"], 7)
        self.assertEqual(r["save_dc"], 12)
        with self.assertRaisesRegex(ValueError, "not recharged"):
            use_monster_action(z, "breath")
        with patch("combat_engine.random.randint", side_effect=[4, 5]):
            events1 = start_monster_turn(z)
            events2 = start_monster_turn(z)
        self.assertFalse(events1[0]["ready"])
        self.assertTrue(events2[0]["ready"])
        self.assertTrue(z.ability_ready["breath"])

    def test_limited_uses(self):
        z = zombie()
        z.abilities = [MonsterAbility(id="shout", name="Shout", type="action",
                                      mechanics={"max_uses": 1})]
        initialize_monster_resources(z)
        use_monster_action(z, "shout")
        self.assertEqual(z.ability_uses_remaining["shout"], 0)
        with self.assertRaisesRegex(ValueError, "no uses"):
            use_monster_action(z, "shout")

    def test_critical_doubles_dice_not_modifier(self):
        from combat_engine import roll_damage
        with patch("combat_engine.random.randint", side_effect=[4, 5]):
            self.assertEqual(roll_damage("1d6+2", critical=True), 11)
        with patch("combat_engine.random.randint", side_effect=[20, 4, 5]):
            result = json.loads(execute_tool("roll_monster_attack", {
                "attacker_name": "Zombie", "attack_bonus": 3,
                "target_ac": 16, "damage_dice": "1d6+2"}, None))
        self.assertEqual(result["damage"], 11)
        self.assertTrue(result["critical"])

    def test_unknown_passive_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported passive"):
            validate_monster_abilities([MonsterAbility(id="mystery", name="Mystery")])

    def test_legacy_monster_is_compatible(self):
        m = Monster(name="Goblin", ac=13, hp=7, attack_bonus=4, damage_dice="1d6+2")
        self.assertEqual(m.abilities, [])
        old = Combatant(name="Goblin", initiative=10, is_player=False,
                        hp=7, max_hp=7, ac=13)
        self.assertEqual(apply_monster_damage(old, 3)["remaining_hp"], 4)

    def test_saved_combatant_restores_abilities_and_resources(self):
        z = zombie(20)
        z.abilities.append(MonsterAbility(id="breath", name="Breath", type="action",
            mechanics={"recharge_min": 5}))
        initialize_monster_resources(z)
        use_monster_action(z, "breath")
        restored = Combatant.model_validate(json.loads(z.model_dump_json()))
        self.assertFalse(restored.ability_ready["breath"])
        self.assertEqual(restored.saving_throws["con"], 3)
        self.assertEqual(restored.abilities[0].id, "undead_fortitude")

    def test_srd_catalog_zombie_has_expected_traits(self):
        # The active adventure is interchangeable and need not contain zombies.
        # Verify the reusable SRD template and its combat projection directly.
        from rules_catalog import resolve_monster_template

        raw = resolve_monster_template({"template": "zombie"})
        m = Monster.model_validate(raw)
        self.assertEqual(m.saving_throws["con"], 3)
        self.assertEqual(m.saving_throws["wis"], 0)
        self.assertIn("poison", m.damage_immunities)
        self.assertIn("poisoned", m.condition_immunities)
        self.assertIn("undead_fortitude", [a.id for a in m.abilities])

    def test_tool_persistence_on_resolution(self):
        z = zombie()
        saved = []
        state = SimpleNamespace(party=SimpleNamespace(combat=CombatState(active=True, order=[z])),
                                save_party=lambda: saved.append(True))
        # An omitted critical flag is normal; the fortitude save is automatic.
        with patch("combat_engine.random.randint", return_value=16):
            result = json.loads(execute_tool("damage_monster", {"monster_name": "Zombie 1",
                                  "damage": 10, "damage_type": "slashing"}, state))
        self.assertNotIn("error", result)
        self.assertEqual(z.hp, 1)
        self.assertEqual(len(saved), 1)
        z.hp = 8
        result = json.loads(execute_tool("damage_monster", {"monster_name": "Zombie 1",
                              "damage": 10, "damage_type": "radiant", "critical": False}, state))
        self.assertTrue(result["defeated"])
        self.assertEqual(len(saved), 2)


if __name__ == "__main__":
    unittest.main()
