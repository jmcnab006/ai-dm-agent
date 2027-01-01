"""Resumable, bounded DM decisions for narrative and world spells."""
from engines.rules.adjudication import AdjudicationRequest
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from catalog_actions import resolve_catalog_action
from effect_handlers import validate_effects
from engines.rules.adjudication import submit_adjudication
from engines.rules.tool_handlers import execute_tool
from rules_catalog import load_entry, validate_catalog
from state_manager import Character, PartyState
from agent.intent_router import Intent
from agent.tool_registry import ToolRegistry


class DMAdjudicationTests(unittest.TestCase):
    def setUp(self):
        self.party = PartyState(current_node="cabin", characters=[
            Character(name="Lyra", **{"class": "Wizard"}, hp=12, max_hp=12, ac=12)])
        self.writes = []
        self.state = SimpleNamespace(party=self.party,
                                     save_party=lambda: self.writes.append(self.party.model_dump()))

    def cast(self, name, targets=None):
        return resolve_catalog_action(self.state, {"kind": "spell", "id": name,
                                                   "actor": "Lyra", "targets": targets or []})

    def test_four_representative_spells_trigger_in_exploration(self):
        for spell, category in (("detect_magic", "discovery"),
                                ("locate_object", "location"),
                                ("charm_person", "social"),
                                ("minor_illusion", "illusion")):
            with self.subTest(spell=spell):
                self.party.pending = None
                entry = load_entry("spells", spell)
                self.assertEqual(entry["resolution"], "effects")
                self.assertEqual(entry["effects"][0]["op"], "dm_adjudication")
                result = self.cast(spell, ["a sailor"])
                self.assertEqual(result["status"], "pending_dm_adjudication")
                self.assertEqual(result["request"]["category"], category)
                self.assertEqual(self.party.pending_for(AdjudicationRequest).spell_id, spell)
                self.assertEqual(self.party.pending_for(AdjudicationRequest).scene_id, "cabin")
        self.assertEqual(len(self.writes), 4)

    def test_resume_records_decision_but_never_changes_world(self):
        request = self.cast("detect_magic")["request"]
        state_before = self.party.characters[0].model_dump()
        result = submit_adjudication(self.state, request_id=request["id"],
                                    outcome="uncertain", summary="The scene does not specify magical auras.")
        self.assertEqual(result["status"], "adjudicated")
        self.assertFalse(result["state_changes_applied"])
        self.assertIsNone(self.party.pending_for(AdjudicationRequest))
        self.assertEqual(self.party.last_adjudication.spell_id, "detect_magic")
        self.assertEqual(self.party.characters[0].model_dump(), state_before)
        self.assertEqual(len(self.writes), 2)
        # The request and decision survive a JSON serialization boundary.
        reloaded = PartyState.model_validate_json(json.dumps(self.party.model_dump()))
        self.assertEqual(reloaded.last_adjudication.outcome, "uncertain")
        with self.assertRaisesRegex(ValueError, "No pending"):
            submit_adjudication(self.state, request_id=request["id"],
                                outcome="success", summary="Twice")

    def test_wrong_scene_or_id_rejected_without_consuming_request(self):
        req = self.cast("locate_object")["request"]
        with self.assertRaisesRegex(ValueError, "mismatch"):
            submit_adjudication(self.state, request_id="wrong", outcome="success", summary="East")
        self.party.current_node = "shore"
        with self.assertRaisesRegex(ValueError, "Scene changed"):
            submit_adjudication(self.state, request_id=req["id"], outcome="success", summary="East")
        self.assertIsNotNone(self.party.pending_for(AdjudicationRequest))
        self.assertIsNone(self.party.last_adjudication)

    def test_no_duplicate_requests_or_player_roll_conflict(self):
        self.cast("minor_illusion")
        with self.assertRaisesRegex(ValueError, "outstanding"):
            self.cast("detect_magic")
        self.assertEqual(self.party.pending_for(AdjudicationRequest).spell_id, "minor_illusion")

    def test_invalid_effect_specs_fail_closed(self):
        good = {"op": "dm_adjudication", "category": "social",
                "instruction": "Use only established NPC motives."}
        validate_effects([good])
        for bad in [dict(good, category="root"), dict(good, script="print(1)"),
                    dict(good, instruction="brief"), dict(good, state_changes=[{"hp": 0}])]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_effects([bad])

    def test_tool_schema_rejects_arbitrary_state_changes_and_dispatch_rejects_kwargs(self):
        tool = next(x for x in ToolRegistry().definitions
                    if x["function"]["name"] == "submit_resolution")
        self.assertFalse(tool["function"]["parameters"]["additionalProperties"])
        request = self.cast("charm_person")["request"]
        response = json.loads(execute_tool("submit_dm_adjudication", {
            "request_id": request["id"], "outcome": "success", "summary": "A ruling.",
            "state_changes": [{"hp": 0}]}, self.state))
        self.assertIn("error", response)
        self.assertIsNotNone(self.party.pending_for(AdjudicationRequest))
        ok = json.loads(execute_tool("submit_dm_adjudication", {
            "request_id": request["id"], "outcome": "uncertain",
            "summary": "Requires a Wisdom save."}, self.state))
        self.assertEqual(ok["status"], "adjudicated")

    def test_unchanged_combat_effects_still_valid(self):
        self.assertEqual(load_entry("spells", "fire_bolt")["resolution"], "effects")
        self.assertTrue(load_entry("spells", "burning_hands")["effects"])


if __name__ == "__main__":
    unittest.main()
