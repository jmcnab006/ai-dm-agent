"""Predeclared reaction permissions and idempotent turn interruption."""
import json
import unittest
from types import SimpleNamespace
from pydantic import ValidationError
from state_manager import Character, Combatant, CombatState, PartyState, ReactionPolicy
from engines.combat.reactions import (set_reaction_policy, list_reaction_policies,
                                        open_reaction_window, resolve_reaction_window)
from agent.reaction_commands import run_reaction_command
from combat_events import turn_start
from tools import execute_tool


class ReactionPoliciesTests(unittest.TestCase):
    def setUp(self):
        self.eryn = Character(name='Eryn', **{'class': 'Wizard'}, hp=13, max_hp=13, ac=13)
        self.mara = Character(name='Mara', **{'class': 'Fighter'}, hp=24, max_hp=24, ac=16)
        self.wizard = Combatant(name='Eryn', initiative=10, is_player=True, hp=13, max_hp=13, ac=13)
        self.fighter = Combatant(name='Mara', initiative=15, is_player=True, hp=24, max_hp=24, ac=16)
        self.enemy = Combatant(name='Enemy', initiative=18, is_player=False, hp=30, max_hp=30, ac=12)
        self.combat = CombatState(active=True, order=[self.enemy, self.fighter, self.wizard], turn_phase='active_turn')
        self.saved = []
        self.state = SimpleNamespace(party=PartyState(current_node='crypt', characters=[self.eryn, self.mara], combat=self.combat),
                                     save_party=lambda: self.saved.append(self.state.party.model_dump_json()))

    def test_chat_command_persists_and_round_trips_schema(self):
        msg = run_reaction_command(self.state, '/reaction Eryn Counterspell ask spell min=3')
        self.assertIn('configured', msg)
        self.assertIn('Counterspell', run_reaction_command(self.state, '/reactions Eryn'))
        self.assertEqual(self.eryn.reaction_policies[0].minimum_spell_level, 3)
        restored = PartyState.model_validate_json(self.state.party.model_dump_json())
        self.assertEqual(restored.characters[0].reaction_policies[0].trigger, 'spell_declared')
        self.assertEqual(len(self.saved), 1)

    def test_invalid_reaction_and_duplicate_policy_rejected(self):
        with self.assertRaises(ValidationError):
            ReactionPolicy(reaction='Shield', trigger='unknown', mode='ask')
        with self.assertRaises(ValidationError):
            ReactionPolicy(reaction='Shield', trigger='incoming_attack_hit', mode='sometimes')
        pol = ReactionPolicy(reaction='Shield', trigger='incoming_attack_hit', mode='ask')
        with self.assertRaises(ValidationError):
            Character(name='Mara', **{'class': 'Fighter'}, hp=1, max_hp=1, ac=10,
                      reaction_policies=[pol, pol])

    def test_off_manual_used_and_unmatched_do_not_pause(self):
        set_reaction_policy(self.state, character_name='Eryn', reaction='Counterspell', trigger='spell_declared', mode='off')
        self.assertEqual(open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', confirmed=True)['status'], 'no_reaction')
        set_reaction_policy(self.state, character_name='Eryn', reaction='Counterspell', trigger='spell_declared', mode='manual')
        self.assertEqual(open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', confirmed=True)['status'], 'no_reaction')
        set_reaction_policy(self.state, character_name='Eryn', reaction='Counterspell', trigger='spell_declared', mode='ask', minimum_spell_level=3)
        self.assertEqual(open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', spell_level=2, confirmed=True)['status'], 'no_reaction')
        self.wizard.reaction_used = True
        self.assertEqual(open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', spell_level=4, confirmed=True)['status'], 'no_reaction')
        self.assertIsNone(self.combat.pending_reaction)

    def test_missing_confirmation_never_spends_or_prompts(self):
        set_reaction_policy(self.state, character_name='Eryn', reaction='Counterspell', trigger='spell_declared', mode='ask')
        self.assertEqual(open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', confirmed=False)['status'], 'confirmation_required')
        self.assertFalse(self.wizard.reaction_used)
        self.assertIsNone(self.combat.pending_reaction)

    def test_automatic_shield_only_if_prevents_hit_and_expires_at_next_turn(self):
        set_reaction_policy(self.state, character_name='Eryn', reaction='Shield', trigger='incoming_attack_hit', mode='auto', prevent_hit=True)
        first = open_reaction_window(self.state, trigger='incoming_attack_hit', actor='Enemy', target='Eryn', attack_total=15, confirmed=True)
        self.assertEqual(first['status'], 'auto_reaction')
        self.assertEqual(self.wizard.ac, 18)
        self.assertEqual(self.eryn.ac, 13)
        self.assertTrue(self.wizard.reaction_used)
        self.assertEqual(open_reaction_window(self.state, trigger='incoming_attack_hit', actor='Enemy', target='Eryn', attack_total=17, confirmed=True)['status'], 'no_reaction')
        turn_start(self.combat, self.wizard)
        self.assertEqual(self.wizard.ac, 13)
        self.assertFalse(self.wizard.reaction_used)

    def test_automatic_nonshield_downgrades_to_ask(self):
        set_reaction_policy(self.state, character_name='Eryn', reaction='Counterspell', trigger='spell_declared', mode='auto')
        prompt = open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', confirmed=True)
        self.assertEqual(prompt['status'], 'reaction_prompt')
        self.assertFalse(self.wizard.reaction_used)

    def test_reaction_pause_use_finish_and_duplicate_rejected(self):
        set_reaction_policy(self.state, character_name='Eryn', reaction='Counterspell', trigger='spell_declared', mode='ask')
        window = open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', spell_level=3,
                                      confirmed=True, action_context='Enemy casts Fireball')['window']
        self.assertEqual(json.loads(execute_tool('next_turn', {}, self.state))['status'], 'awaiting_reaction')
        blocked = json.loads(execute_tool('combat_event', {'operation': 'action', 'actor': 'Enemy', 'kind': 'action'}, self.state))
        self.assertIn('error', blocked)
        self.assertEqual(resolve_reaction_window(self.state, window_id=window['id'], decision='use',
                    character='Eryn', reaction='Counterspell')['status'], 'awaiting_effect_result')
        self.assertTrue(next(u for u in self.state.party.combat.order if u.name == "Eryn").reaction_used)
        with self.assertRaises(ValueError):
            resolve_reaction_window(self.state, window_id=window['id'], decision='use', character='Eryn', reaction='Counterspell')
        completed = resolve_reaction_window(self.state, window_id=window['id'], decision='finish', effect_outcome='cancel')
        self.assertEqual(completed['status'], 'cancelled')
        self.assertIsNone(self.state.party.combat.pending_reaction)
        with self.assertRaises(ValueError):
            resolve_reaction_window(self.state, window_id=window['id'], decision='pass')
        restored = PartyState.model_validate_json(self.saved[-1]); self.assertIsNone(restored.combat.pending_reaction)

    def test_pass_resumes_without_consuming_reaction(self):
        set_reaction_policy(self.state, character_name='Eryn', reaction='Counterspell', trigger='spell_declared', mode='ask')
        window = open_reaction_window(self.state, trigger='spell_declared', actor='Enemy', confirmed=True)['window']
        result = resolve_reaction_window(self.state, window_id=window['id'], decision='pass')
        self.assertEqual(result['status'], 'resumed')
        self.assertFalse(self.wizard.reaction_used)
        self.assertIsNone(self.combat.pending_reaction)

    def test_removal_via_chat(self):
        run_reaction_command(self.state, '/reaction "Eryn" "Shield" auto hit prevent_hit')
        self.assertEqual(len(list_reaction_policies(self.state, 'Eryn')['policies']), 1)
        run_reaction_command(self.state, '/reaction remove Eryn Shield hit')
        self.assertFalse(list_reaction_policies(self.state, 'Eryn')['policies'])


if __name__ == '__main__':
    unittest.main()
