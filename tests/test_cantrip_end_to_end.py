"""Cross-entry cantrip contracts: typed damage, persistence, concentration, HUD."""
import unittest
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from rich.console import Console

from catalog_actions import resolve_catalog_action
from engines.narrative.exploration_clock import advance_exploration
from rules_catalog import load_entry
from state_manager import Character, CombatState, Combatant, PartyState
from ui.render import build_party_renderable


class CantripLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.eryn = Character(name="Eryn", **{"class": "Wizard"}, hp=24, max_hp=24,
                              ac=12, level=5, spell_save_dc=15)
        self.mara = Character(name="Mara", **{"class": "Fighter"}, hp=24, max_hp=24, ac=17)
        self.party = PartyState(current_node="crypt", characters=[self.eryn, self.mara])
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None,
            module=SimpleNamespace(overview=SimpleNamespace(title="Test")),
            active_node=SimpleNamespace(name="Crypt"))

    def cast(self, identifier, **kwargs):
        return resolve_catalog_action(self.state, dict(kind="spell", id=identifier,
             actor="Eryn", **kwargs))

    def hud(self):
        out = StringIO()
        Console(file=out, width=250, force_terminal=False).print(build_party_renderable(self.state))
        return out.getvalue()

    def test_guidance_trigger_filters_skill(self):
        from engines.rules.status_effects import roll_modifier
        self.cast("guidance", targets=["Mara"], effect_choice="Stealth")
        with patch("engines.rules.status_effects.random.randint", return_value=3):
            self.assertEqual(roll_modifier(self.state, self.mara, "ability_check", skill="stealth", reported_total=12)["total"], 15)
            self.assertEqual(roll_modifier(self.state, self.mara, "ability_check", skill="perception", reported_total=12)["total"], 12)
            self.assertEqual(roll_modifier(self.state, self.mara, "attack_roll", reported_total=12)["total"], 12)

    def test_target_relative_cantrip_expiration(self):
        from engines.combat.persistent_effects import add_effect, tick_effects
        caster = Combatant(name="Eryn", initiative=10, is_player=True, hp=24, max_hp=24, ac=12)
        target = Combatant(name="Enemy", initiative=5, is_player=False, hp=24, max_hp=24, ac=12)
        combat = CombatState(active=True, order=[caster, target])
        for identifier, phase in (("shocking_grasp", "start"), ("vicious_mockery", "end")):
            effects = load_entry("spells", identifier)["effects"]
            spec = effects[-1] if identifier == "shocking_grasp" else effects[-1]["on_failure"][-1]
            add_effect(combat, target, caster=caster, **{k: v for k, v in spec.items() if k != "op"})
            tick_effects(SimpleNamespace(party=SimpleNamespace(combat=combat, characters=[])), caster, phase)
            self.assertTrue(target.effect_state["active_effects"])
            tick_effects(SimpleNamespace(party=SimpleNamespace(combat=combat, characters=[])), target, phase)
            self.assertFalse(target.effect_state["active_effects"])

    def test_all_damage_cantrip_effects_have_typed_damage(self):
        damage_types = {
            "acid_splash": {"acid"}, "chill_touch": {"necrotic"},
            "eldritch_blast": {"force"}, "fire_bolt": {"fire"},
            "poison_spray": {"poison"}, "ray_of_frost": {"cold"},
            "sacred_flame": {"radiant"}, "shocking_grasp": {"lightning"},
            "starry_wisp": {"radiant"}, "vicious_mockery": {"psychic"},
            "sorcerous_burst": {"acid", "cold", "fire", "lightning", "poison", "psychic", "thunder"},
            "true_strike": {"radiant", "bludgeoning", "piercing", "slashing"},
        }
        def types(effects):
            found = set()
            for effect in effects:
                if effect.get("op") == "apply_damage":
                    found |= set(effect.get("damage_type_choice", []))
                    if effect.get("damage_type"):
                        found.add(effect["damage_type"])
                if effect.get("op") == "projectile_sequence":
                    found.add(effect["damage_type"])
                for nested in ("on_success", "on_failure", "effects"):
                    found |= types(effect.get(nested, []))
            return found
        for identifier, expected in damage_types.items():
            with self.subTest(identifier=identifier):
                self.assertEqual(types(load_entry("spells", identifier)["effects"]), expected)

    def test_declared_damage_choice_uses_actual_type_and_defenses(self):
        self.party.combat = CombatState(active=True, turn_phase="active_turn", order=[
            Combatant(name="Eryn", initiative=10, is_player=True, hp=24, max_hp=24, ac=12),
            Combatant(name="Undead", initiative=5, is_player=False, hp=40, max_hp=40,
                      ac=10, damage_immunities=["poison"])])
        target = self.party.combat.order[1]
        poison = self.cast("sorcerous_burst", targets=["Undead"], hit_total=20,
                           damage=12, damage_type="poison")
        self.assertEqual(target.hp, 40)
        self.assertEqual(poison["targets"][0]["events"][0]["effect"], "apply_damage")
        with self.assertRaisesRegex(ValueError, "damage_type"):
            self.cast("sorcerous_burst", targets=["Undead"], hit_total=20,
                      damage=12, damage_type="force")
        fire = self.cast("sorcerous_burst", targets=["Undead"], hit_total=20,
                         damage=12, damage_type="fire")
        self.assertEqual(target.hp, 28)
        self.assertEqual(fire["targets"][0]["events"][0]["damage"], 12)

    def test_guidance_replaced_by_dancing_lights_reconciles_hud(self):
        self.cast("guidance", targets=["Mara"], effect_choice="Stealth")
        self.assertIn("Concentrating: Guidance", self.hud())
        self.assertIn("Guidance", self.mara.effect_state["active_effects"][0]["name"])
        self.cast("dancing_lights", object_confirmed=True, object_name="lights")
        self.assertEqual(self.eryn.concentration["effect"], "Dancing Lights")
        self.assertFalse(self.mara.effect_state["active_effects"])
        self.assertIn("Concentrating: Dancing", self.hud())
        self.assertNotIn("Concentrating: Guidance", self.hud())

    def test_dancing_lights_replaced_by_guidance_clears_environment(self):
        self.cast("dancing_lights", object_confirmed=True, object_name="lights")
        self.assertIn("Dancing Lights", self.party.environment.lighting)
        self.cast("guidance", targets=["Mara"], effect_choice="Stealth")
        self.assertEqual(self.party.world_lights, [])
        self.assertEqual(self.party.environment.lighting_effects, [])
        self.assertIn("Concentrating: Guidance", self.hud())
        self.assertNotIn("Concentrating: Dancing Lights", self.hud())

    def test_nonconcentration_cantrip_does_not_replace_focus(self):
        self.cast("guidance", targets=["Mara"], effect_choice="Stealth")
        self.cast("light", object_confirmed=True, object_name="quarterstaff")
        self.assertEqual(self.eryn.concentration["effect"], "Guidance")
        self.assertEqual(len(self.mara.effect_state["active_effects"]), 1)
        self.assertEqual(len(self.party.world_lights), 1)

    def test_concentration_light_expiry_clears_hud(self):
        self.cast("dancing_lights", object_confirmed=True, object_name="lights")
        advance_exploration(self.state, activity="move", seconds=60)
        self.assertIsNone(self.eryn.concentration)
        self.assertEqual(self.party.world_lights, [])
        self.assertNotIn("Concentrating: Dancing Lights", self.hud())

    def test_combat_light_replaces_status_and_updates_both_states(self):
        self.party.combat = CombatState(active=True, turn_phase="active_turn", order=[
            Combatant(name="Eryn", is_player=True, initiative=15, hp=24, max_hp=24, ac=12),
            Combatant(name="Mara", is_player=True, initiative=10, hp=24, max_hp=24, ac=17)])
        self.cast("guidance", targets=["Mara"], effect_choice="Stealth")
        self.cast("dancing_lights", object_confirmed=True, object_name="lights")
        self.assertEqual(self.eryn.concentration["effect"], "Dancing Lights")
        self.assertEqual(self.party.combat.order[0].concentration["effect"], "Dancing Lights")
        self.assertFalse(self.party.combat.order[1].effect_state.get("active_effects"))
        self.assertFalse(self.mara.effect_state.get("active_effects"))
        self.assertIn("Concentrating: Dancing", self.hud())


