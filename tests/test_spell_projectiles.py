"""Rules and atomicity tests for catalog-driven multi-projectile spells."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from rules_catalog import load_entry
from state_manager import Combatant, Character, CombatState, PartyState


class ProjectileSpellTests(unittest.TestCase):
    def setUp(self):
        self.caster = Combatant(name="Eryn", initiative=16, hp=22, max_hp=22, ac=12, is_player=True)
        self.one = Combatant(name="Sailor 1", initiative=10, hp=40, max_hp=40, ac=12, is_player=False)
        self.two = Combatant(name="Sailor 2", initiative=8, hp=40, max_hp=40, ac=15, is_player=False)
        self.sheet = Character(name="Eryn", **{"class": "Warlock"}, hp=22, max_hp=22, ac=12, level=1)
        self.combat = CombatState(active=True, round_num=1, turn_index=0,
                                  order=[self.caster, self.one, self.two])
        self.party = PartyState(current_node="deck", characters=[self.sheet], combat=self.combat)
        self.saved = 0
        def save():
            self.saved += 1
        self.state = SimpleNamespace(party=self.party, save_party=save)

    def cast(self, spell, projectiles, **kw):
        return resolve_catalog_action(self.state, {"kind": "spell", "id": spell,
            "actor": "Eryn", "targets_confirmed": True, "projectiles": projectiles, **kw})

    def test_catalog_entries_and_effect_validation(self):
        for key in ("eldritch_blast", "scorching_ray", "magic_missile"):
            entry = load_entry("spells", key)
            self.assertEqual(entry["resolution"], "effects")
            self.assertEqual(entry["effects"][0]["op"], "projectile_sequence")

    def test_eldritch_blast_separate_beams_and_repeated_targets(self):
        self.sheet.level = 5
        out = self.cast("eldritch_blast", [
            {"target": "Sailor 1", "hit_total": 12, "damage": 5},
            {"target": "Sailor 1", "hit_total": 17, "damage": 7}])
        self.assertEqual([x["hit"] for x in out["projectiles"]], [True, True])
        self.assertEqual([x["remaining_hp"] for x in out["projectiles"]], [35, 28])
        self.assertEqual(self.one.hp, 28)
        self.assertEqual(self.saved, 1)

    def test_single_ray_miss_does_not_block_other_ray(self):
        self.sheet.level = 5
        out = self.cast("eldritch_blast", [
            {"target": "Sailor 1", "hit_total": 4, "damage": 9},
            {"target": "Sailor 2", "hit_total": 17, "damage": 6}])
        self.assertEqual([x["hit"] for x in out["projectiles"]], [False, True])
        self.assertEqual(self.one.hp, 40)
        self.assertEqual(self.two.hp, 34)

    def test_scorching_ray_upcast_increases_rays(self):
        out = self.cast("scorching_ray", [
            {"target": "Sailor 1", "hit_total": 14, "damage": 3},
            {"target": "Sailor 2", "hit_total": 14, "damage": 9},
            {"target": "Sailor 2", "hit_total": 15, "damage": 4},
            {"target": "Sailor 1", "hit_total": 14, "damage": 7}], slot_level=3)
        self.assertEqual(out["projectile_count"], 4)
        self.assertEqual(self.one.hp, 30)
        self.assertEqual(self.two.hp, 36)

    def test_magic_missile_allocation_and_confirmed_block(self):
        out = self.cast("magic_missile", [
            {"target": "Sailor 1", "damage": 3},
            {"target": "Sailor 2", "damage": 4, "blocked": True},
            {"target": "Sailor 1", "damage": 2}])
        self.assertEqual([x["hit"] for x in out["projectiles"]], [True, False, True])
        self.assertEqual(self.one.hp, 35)
        self.assertEqual(self.two.hp, 40)

    def test_magic_missile_upcast_declared_level_and_no_attack_rolls(self):
        missiles = [{"target": "Sailor 1", "damage": 2} for _ in range(5)]
        out = self.cast("magic_missile", missiles, slot_level=3)
        self.assertEqual(out["projectile_count"], 5)
        self.assertEqual(self.one.hp, 30)
        with self.assertRaisesRegex(ValueError, "Automatic projectiles"):
            self.cast("magic_missile", [{"target": "Sailor 1", "hit_total": 20}] * 3)

    def test_cantrip_rejects_spell_slot_and_missing_player_attack(self):
        with self.assertRaisesRegex(ValueError, "Invalid spell slot"):
            self.cast("eldritch_blast", [{"target": "Sailor 1", "hit_total": 19}], slot_level=1)
        with self.assertRaisesRegex(ValueError, "hit_total"):
            self.cast("eldritch_blast", [{"target": "Sailor 1"}])
        self.assertEqual(self.one.hp, 40)
        self.assertEqual(self.saved, 0)

    def test_nat_one_and_nat_twenty(self):
        self.sheet.level = 5
        with patch("engines.rules.projectiles.roll_damage", return_value=14) as roll:
            out = self.cast("eldritch_blast", [
                {"target": "Sailor 1", "hit_total": 50, "natural": 1},
                {"target": "Sailor 2", "hit_total": 1, "natural": 20}])
        roll.assert_called_once_with("1d10", critical=True)
        self.assertFalse(out["projectiles"][0]["hit"])
        self.assertTrue(out["projectiles"][1]["hit"])
        self.assertEqual(self.two.hp, 26)

    def test_preflight_rejects_partial_or_unconfirmed_allocation_without_mutation(self):
        pending = resolve_catalog_action(self.state, {"kind": "spell", "id": "magic_missile", "actor": "Eryn",
            "projectiles": [{"target": "Sailor 1", "damage": 4}]})
        self.assertEqual(pending["status"], "pending_targeting")
        self.assertEqual(self.saved, 0)
        for projectiles in (
            [{"target": "Sailor 1", "damage": 4}],
            [{"target": "Sailor 1", "damage": 4}, {"target": "Bogus", "damage": 4}, {"target": "Sailor 1", "damage": 4}],
            [{"target": "Sailor 1", "damage": 4}, {"target": "Sailor 1", "damage": -1}, {"target": "Sailor 1", "damage": 4}],
        ):
            with self.assertRaises(ValueError):
                self.cast("magic_missile", projectiles)
        self.assertEqual(self.one.hp, 40)
        self.assertEqual(self.saved, 0)

    def test_cantrip_scaling_requires_complete_declaration(self):
        self.sheet.level = 17
        with self.assertRaisesRegex(ValueError, "Exactly 4"):
            self.cast("eldritch_blast", [{"target": "Sailor 1", "hit_total": 19}])

    def test_legacy_single_target_spells_remain_unchanged(self):
        out = resolve_catalog_action(self.state, {"kind": "spell", "id": "fire_bolt", "actor": "Eryn",
            "targets": ["Sailor 1"], "hit_total": 13, "damage": 5})
        self.assertEqual(out["targets"][0]["remaining_hp"], 35)

    def test_manual_complex_spells_remain_manual(self):
        for key in ("arcane_sword", "prismatic_spray"):
            with self.subTest(key=key):
                self.assertEqual(load_entry("spells", key)["resolution"], "manual")


if __name__ == "__main__":
    unittest.main()
