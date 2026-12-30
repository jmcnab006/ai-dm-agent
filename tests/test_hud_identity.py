"""Regression tests for readable inventory and short/full character names."""
import unittest
from types import SimpleNamespace
from rich.console import Console
from state_manager import Character, PartyState
from ui.render import build_party_renderable, build_inventory_renderable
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
        self.assertIn("Dagger (3)", rendered)
        self.assertIn("Potion of Healing", rendered)
        self.assertIn("Dagger (3), Potion of Healing", rendered)

    def test_equipped_items_bold_cyan_and_first(self):
        from state_manager import InventoryItem
        items = [
            InventoryItem(name="Rope"),
            InventoryItem(name="Shield", equipped=True),
            InventoryItem(name="Potion of Healing"),
            InventoryItem(name="Dagger", quantity=2, equipped=True),
        ]
        original_names = [item.name for item in items]
        rendered = build_inventory_renderable(items)
        self.assertEqual(str(rendered), "Shield, Dagger (2), Rope, Potion of Healing")
        self.assertEqual([item.name for item in items], original_names)
        spans = [(str(rendered)[span.start:span.end], span.style) for span in rendered.spans]
        self.assertEqual(spans, [("Shield", "bold cyan"), ("Dagger (2)", "bold cyan")])

    def test_inventory_empty_and_literal_brackets(self):
        from state_manager import InventoryItem
        self.assertEqual(str(build_inventory_renderable([])), "—")
        text = build_inventory_renderable([InventoryItem(name="Odd [blue] relic", equipped=True)])
        self.assertEqual(str(text), "Odd [blue] relic")
        self.assertEqual(text.spans[0].style, "bold cyan")

    def test_short_name_remains_tool_identity(self):
        result = json.loads(execute_tool("update_hp", {
            "character_name": "Lyra Brightblade", "delta": 2,
        }, self.state))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["character"], "Lyra")
        self.assertEqual(self.character.hp, 14)


if __name__ == "__main__":
    unittest.main()
