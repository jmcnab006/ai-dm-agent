"""Safety and integration tests for generic sustained spell effects."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from rich.console import Console
from io import StringIO
from jsonschema import Draft202012Validator
from state_manager import Combatant, CombatState, Character, PartyState
from combat_events import turn_start, turn_end, begin_concentration
from engines.combat.persistent_effects import add_effect, tick_effects
from effect_handlers import MechanicalContext, execute_effects
from ui.render import build_party_renderable


def unit(name, player=True):
    return Combatant(name=name, initiative=10, is_player=player, hp=18, max_hp=18, ac=15)


class PersistentEffectsTests(unittest.TestCase):
    def setUp(self):
        self.caster, self.target = unit("Eryn"), unit("Mara")
        self.combat = CombatState(active=True, order=[self.caster, self.target])

    def test_duration_and_start_end_trigger(self):
        add_effect(self.combat, self.target, name="Test Ward", source="spell", rounds=2,
                   triggers=[{"event": "turn_started", "activation": "automatic", "conditions": {"always": True}, "effects": [{"op": "apply_damage", "amount": 3, "damage_type": "fire"}]}])
        events = turn_start(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target)
        self.assertIn("effect_triggered", [e["type"] for e in events])
        self.assertEqual(self.target.hp, 15)
        self.assertEqual(turn_end(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target), [])
        turn_start(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target)
        self.assertEqual([e["type"] for e in turn_end(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target)], ["effect_expired"])

    def test_declarative_damage_usage_survives_reload(self):
        trigger = {"event": "turn_started", "activation": "automatic",
                   "conditions": {"always": True}, "usage": {"limit": 1},
                   "effects": [{"op": "apply_damage", "damage_type": "fire", "amount": 3}]}
        add_effect(self.combat, self.target, name="Burn", source="test", rounds=3,
                   triggers=[trigger])
        first = tick_effects(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target, "start")
        self.assertEqual(first[0]["events"][0]["damage"], 3)
        self.assertEqual(self.target.hp, 15)
        self.assertEqual(tick_effects(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target, "start"), [])
        saved = CombatState.model_validate(self.combat.model_dump())
        saved.round_num += 1
        self.assertEqual(tick_effects(SimpleNamespace(party=SimpleNamespace(combat=saved, characters=[])), saved.order[1], "start"), [])
        self.assertEqual(len(saved.effect_events), 0)
        self.assertEqual(saved.order[1].hp, 15)

    def test_recurring_declarative_damage_once_per_turn(self):
        trigger = {"event": "turn_started", "activation": "automatic",
                   "conditions": {"always": True},
                   "effects": [{"op": "apply_damage", "damage_type": "fire", "amount": 3}]}
        add_effect(self.combat, self.target, name="Burn", source="test", triggers=[trigger])
        state = SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[]))
        tick_effects(state, self.target, "start")
        tick_effects(state, self.target, "start")
        self.assertEqual(self.target.hp, 15)
        self.combat.round_num += 1
        tick_effects(state, self.target, "start")
        self.assertEqual(self.target.hp, 12)
        self.assertEqual(self.combat.effect_events, [])

    def test_repeated_save_is_due_not_rolled(self):
        add_effect(self.combat, self.target, name="Binding", source="spell", trigger_at="end",
                   repeat_save={"ability": "wis", "dc": 14})
        events = turn_end(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target)
        self.assertEqual(events[0]["type"], "effect_save_due")
        self.assertEqual(events[0]["dc"], 14)
        self.assertEqual(self.target.conditions, [])

    def test_concentration_break_and_replacement(self):
        add_effect(self.combat, self.target, name="Blessed", source="spell", concentration=True,
                   caster=self.caster, rounds=10)
        saved = CombatState.model_validate(self.combat.model_dump())
        self.assertEqual(len(saved.order[1].effect_state["active_effects"]), 1)
        begin_concentration(self.caster, "Other spell")
        events = tick_effects(SimpleNamespace(party=SimpleNamespace(combat=self.combat, characters=[])), self.target, "start")
        self.assertEqual(events[0]["reason"], "concentration_ended")
        self.assertEqual(self.target.effect_state["active_effects"], [])

    def test_effect_handler_and_hud(self):
        state = SimpleNamespace(party=SimpleNamespace(combat=self.combat))
        ctx = MechanicalContext(state=state, actor=self.caster, target=self.target)
        execute_effects(ctx, [{"op": "start_persistent_effect", "name": "Longstrider", "rounds": 2}])
        self.assertEqual(self.target.effect_state["active_effects"][0]["name"], "Longstrider")
        char = Character(name="Mara", **{"class": "Ranger"}, hp=18, max_hp=18, ac=15)
        party = PartyState(current_node="room", characters=[char], combat=self.combat)
        hud_state = SimpleNamespace(party=party, module=SimpleNamespace(overview=SimpleNamespace(title="Test")),
                                    active_node=SimpleNamespace(name="Room"))
        out = StringIO()
        Console(file=out, width=180, force_terminal=False).print(build_party_renderable(hud_state))
        self.assertIn("Effects", out.getvalue())
        self.assertIn("Longstrider", out.getvalue())

    def test_invalid_inputs_are_rejected_before_mutation(self):
        for kwargs in ({"rounds": 0}, {"trigger_at": "mid"},
                       {"triggers": [{"event": "turn_started", "activation": "automatic", "conditions": {"always": True}, "effects": [{"op": "apply_damage", "amount": -2, "damage_type": "fire"}]}]},
                       {"repeat_save": {"ability": "str", "dc": "14"}, "trigger_at": "end"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                add_effect(self.combat, self.target, name="Bad", source="spell", **kwargs)
        self.assertFalse(self.target.effect_state.get("active_effects"))

    def test_character_schema_matches_saved_runtime_and_allows_custom_species(self):
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / "rules/schema/character.schema.json").read_text())
        validator = Draft202012Validator(schema)
        party = json.loads((root / "data/party.json").read_text())
        for character in party["characters"]:
            validator.validate(character)
        custom = Character(name="Test", **{"class": "Artificer"}, race="Aasimar", hp=10, max_hp=10, ac=13,
                           ability_scores=[10, 12, 14, 16, 13, 8], skills=["Arcana"])
        validator.validate(custom.model_dump(by_alias=True))


if __name__ == "__main__":
    unittest.main()