if __name__ == "__main__":
    unittest.main()

class CantripCleanupTests(unittest.TestCase):
    def setUp(self):
        self.sheet = Character(name="Eryn", **{"class": "Wizard"}, hp=20, max_hp=20, ac=12)
        self.party = PartyState(current_node="hall", characters=[self.sheet])
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None)

    def cast(self, key, **kw):
        return resolve_catalog_action(self.state, dict(kind="spell", id=key, actor="Eryn", **kw))

    def test_dismissed_concentration_light_releases_focus(self):
        self.cast("dancing_lights", object_confirmed=True, object_name="lanterns")
        self.assertIsNotNone(self.sheet.concentration)
        self.cast("dancing_lights", light_action="end")
        self.assertIsNone(self.sheet.concentration)
        self.assertEqual(self.party.environment.lighting_effects, [])

    def test_world_concentration_dispelled_by_other_spell(self):
        self.cast("dancing_lights", object_confirmed=True, object_name="lights")
        first = self.party.world_lights[0]
        self.cast("darkness", object_confirmed=True, object_name="gate",
                  overlap_light_ids=[first.id])
        self.assertEqual([x.name for x in self.party.world_lights], ["Darkness"])
        self.assertEqual(self.sheet.concentration["effect"], "Darkness")

    def test_two_casters_focus_is_independent(self):
        other = Character(name="Mara", **{"class": "Cleric"}, hp=25, max_hp=25, ac=15)
        self.party.characters.append(other)
        self.cast("dancing_lights", object_confirmed=True, object_name="Eryn lights")
        resolve_catalog_action(self.state, {"kind": "spell", "id": "guidance", "actor": "Mara",
                                            "targets": ["Eryn"], "effect_choice": "Stealth"})
        self.assertEqual(self.sheet.concentration["effect"], "Dancing Lights")
        self.assertEqual(other.concentration["effect"], "Guidance")
        self.assertEqual(len(self.party.world_lights), 1)
        self.assertEqual(len(self.sheet.effect_state["active_effects"]), 1)

    def test_combat_dismissal_clears_mirrored_focus(self):
        self.party.combat = CombatState(active=True, turn_phase="active_turn", order=[
            Combatant(name="Eryn", is_player=True, initiative=15, hp=20, max_hp=20, ac=12)])
        self.cast("dancing_lights", object_confirmed=True, object_name="lights")
        self.cast("dancing_lights", light_action="end")
        self.assertIsNone(self.sheet.concentration)
        self.assertIsNone(self.party.combat.order[0].concentration)

    def test_concentration_replacement_survives_json_roundtrip(self):
        self.cast("dancing_lights", object_confirmed=True, object_name="lights")
        self.cast("guidance", targets=["Eryn"], effect_choice="Arcana")
        restored = PartyState.model_validate_json(self.party.model_dump_json())
        self.assertEqual(restored.world_lights, [])
        self.assertEqual(restored.characters[0].concentration["effect"], "Guidance")
        self.assertEqual(restored.characters[0].effect_state["active_effects"][0]["name"], "Guidance")
