"""SRD area damage, Chromatic Orb jumps and one-shot Acid Arrow timers."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from catalog_actions import resolve_catalog_action
from engines.combat.persistent_effects import tick_effects, resolve_pending_damage
from rules_catalog import load_entry
from state_manager import Combatant, Character, CombatState, PartyState


class SpellTargetPlanTests(unittest.TestCase):
    def setUp(self):
        self.caster = Combatant(name="Eryn", initiative=20, hp=40, max_hp=40, ac=12, is_player=True)
        self.one = Combatant(name="Sailor 1", initiative=10, hp=250, max_hp=250, ac=12, is_player=False)
        self.two = Combatant(name="Sailor 2", initiative=8, hp=250, max_hp=250, ac=14, is_player=False)
        self.sheet = Character(name="Eryn", **{"class": "Wizard"}, hp=40, max_hp=40, ac=12, level=17)
        self.combat = CombatState(active=True, round_num=1, turn_index=0,
                                  order=[self.caster, self.one, self.two])
        self.party = PartyState(current_node="deck", characters=[self.sheet], combat=self.combat)
        self.saves = 0
        def persist():
            self.saves += 1
        self.state = SimpleNamespace(party=self.party, save_party=persist)

    def cast(self, name, **kw):
        return resolve_catalog_action(self.state, {"kind": "spell", "id": name,
                                      "actor": "Eryn", **kw})

    def test_catalogs_have_new_ops(self):
        for name, op in (("ice_knife", "area_sequence"), ("meteor_swarm", "area_sequence"),
                         ("chromatic_orb", "chain_attack"), ("acid_arrow", "delayed_attack")):
            with self.subTest(name=name):
                entry = load_entry("spells", name)
                self.assertEqual(entry["resolution"], "effects")
                self.assertEqual(entry["effects"][0]["op"], op)

    def test_meteor_overlapping_areas_only_once_and_split_damage(self):
        with patch("engines.rules.area_and_chain.resolve_save", return_value={"success": False}):
            result = self.cast("meteor_swarm", targets_confirmed=True,
                areas=[["Sailor 1", "Sailor 2"], ["Sailor 1"], ["Sailor 2"], ["Sailor 1"]],
                area_damage={"fire": 10, "bludgeoning": 12}, save_dc=17)
        self.assertEqual(result["affected_count"], 2)
        self.assertEqual(self.one.hp, 228)
        self.assertEqual(self.two.hp, 228)
        self.assertEqual(self.saves, 1)

    def test_positioned_area_geometry_uses_known_coordinates(self):
        self.caster.position = (40, 40)
        self.one.position = (10, 0)
        self.two.position = (12, 0)
        with patch("engines.rules.area_and_chain.resolve_save", return_value={"success": False}):
            result = self.cast("ice_knife", targets_confirmed=True,
                area_geometry=[{"shape": "circle", "center": [10, 0], "radius": 5}],
                initial_target="Sailor 1", hit_total=1, save_dc=14,
                area_damage={"cold": 5})
        self.assertEqual(result["affected_count"], 2)
        self.assertEqual(self.one.hp, 245)
        self.assertEqual(self.two.hp, 245)

    def test_area_geometry_with_unknown_position_is_not_guessed(self):
        self.caster.position = (40, 40)
        self.one.position = (10, 0)
        with self.assertRaisesRegex(ValueError, "Unknown position"):
            self.cast("ice_knife", targets_confirmed=True,
                area_geometry=[{"shape": "circle", "center": [10, 0], "radius": 5}],
                initial_target="Sailor 1", hit_total=18, save_dc=14,
                area_damage={"cold": 5})
        self.assertEqual(self.one.hp, 250)
        self.assertEqual(self.saves, 0)

    def test_area_geometry_rejects_conflicting_explicit_targets(self):
        self.caster.position = (40, 40)
        self.one.position = (10, 0)
        self.two.position = (12, 0)
        with self.assertRaisesRegex(ValueError, "either confirmed areas"):
            self.cast("ice_knife", targets_confirmed=True,
                areas=[["Sailor 1"]],
                area_geometry=[{"shape": "circle", "center": [10, 0], "radius": 5}],
                initial_target="Sailor 1", hit_total=18, save_dc=14,
                area_damage={"cold": 5})

    def test_meteor_save_halves_each_component(self):
        with patch("engines.rules.area_and_chain.resolve_save", return_value={"success": True}):
            self.cast("meteor_swarm", targets_confirmed=True,
                areas=[["Sailor 1"], [], [], []],
                area_damage={"fire": 9, "bludgeoning": 7}, save_dc=17)
        self.assertEqual(self.one.hp, 250 - 4 - 3)

    def test_ice_knife_explodes_even_on_attack_miss(self):
        with patch("engines.rules.area_and_chain.resolve_save", return_value={"success": False}):
            result = self.cast("ice_knife", targets_confirmed=True, slot_level=2,
                areas=[["Sailor 1", "Sailor 2"]], initial_target="Sailor 1",
                hit_total=1, area_damage={"cold": 9}, save_dc=14)
        self.assertFalse(result["attack_hit"])
        self.assertEqual(self.one.hp, 241)
        self.assertEqual(self.two.hp, 241)

    def test_ice_knife_piercing_only_to_hit_target(self):
        with patch("engines.rules.area_and_chain.resolve_save", return_value={"success": True}):
            self.cast("ice_knife", targets_confirmed=True,
                areas=[["Sailor 1", "Sailor 2"]], initial_target="Sailor 1",
                hit_total=20, initial_damage=7, area_damage={"cold": 9}, save_dc=14)
        self.assertEqual(self.one.hp, 243)
        self.assertEqual(self.two.hp, 250)

    def test_area_preflight_atomic_errors(self):
        for kwargs in (
            {"areas": [["Sailor 1"], [], []]},
            {"areas": [["Sailor 1"], [], [], ["Unrecognized"]]},
            {"areas": [["Sailor 1", "Sailor 1"], [], [], []]},
            {"areas": [["Sailor 1"], [], [], []], "area_damage": {"unknown": 100}},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.cast("meteor_swarm", targets_confirmed=True, save_dc=15, **kwargs)
        self.assertEqual(self.one.hp, 250)
        self.assertEqual(self.saves, 0)

    def test_chromatic_orb_matching_dice_leaps_once_per_creature(self):
        result = self.cast("chromatic_orb", targets_confirmed=True, damage_type="lightning",
            chain=[{"target": "Sailor 1", "hit_total": 20, "dice_faces": [2, 2, 5]},
                   {"target": "Sailor 2", "hit_total": 20, "dice_faces": [1, 2, 3]}])
        self.assertEqual(len(result["chain"]), 2)
        self.assertEqual(self.one.hp, 241)
        self.assertEqual(self.two.hp, 244)

    def test_chromatic_orb_requires_matching_faces_and_no_repeated_target(self):
        with self.assertRaisesRegex(ValueError, "cannot leap"):
            self.cast("chromatic_orb", targets_confirmed=True, damage_type="fire", slot_level=2,
                chain=[{"target": "Sailor 1", "hit_total": 20, "dice_faces": [1, 2, 3, 4]},
                       {"target": "Sailor 2", "hit_total": 20, "dice_faces": [1, 1, 3, 4]}])
        with self.assertRaisesRegex(ValueError, "only once"):
            self.cast("chromatic_orb", targets_confirmed=True, damage_type="fire", slot_level=2,
                chain=[{"target": "Sailor 1", "hit_total": 20, "dice_faces": [1, 1, 3, 4]},
                       {"target": "Sailor 1", "hit_total": 20, "dice_faces": [1, 1, 3, 4]}])
        self.assertEqual(self.one.hp, 250)

    def test_chromatic_orb_pending_when_additional_leap_possible(self):
        result = self.cast("chromatic_orb", targets_confirmed=True, damage_type="fire", slot_level=2,
            chain=[{"target": "Sailor 1", "hit_total": 20, "dice_faces": [2, 2, 3, 4]}])
        self.assertEqual(result["status"], "pending_targeting")
        self.assertEqual(self.one.hp, 250)
        self.assertEqual(self.saves, 0)

    def test_acid_arrow_delayed_one_shot_persisted(self):
        result = self.cast("acid_arrow", targets_confirmed=True, targets=["Sailor 1"],
            hit_total=17, initial_damage=11, delayed_damage=6)
        self.assertTrue(result["hit"])
        self.assertEqual(self.one.hp, 239)
        effects = self.one.effect_state.get("active_effects", [])
        self.assertEqual(len(effects), 1)
        emitted = tick_effects(self.combat, self.one, "end")
        self.assertEqual([e["type"] for e in emitted], ["effect_damage_due", "effect_expired"])
        self.assertEqual(self.one.hp, 239)
        self.assertEqual(len(self.combat.effect_events), 1)
        event_id = self.combat.effect_events[0]["id"]
        resolved = resolve_pending_damage(self.state, "Sailor 1", event_id)
        self.assertEqual(resolved["remaining_hp"], 233)
        with self.assertRaisesRegex(ValueError, "No unresolved"):
            resolve_pending_damage(self.state, "Sailor 1", event_id)
        self.assertEqual(tick_effects(self.combat, self.one, "end"), [])

    def test_acid_arrow_miss_splash_no_delay(self):
        out = self.cast("acid_arrow", targets_confirmed=True, targets=["Sailor 1"],
            hit_total=2, initial_damage=9)
        self.assertFalse(out["hit"])
        self.assertEqual(self.one.hp, 246)
        self.assertFalse(self.one.effect_state.get("active_effects"))


if __name__ == "__main__":
    unittest.main()
