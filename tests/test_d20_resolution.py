"""Phase 1-3: SRD D20 arithmetic, durable pending rolls and compact outcomes."""
from engines.rules.resolution import D20Request
import json
import unittest
from unittest.mock import Mock
from types import SimpleNamespace

from state_manager import Character, PartyState
from engines.rules.resolution import (
    D20Request, resolve_d20, request_check, submit_check, ability_modifier,
    proficiency_bonus, mode_for,
)
from agent.orchestrator import AgentOrchestrator
from agent.intent_router import IntentRouter
from agent.tool_registry import ToolRegistry


class DummyState:
    def __init__(self):
        self.party = PartyState(current_node="beach", characters=[Character(
            name="Lyra", class_name="Rogue", hp=10, max_hp=10, ac=14,
            level=5, ability_scores=[9, 16, 12, 14, 13, 10],
            skills=["Perception", "Stealth"], saves=["Dexterity"]
        )])
        self.saved = []
        self.history = []

    def save_party(self):
        # Simulate actual JSON save/load to detect schema persistence issues.
        self.saved.append(self.party.model_dump_json(by_alias=True))

    def save_history(self, messages):
        self.history = list(messages)


class D20Tests(unittest.TestCase):
    def setUp(self):
        self.state = DummyState()
        self.actor = self.state.party.characters[0]

    def test_catalog_automatic_modifiers_and_persisted_result(self):
        from unittest.mock import patch
        from catalogs.registry import load_entry
        for name in ("bless", "guidance"):
            spec = load_entry("spells", name)["effects"][0]
            self.actor.effect_state.setdefault("active_effects", []).append({
                "id": name, "name": spec["name"], "source": "spell",
                "choice": "perception", "triggers": spec["triggers"]})
        for kind, skill, expected in (("attack_roll", None, 15),
                                      ("saving_throw", None, 15),
                                      ("ability_check", "perception", 15),
                                      ("ability_check", "stealth", 12)):
            request = D20Request(actor="Lyra", kind=kind, ability="wis", skill=skill, dc=14)
            request_check(self.state, request)
            with patch("engines.rules.status_effects.random.randint", return_value=3) as die:
                result = submit_check(self.state, total=12)["result"]
                self.assertEqual(result["total"], expected)
                self.assertEqual(result["reported_total"], 12)
                self.assertEqual(result["success"], expected >= 14)
                self.assertEqual(die.call_count, int(expected == 15))
                with self.assertRaises(ValueError):
                    submit_check(self.state, total=12)
            restored = PartyState.model_validate_json(self.state.saved[-1])
            self.assertEqual(restored.last_resolution.total, expected)
            self.assertEqual(restored.last_resolution.status_modifiers, result["status_modifiers"])

    def test_srd_ability_and_proficiency_math(self):
        self.assertEqual(ability_modifier(9), -1)
        self.assertEqual(ability_modifier(16), 3)
        self.assertEqual(proficiency_bonus(5), 3)
        with self.assertRaises(ValueError):
            ability_modifier(35)

    def test_proficiency_expertise_and_override(self):
        request = D20Request(actor="Lyra", kind="ability_check", ability="wis",
                             skill="perception", dc=15)
        result = resolve_d20(self.state, request, self.actor, total=18)
        self.assertTrue(result.success)
        self.assertEqual(result.modifier_breakdown, {"ability": 1, "proficiency": 3, "other": 0})
        request.expertise = True
        result = resolve_d20(self.state, request, self.actor, total=18)
        self.assertEqual(result.modifier_breakdown["proficiency"], 6)
        request.ability = "dex"  # DM may select an unusual ability for a skill.
        result = resolve_d20(self.state, request, self.actor, total=18)
        self.assertEqual(result.modifier_breakdown["ability"], 3)

    def test_saves_and_missing_ability_scores_do_not_fabricate_rolled_total(self):
        request = D20Request(actor="Lyra", kind="saving_throw", ability="dex", dc=12)
        self.assertEqual(resolve_d20(self.state, request, self.actor, total=12).modifier_breakdown["proficiency"], 3)
        self.actor.ability_scores = None
        self.assertEqual(resolve_d20(self.state, request, self.actor, total=10).modifier_breakdown["ability"], 0)

    def test_advantage_cancellation_and_attack_naturals(self):
        request = D20Request(actor="Lyra", kind="attack_roll", ability="dex", dc=19,
                             advantage=True, disadvantage=True)
        self.assertEqual(mode_for(request), "normal")
        self.assertFalse(resolve_d20(self.state, request, self.actor, total=25, natural=1).success)
        self.assertTrue(resolve_d20(self.state, request, self.actor, total=5, natural=20).success)
        ability = D20Request(actor="Lyra", kind="ability_check", ability="str", dc=10)
        self.assertFalse(resolve_d20(self.state, ability, self.actor, total=5, natural=20).success)

    def test_persist_and_resume_without_duplicate_applications(self):
        request = D20Request(actor="Lyra", kind="ability_check", ability="wis",
                             skill="perception", dc=15, target="sealed_chest")
        result = request_check(self.state, request)
        self.assertEqual(result["status"], "awaiting_player_roll")
        self.assertIsNotNone(PartyState.model_validate_json(self.state.saved[-1]).pending_for(D20Request))
        with self.assertRaisesRegex(ValueError, "pending"):
            request_check(self.state, request)
        with self.assertRaisesRegex(ValueError, "Resolution ID"):
            submit_check(self.state, total=20, resolution_id="wrong")
        result = submit_check(self.state, total=17, resolution_id=request.id)
        self.assertTrue(result["result"]["success"])
        self.assertIsNone(PartyState.model_validate_json(self.state.saved[-1]).pending_for(D20Request))
        with self.assertRaisesRegex(ValueError, "No pending"):
            submit_check(self.state, total=17)

    def test_submit_check_is_available_via_selected_tool(self):
        # Exploration checks get rules tools; inventory-only narration unchanged.
        intent = IntentRouter().route("Lyra checks for traps", type("S", (), {"party": self.state.party, "active_node": type("N", (), {"monsters": []})()})())
        names = {x["function"]["name"] for x in ToolRegistry().select(intent)}
        self.assertIn("request_check", names)
        self.assertIn("submit_resolution", names)
        result = json.loads(ToolRegistry().execute("request_check", {
            "actor": "Lyra", "kind": "ability_check", "ability": "wis", "dc": 12,
            "skill": "perception", "target": "chest"
        }, self.state, intent))
        self.assertEqual(result["status"], "awaiting_player_roll")

    def test_invalid_direct_roll_keeps_pending_and_skips_model(self):
        request_check(self.state, D20Request(actor="Lyra", kind="attack_roll",
                                             ability="dex", dc=14))
        client = Mock()
        result = AgentOrchestrator(self.state, client=client).run_turn(
            [{"role": "user", "content": "check=17 natural=21"}]
        )
        self.assertIn("Invalid reported check", result)
        self.assertIsNotNone(self.state.party.pending_for(D20Request))
        client.chat.completions.create.assert_not_called()

    def test_pure_roll_continuation_returns_to_dm(self):
        request_check(self.state, D20Request(actor="Lyra", kind="ability_check",
                                             ability="wis", skill="perception", dc=15))
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="success: discovery narrated", tool_calls=None))])
        agent = AgentOrchestrator(self.state, client=client, composer=Mock(compose=Mock(return_value="DM context")))
        messages = [{"role": "user", "content": "check=17"}]
        output = agent.run_turn(messages)
        self.assertIn("success", output)
        client.chat.completions.create.assert_called_once()
        self.assertIsNone(self.state.party.pending_for(D20Request))
        self.assertIn("success", messages[-2]["content"])


if __name__ == "__main__":
    unittest.main()
