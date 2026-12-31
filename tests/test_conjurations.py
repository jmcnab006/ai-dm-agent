"""SRD-backed, DM-run summon and noncreature creation coverage."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from state_manager import Character, Combatant, CombatState, PartyState
from engines.rules.conjurations import execute_conjuration, sync_creatures, enter_combat
from tools import execute_tool


class FakeState:
    def __init__(self, *, active=False):
        caster = Character(name="Eryn", **{"class": "Wizard"}, hp=12, max_hp=12, ac=12)
        self.party = PartyState(current_node="crypt", characters=[caster], combat=CombatState(
            active=active, encounter_node_id="crypt" if active else None,
            order=[Combatant(name="Eryn", initiative=12, is_player=True, hp=12, max_hp=12, ac=12),
                   Combatant(name="Ghoul Enemy", initiative=8, is_player=False, hp=22, max_hp=22, ac=12)] if active else []))
        self.saved = 0

    def save_party(self):
        self.saved += 1


class SummonTests(unittest.TestCase):
    def test_skeleton_snapshot_and_persistence(self):
        st = FakeState()
        result = execute_conjuration(st, {"op": "summon", "spell": "Animate Dead", "actor": "Eryn",
                                         "monster_id": "skeleton", "confirmed": True})
        record = st.party.conjurations[0]
        self.assertEqual(result["status"], "created")
        self.assertEqual(record.snapshot["hp"], 13)
        self.assertEqual(record.hp, 13)
        self.assertEqual(record.ac, 14)
        self.assertEqual(record.snapshot["attacks"][0]["name"], "Shortsword")
        self.assertEqual(record.control, "directed")
        restored = PartyState.model_validate(st.party.model_dump())
        self.assertEqual(restored.conjurations[0].snapshot, record.snapshot)

    def test_undead_ghoul_limit(self):
        st = FakeState()
        out = execute_conjuration(st, {"op": "summon", "spell": "Create Undead", "actor": "Eryn",
                                        "monster_id": "ghoul", "count": 3, "confirmed": True})
        self.assertEqual(len(out["creatures"]), 3)
        self.assertEqual(len({c.id for c in st.party.conjurations}), 3)
        self.assertTrue(all(c.monster_id == "ghoul" for c in st.party.conjurations))

    def test_no_arbitrary_monsters_upcast_or_unconfirmed(self):
        for change in ({"monster_id": "ancient_red_dragon"}, {"slot_level": 4},
                       {"confirmed": False}, {"count": 0}, {"count": 4}):
            with self.subTest(change=change):
                st = FakeState()
                data = {"op": "summon", "spell": "Animate Dead", "actor": "Eryn",
                        "monster_id": "skeleton", "confirmed": True, **change}
                if change == {"slot_level": 4}:
                    self.assertEqual(execute_conjuration(st, data)["status"], "dm_adjudication")
                else:
                    with self.assertRaises(ValueError):
                        execute_conjuration(st, data)
                self.assertFalse(st.party.conjurations)

    def test_world_zones_and_resource_no_fake_monsters(self):
        st = FakeState()
        zone = execute_conjuration(st, {"op": "create", "actor": "Eryn", "spell": "Conjure Animals",
                                       "description": "Spectral wolf pack beside the wall", "confirmed": True})
        res = execute_conjuration(st, {"op": "create", "actor": "Eryn", "spell": "Create Food and Water",
                                      "description": "Supplies placed on dry floor", "confirmed": True})
        self.assertEqual((zone["kind"], res["kind"]), ("zone", "resource"))
        self.assertFalse(any(c.monster_id for c in st.party.conjurations))
        self.assertTrue(st.party.conjurations[0].concentration)

    def test_spell_specific_and_travel_guard(self):
        st = FakeState()
        for name in ("Animate Objects", "Summon Dragon", "Plane Shift", "Teleport"):
            with self.subTest(name=name):
                out = execute_conjuration(st, {"op": "create", "actor": "Eryn", "spell": name,
                                               "confirmed": True, "description": "No invented state"})
                self.assertEqual(out["status"], "dm_adjudication")
        self.assertEqual(st.party.conjurations, [])

    def test_control_and_release(self):
        st = FakeState()
        out = execute_conjuration(st, {"op": "summon", "actor": "Eryn", "spell": "Animate Dead",
                                       "monster_id": "zombie", "confirmed": True})
        ident = out["creatures"][0]["id"]
        with self.assertRaises(ValueError):
            execute_conjuration(st, {"op": "direct", "actor": "Other", "id": ident, "command": "Attack"})
        cmd = execute_conjuration(st, {"op": "direct", "actor": "Eryn", "id": ident,
                                       "command": "Guard the bridge"})
        self.assertEqual(cmd["command"], "Guard the bridge")
        execute_conjuration(st, {"op": "release", "actor": "Eryn", "id": ident})
        self.assertEqual(st.party.conjurations[0].control, "independent")
        with self.assertRaises(ValueError):
            execute_conjuration(st, {"op": "direct", "actor": "Eryn", "id": ident, "command": "Attack"})

    def test_combat_mirror_and_dismiss(self):
        st = FakeState(active=True)
        out = execute_conjuration(st, {"op": "summon", "actor": "Eryn", "spell": "Animate Dead",
                                       "monster_id": "skeleton", "confirmed": True})
        ident = out["creatures"][0]["id"]
        unit = next(u for u in st.party.combat.order if u.conjuration_id == ident)
        self.assertFalse(unit.is_player)
        self.assertEqual(unit.controller, "Eryn")
        unit.hp = 5
        sync_creatures(st)
        self.assertEqual(st.party.conjurations[0].hp, 5)
        st.party.combat = CombatState(active=True, encounter_node_id="crypt", order=[
            Combatant(name="Eryn", initiative=12, is_player=True, hp=12, max_hp=12, ac=12)])
        enter_combat(st)
        self.assertEqual(next(u for u in st.party.combat.order if u.conjuration_id == ident).hp, 5)
        execute_conjuration(st, {"op": "dismiss", "actor": "Eryn", "id": ident})
        self.assertFalse(st.party.conjurations)
        self.assertEqual(len(st.party.combat.order), 1)

    def test_real_catalog_attack_and_dodge(self):
        st = FakeState(active=True)
        out = execute_conjuration(st, {"op": "summon", "actor": "Eryn", "spell": "Animate Dead",
                                       "monster_id": "skeleton", "confirmed": True})
        ident = out["creatures"][0]["id"]
        st.party.combat.turn_index = next(i for i, u in enumerate(st.party.combat.order) if u.conjuration_id == ident)
        self.assertEqual(json.loads(execute_tool("roll_summoned_attack", {"attack_id": "shortsword", "target": "Ghoul Enemy"}, st))["status"], "dodge")
        execute_conjuration(st, {"op": "direct", "actor": "Eryn", "id": ident,
                                "command": "Attack the ghoul"})
        self.assertIn("error", json.loads(execute_tool("roll_summoned_attack", {"attack_id": "fire_breath", "target": "Ghoul Enemy"}, st)))
        with patch("engines.combat.tool_handlers.random.randint", return_value=15), patch(
                "engines.combat.tool_handlers.roll_damage", return_value=6):
            result = json.loads(execute_tool("roll_summoned_attack", {"attack_id": "shortsword", "target": "Ghoul Enemy"}, st))
        self.assertEqual((result["status"], result["total"], result["damage"]), ("rolled", 20, 6))
        self.assertEqual(st.party.combat.order[-1].hp, 22)
        self.assertIn("error", json.loads(execute_tool("roll_summoned_attack", {"attack_id": "shortsword", "target": "Ghoul Enemy"}, st)))

    def test_tool_rejects_invalid_without_persistence(self):
        st = FakeState()
        bad = json.loads(execute_tool("conjuration_action", {"op": "summon", "actor": "Eryn",
                         "spell": "Create Undead", "monster_id": "dragon", "confirmed": True}, st))
        self.assertIn("error", bad)
        self.assertEqual(st.saved, 0)
        self.assertEqual(st.party.conjurations, [])


if __name__ == "__main__":
    unittest.main()
