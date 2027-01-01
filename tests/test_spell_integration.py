"""Regression coverage for canonical spell preflight and cross-scene effects."""
import json
import unittest
from types import SimpleNamespace

from catalog_actions import resolve_catalog_action
from engines.combat.persistent_effects import tick_effects, expire_caster_effects
from engines.combat.reactions import resolve_reaction_window
from state_manager import Character, CombatState, Combatant, PartyState, ReactionPolicy
from tools import execute_tool
from rules_catalog import load_entry


class SpellIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.mage = Character(name="Eryn", **{"class": "Cleric"}, hp=8, max_hp=28, ac=12,
                              ability_scores=[10, 10, 12, 12, 18, 10])
        self.mara = Character(name="Mara", **{"class": "Fighter"}, hp=4, max_hp=30, ac=16)
        self.party = PartyState(current_node="hall", characters=[self.mage, self.mara])
        self.saves = 0
        self.state = SimpleNamespace(party=self.party, save_party=self._save)

    def _save(self):
        self.saves += 1

    def cast(self, id, *, actor="Eryn", targets=None, **kwargs):
        return resolve_catalog_action(self.state, {"kind": "spell", "id": id,
            "actor": actor, "targets": targets or ["Mara"], **kwargs})

    def enter_combat(self, include_enemy=False):
        order = []
        if include_enemy:
            order.append(Combatant(name="Enemy", initiative=20, is_player=False,
                                   hp=100, max_hp=100, ac=12))
        for c in [self.mage, self.mara]:
            order.append(Combatant(name=c.name, is_player=True, initiative=10, hp=c.hp,
                max_hp=c.max_hp, ac=c.ac, speed=c.speed, effect_state=c.effect_state.copy(),
                concentration=c.concentration.copy() if c.concentration else None))
        self.party.combat = CombatState(active=True, order=order, turn_phase="active_turn")
        return order

    def test_exploration_cure_wounds_and_heal_persist(self):
        outcome = self.cast("cure_wounds", healing=14)
        self.assertEqual(outcome["status"], "resolved")
        self.assertEqual(self.mara.hp, 18)
        self.mara.conditions = ["poisoned", "deafened"]
        outcome = self.cast("heal")
        self.assertEqual(self.mara.hp, 30)
        self.assertEqual(self.mara.conditions, [])
        self.assertEqual(outcome["status"], "resolved")
        restored = PartyState.model_validate_json(self.party.model_dump_json())
        self.assertEqual(restored.characters[1].hp, 30)

    def test_exploration_temp_hp_and_self_only(self):
        self.cast("false_life", targets=["Eryn"])
        temp = self.mage.effect_state["temporary_hp"]
        self.assertGreaterEqual(temp, 6)
        self.assertLessEqual(temp, 12)
        with self.assertRaisesRegex(ValueError, "Self-only"):
            self.cast("false_life", targets=["Mara"])
        self.assertEqual(self.mage.effect_state["temporary_hp"], temp)

    def test_exploration_speed_and_ac_persist_into_new_encounter(self):
        self.cast("longstrider")
        self.cast("shield_of_faith")
        self.assertEqual(self.mara.speed, 40)
        self.assertEqual(self.mara.ac, 18)
        order = self.enter_combat()
        self.assertEqual(order[1].speed, 40)
        self.assertEqual(order[1].ac, 18)
        self.assertEqual(len(order[1].effect_state["active_effects"]), 2)

    def test_multi_target_concentration_group_and_replacement(self):
        self.enter_combat()
        self.cast("bless", targets=["Mara", "Eryn"])
        group = self.party.combat.order[0].concentration["instance_id"]
        self.assertTrue(all(u.effect_state["active_effects"][0]["group_id"] == group
                            for u in self.party.combat.order))
        self.assertEqual(self.party.combat.order[0].concentration["effect"], "Bless")
        self.cast("shield_of_faith", targets=["Mara"])
        self.assertEqual(self.party.combat.order[1].ac, 18)
        self.assertEqual([e["name"] for e in self.party.combat.order[1].effect_state["active_effects"]],
                         ["Shield of Faith"])
        self.assertFalse(self.party.combat.order[0].effect_state.get("active_effects"))

    def test_expiration_undoes_modifiers(self):
        self.enter_combat()
        self.cast("shield_of_faith")
        caster, target = self.party.combat.order
        self.assertEqual(target.ac, 18)
        caster.concentration = None
        tick_effects(self.party.combat, target, "start")
        self.assertEqual(target.ac, 16)
        tick_effects(self.party.combat, target, "start")
        self.assertEqual(target.ac, 16)
        self.cast("longstrider")
        self.assertEqual(target.speed, 40)
        eff = target.effect_state["active_effects"][0]
        eff["rounds"] = 1
        eff["expires_at"] = "end"
        tick_effects(self.party.combat, target, "end")
        self.assertEqual(target.speed, 30)

    def test_bless_target_limit_upcast_and_same_cast_id(self):
        self.enter_combat(include_enemy=True)
        self.party.combat.order.append(Combatant(name="Four", initiative=0, is_player=False,
            hp=10, max_hp=10, ac=10))
        with self.assertRaisesRegex(ValueError, "Too many"):
            self.cast("bless", targets=["Eryn", "Mara", "Enemy", "Four"])
        with self.assertRaisesRegex(ValueError, "Too many"):
            self.cast("shield_of_faith", targets=["Eryn", "Mara"])

    def test_enemy_spell_preflight_pause_pass_and_resume(self):
        self.mage.reaction_policies = [ReactionPolicy(reaction="Counterspell", trigger="spell_declared", mode="ask")]
        self.enter_combat(include_enemy=True)
        args = {"actor":"Enemy", "targets":["Mara"], "save_dc":12, "player_saves":{"Mara":15},
                "reactions_confirmed":True}
        before = self.party.combat.order[2].hp
        pending = self.cast("fireball", **args)
        self.assertEqual(pending["status"], "reaction_prompt")
        self.assertEqual(self.party.combat.order[2].hp, before)
        self.assertEqual(self.cast("fireball", **args)["status"], "awaiting_reaction")
        resolve_reaction_window(self.state, window_id=pending["window"]["id"], decision="pass")
        finished = self.cast("fireball", **args)
        self.assertEqual(finished["id"], "fireball")
        self.assertLess(self.party.combat.order[2].hp, before)
        self.assertFalse(self.party.combat.reaction_clearances)

    def test_reaction_cancel_prevents_action(self):
        self.mage.reaction_policies = [ReactionPolicy(reaction="Counterspell", trigger="spell_declared", mode="ask")]
        self.enter_combat(include_enemy=True)
        args = {"actor":"Enemy", "targets":["Mara"], "save_dc":12,
                "player_saves":{"Mara":11}, "reactions_confirmed":True}
        pending = self.cast("fireball", **args)
        wid = pending["window"]["id"]
        resolve_reaction_window(self.state, window_id=wid, decision="use", character="Eryn", reaction="Counterspell")
        resolve_reaction_window(self.state, window_id=wid, decision="finish", effect_outcome="cancel")
        self.assertEqual(self.cast("fireball", **args)["status"], "countered")
        self.assertEqual(self.party.combat.order[2].hp, 4)

    def test_automatic_shield_preflights_spell_hit(self):
        self.mara.reaction_policies = [ReactionPolicy(reaction="Shield", trigger="incoming_attack_hit", mode="auto", prevent_hit=True)]
        self.enter_combat(include_enemy=True)
        # Mara's AC 16; attack 18 is stopped by Shield's +5.
        outcome = self.cast("fire_bolt", actor="Enemy", targets=["Mara"], hit_total=18,
                            reactions_confirmed=True)
        self.assertFalse(outcome["targets"][0]["hit"])
        self.assertEqual(self.party.combat.order[2].ac, 21)
        self.assertTrue(self.party.combat.order[2].reaction_used)
        self.assertEqual(self.party.combat.order[2].hp, 4)

    def test_out_of_combat_concentration_save_and_cleanup(self):
        self.cast("shield_of_faith")
        self.assertEqual(self.mara.ac, 18)
        outcome = json.loads(execute_tool("update_hp", {"character_name":"Eryn", "delta":-5}, self.state))
        self.assertEqual(outcome["concentration"]["status"], "pending_player_save")
        self.assertEqual(self.mage.pending_concentration_dc, 10)
        pending = json.loads(execute_tool("combat_event", {"operation":"concentration_save",
                "actor":"Eryn", "player_total":9}, self.state))
        self.assertEqual(pending["status"], "broken")
        self.assertIsNone(self.mage.concentration)
        self.assertIsNone(self.mage.pending_concentration_dc)
        self.assertEqual(self.mara.ac, 16)
        self.assertFalse(self.mara.effect_state.get("active_effects"))

    def test_out_of_combat_concentration_maintained_and_zero_hp(self):
        self.cast("shield_of_faith")
        json.loads(execute_tool("update_hp", {"character_name":"Eryn", "delta":-2}, self.state))
        response = json.loads(execute_tool("combat_event", {"operation":"concentration_save",
                            "actor":"Eryn", "player_total":15}, self.state))
        self.assertEqual(response["status"], "maintained")
        self.assertEqual(self.mara.ac, 18)
        json.loads(execute_tool("update_hp", {"character_name":"Eryn", "delta":-30}, self.state))
        self.assertIsNone(self.mage.concentration)
        self.assertEqual(self.mara.ac, 16)

    def test_shield_does_not_waste_reaction_on_natural_20(self):
        self.mara.reaction_policies = [ReactionPolicy(reaction="Shield", trigger="incoming_attack_hit", mode="auto", prevent_hit=True)]
        self.enter_combat(include_enemy=True)
        outcome = self.cast("fire_bolt", actor="Enemy", targets=["Mara"], hit_total=18,
                            natural=20, damage=6, reactions_confirmed=True)
        self.assertTrue(outcome["targets"][0]["hit"])
        self.assertEqual(self.party.combat.order[2].ac, 16)
        self.assertFalse(self.party.combat.order[2].reaction_used)
        self.assertEqual(self.party.combat.order[2].hp, 0)

    def test_unconfirmed_reaction_blocks_only_when_matching(self):
        self.mage.reaction_policies = [ReactionPolicy(reaction="Counterspell", trigger="spell_declared", mode="ask")]
        self.enter_combat(include_enemy=True)
        pending = self.cast("fireball", actor="Enemy", targets=["Mara"],
                            player_saves={"Mara":16}, save_dc=12)
        self.assertEqual(pending["status"], "confirmation_required")
        self.assertIsNone(self.party.combat.pending_reaction)
        # Allied spells do not interrupt themselves or allies.
        result = self.cast("shield_of_faith")
        self.assertIn("targets", result)


    def test_shared_action_reaction_resume_after_reload_and_retry(self):
        from engines.rules.action_engine import resolve_action, submit_resolution
        self.mage.reaction_policies = [ReactionPolicy(reaction='Counterspell', trigger='spell_declared', mode='ask')]
        self.enter_combat(include_enemy=True)
        args = dict(kind='spell', id='fireball', actor='Enemy', targets=['Mara'],
                    save_dc=12, player_saves={'Mara':15}, reactions_confirmed=True)
        pending = resolve_action(self.state, 'catalog_action', args)
        self.assertEqual(pending['status'], 'reaction_prompt')
        self.state.party = PartyState.model_validate_json(self.state.party.model_dump_json())
        inputs = dict(window_id=pending['window']['id'], decision='pass')
        result = submit_resolution(self.state, inputs, operation='resolve_reaction_window')
        self.assertEqual(result['continuation']['id'], 'fireball')
        self.assertFalse(self.state.party.execution_stack)
        snapshot = self.state.party.model_dump()
        self.assertEqual(submit_resolution(self.state, inputs, operation='resolve_reaction_window'), result)
        self.assertEqual(self.state.party.model_dump(), snapshot)


if __name__ == '__main__':
    unittest.main()
