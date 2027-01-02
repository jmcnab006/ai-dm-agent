"""Regression tests for persistent trigger dispatch."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from engines.combat.persistent_effects import (
    add_effect, tick_effects,
)
from state_manager import Character, Combatant, CombatState, PartyState
from tools import execute_tool


class PersistentTriggerDispatchTests(unittest.TestCase):
    def setUp(self):
        self.caster = Combatant(name="Eryn", initiative=20, hp=30, max_hp=30, ac=12, is_player=True)
        self.target = Combatant(name="Mara", initiative=10, hp=40, max_hp=40, ac=15, is_player=True)
        self.monster = Combatant(name="Ghoul", initiative=5, hp=40, max_hp=40, ac=12, is_player=False)
        self.combat = CombatState(active=True, round_num=1, turn_index=1,
            order=[self.caster, self.target, self.monster])
        self.party = PartyState(current_node="room", combat=self.combat,
            characters=[Character(name="Mara", **{"class": "Fighter"}, hp=40, max_hp=40, ac=15)])
        self.saves = 0
        self.state = SimpleNamespace(party=self.party, save_party=self._save)

    def _save(self):
        self.saves += 1



    def test_recurring_damage_executes_once_per_boundary(self):
        add_effect(self.combat, self.target, name="Fire", source="spell", triggers=[{
            "event": "turn_ended", "activation": "automatic", "conditions": {"always": True},
            "effects": [{"op": "apply_damage", "amount": 5, "damage_type": "fire"}]}])
        tick_effects(self.state, self.target, "end")
        self.assertEqual(self.target.hp, 35)
        tick_effects(self.state, self.target, "end")
        self.assertEqual(self.target.hp, 35)
        self.combat.round_num += 1
        tick_effects(self.state, self.target, "end")
        self.assertEqual(self.target.hp, 30)
        self.assertEqual(self.party.characters[0].hp, 30)
        self.assertIsNone(self.party.pending)

if __name__ == "__main__":
    unittest.main()
