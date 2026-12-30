"""Regression tests for readable inventory and short/full character names."""
import unittest
from types import SimpleNamespace
from rich.console import Console
from state_manager import Character, PartyState
from ui.render import build_party_renderable
from combat_shorthand import expand_inline_combat
from tools import execute_tool
import json


class HudIdentityTests(unittest.TestCase):
    def setUp(self):
        self.character = Character.model_validate({
            "name": "Lyra", "full_name": "Lyra Brightblade", "race": "Elf",
            "class": "Rogue", "hp": 12, "max_hp": 18, "ac": 15,
            "inventory": [{"name": "Dagger", "quantity": 3, "equipped": True},
                          {"name": "Potion of Healing"}],
        })
        self.state = SimpleNamespace(
            party=PartyState(current_node="test", characters=[self.character]),
            module=SimpleNamespace(overview=SimpleNamespace(title="Test Adventure")),
            active_node=SimpleNamespace(name="Test Room"),
            save_party=lambda: None,
        )

    def test_race_full_name_inventory_comma_separated(self):
        from io import StringIO
        stream = StringIO()
        console = Console(file=stream, width=180, force_terminal=False, color_system=None)
        console.print(build_party_renderable(self.state))
        rendered = stream.getvalue()
        self.assertIn("Race", rendered)
        self.assertIn("Elf", rendered)
        self.assertIn("Lyra Brightblade", rendered)
        self.assertIn("Dagger (3) [equipped]", rendered)
        self.assertIn("Potion of Healing", rendered)
        self.assertIn("Dagger (3) [equipped], Potion of Healing", rendered)

    def test_short_name_remains_tool_identity(self):
        result = json.loads(execute_tool("update_hp", {
            "character_name": "Lyra Brightblade", "delta": 2,
        }, self.state))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["character"], "Lyra")
        self.assertEqual(self.character.hp, 14)


if __name__ == "__main__":
    unittest.main()
