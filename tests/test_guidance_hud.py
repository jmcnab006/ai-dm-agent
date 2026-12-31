"""Guidance must be visible to its target and concentrating caster."""
import unittest
from io import StringIO
from types import SimpleNamespace

from rich.console import Console

from catalog_actions import resolve_catalog_action
from state_manager import Character, Combatant, CombatState, PartyState
from ui.render import build_party_renderable
from engines.combat.persistent_effects import expire_character_concentration


class GuidanceHudTests(unittest.TestCase):
    def setUp(self):
        self.caster = Character(name="Eryn", **{"class": "Cleric"}, hp=20, max_hp=20, ac=12)
        self.target = Character(name="Mara", **{"class": "Fighter"}, hp=30, max_hp=30, ac=16)
        self.party = PartyState(current_node="room", characters=[self.caster, self.target])
        self.state = SimpleNamespace(party=self.party, save_party=lambda: None,
            module=SimpleNamespace(overview=SimpleNamespace(title="Test")),
            active_node=SimpleNamespace(name="Room"))

    def hud(self):
        output = StringIO()
        Console(file=output, width=240, force_terminal=False, color_system=None).print(
            build_party_renderable(self.state))
        return output.getvalue()

    def cast(self, target):
        return resolve_catalog_action(self.state, {"kind": "spell", "id": "guidance",
            "actor": "Eryn", "targets": [target], "effect_choice": "Stealth"})

    def test_exploration_target_effect_and_caster_concentration_visible(self):
        result = self.cast("Mara")
        self.assertEqual(result["status"], "resolved")
        self.assertEqual(self.caster.concentration["effect"], "Guidance")
        self.assertEqual(self.target.effect_state["active_effects"][0]["name"], "Guidance")
        view = self.hud()
        self.assertIn("Guidance", view)
        self.assertIn("Concentrating: Guidance", view)
        self.assertIn("Mara", view)

    def test_self_cast_and_expiry(self):
        self.cast("Eryn")
        self.assertIn("Concentrating: Guidance", self.hud())
        self.caster.concentration = None
        expire_character_concentration(self.party)
        self.assertNotIn("Guidance", self.hud())

    def test_combat_effect_and_concentration_visible(self):
        self.party.combat = CombatState(active=True, turn_phase="active_turn", order=[
            Combatant(name=c.name, is_player=True, initiative=10, hp=c.hp,
                max_hp=c.max_hp, ac=c.ac, speed=c.speed) for c in (self.caster, self.target)])
        self.cast("Mara")
        self.assertIn("Concentrating: Guidance", self.hud())
        self.assertEqual(self.party.combat.order[1].effect_state["active_effects"][0]["name"], "Guidance")

    def test_skill_selection_required_without_state_change(self):
        with self.assertRaisesRegex(ValueError, "skill"):
            resolve_catalog_action(self.state, {"kind": "spell", "id": "guidance",
                "actor": "Eryn", "targets": ["Mara"]})
        self.assertIsNone(self.caster.concentration)
        self.assertFalse(self.target.effect_state.get("active_effects"))


if __name__ == "__main__":
    unittest.main()
