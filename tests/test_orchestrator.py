"""Contract tests for orchestration, prompt context and engine dispatch."""
from engines.rules.pending import PendingAction
from engines.rules.adjudication import AdjudicationRequest
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from state_manager import AdventureModule, PartyState, Character, Combatant, CombatState
from agent.intent_router import IntentRouter
from agent.prompt_composer import PromptComposer
from agent.tool_registry import ToolRegistry
from agent.orchestrator import AgentOrchestrator
from tools import TOOL_DEFINITIONS, NARRATIVE_TOOLS, RULES_TOOLS, COMBAT_TOOLS


class StubState:
    def __init__(self, monsters=None):
        self.module = AdventureModule(nodes={
            'beach': dict(name='Beach', read_aloud='The beach', dm_secrets='A buried key',
                          checks=[], monsters=monsters or [], items=[], exits={'up': 'rest'}),
            'rest': dict(name='Rest', read_aloud='Welcome', dm_secrets='',
                         checks=[], monsters=[], items=[], exits={'down': 'beach'}),
        })
        self.party = PartyState(current_node='beach', characters=[
            Character(name='Lyra', class_name='Fighter', hp=12, max_hp=12, ac=16)
        ])
        self.history = []
        self.saves = []

    @property
    def active_node(self):
        return self.module.nodes[self.party.current_node]

    def environment_for_node(self):
        return self.module.overview.default_environment.model_copy(deep=True)

    def save_party(self):
        pass

    def save_history(self, messages):
        self.history = list(messages)
        self.saves.append(len(messages))


class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.state = StubState()
        self.router = IntentRouter()

    def test_exploration_does_not_attach_combat_prompt(self):
        intent = self.router.route('I look at the cliff', self.state)
        prompt = PromptComposer().compose(self.state, intent)
        self.assertIn('NARRATIVE ENGINE', prompt)
        self.assertNotIn('COMBAT ENGINE', prompt)
        self.assertNotIn('RULES ENGINE', prompt)
        self.assertIn('A buried key', prompt)
        names = {t['function']['name'] for t in ToolRegistry().select(intent)}
        # Narrative can award or transfer items even without an inventory
        # keyword in the player's prompt; only the two shared item tools are
        # exposed, not the entire rules/combat catalog.
        self.assertEqual(names, NARRATIVE_TOOLS | {"resolve_action", "modify_inventory", "submit_resolution", "conjuration_action", "reaction_policy"})

    def test_unopened_container_contents_are_dm_only(self):
        from state_manager import AdventureItemPlacement
        self.state.module.nodes['beach'].items = [
            AdventureItemPlacement(name='Potion of Healing',
                                   location='Inside waterproof chest',
                                   container='Waterproof chest'),
            AdventureItemPlacement(name='Broken Rope', location='Floor'),
        ]
        prompt = PromptComposer().compose(self.state, self.router.route('Lyra checks the chest for traps', self.state))
        self.assertIn('"name": "Broken Rope"', prompt)
        self.assertIn('UNREVEALED SCENE ITEMS (DM-ONLY', prompt)
        self.assertIn('"container": "Waterproof chest"', prompt)
        self.assertIn('checking it for traps', prompt)

    def test_item_acquisition_phrases_route_to_rules(self):
        for action in (
            "Lyra picks up the rusty dagger",
            "I take the bottle",
            "Lyra receives a ring",
            "We loot the chest",
            "Lyra drops a torch",
            "Lyra gives Valen a potion",
        ):
            with self.subTest(action=action):
                intent = self.router.route(action, self.state)
                self.assertIn("rules", intent.engines)
                names = {t["function"]["name"] for t in ToolRegistry().select(intent)}
                self.assertIn("modify_inventory", names)
                self.assertIn("resolve_action", names)

    def test_inventory_tool_available_for_non_inventory_exploration(self):
        # Discovery can generate item rewards, so the model must be capable
        # of persisting them in the same turn instead of only describing loot.
        intent = self.router.route("Lyra opens the old chest", self.state)
        names = {t["function"]["name"] for t in ToolRegistry().select(intent)}
        self.assertIn("modify_inventory", names)
        self.assertNotIn("start_combat", names)
        self.assertNotIn("update_hp", names)

    def test_inventory_tool_updates_party_and_next_prompt(self):
        tool = SimpleNamespace(id="inventory1", function=SimpleNamespace(
            name="modify_inventory", arguments=json.dumps({
                "character_name": "Lyra", "item": "Dagger", "action": "add", "quantity": 2,
            })))
        response1 = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            role="assistant", content=None, tool_calls=[tool]))])
        response2 = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            role="assistant", content="Lyra puts two daggers into her pack.", tool_calls=None))])
        client = Mock()
        client.chat.completions.create.side_effect = [response1, response2]
        recorded = []
        agent = AgentOrchestrator(self.state, client=client)
        reply = agent.run_turn([{"role": "user", "content": "Lyra picks up two daggers"}],
                               on_tool=lambda *args: recorded.append(args))
        self.assertIn("two daggers", reply)
        self.assertEqual(self.state.party.characters[0].inventory[0].quantity, 2)
        self.assertEqual(len(recorded), 1)
        self.assertEqual(json.loads(recorded[0][2])["status"], "ok")
        second_prompt = client.chat.completions.create.call_args_list[1].kwargs["messages"][0]["content"]
        self.assertIn('"quantity": 2', second_prompt)
        self.assertIn('"name": "Dagger"', second_prompt)

    def test_spell_input_loads_rule_and_combat_instruction(self):
        intent = self.router.route('Lyra casts Magic Missile damage=9', self.state)
        prompt = PromptComposer().compose(self.state, intent)
        self.assertIn('RULES ENGINE', prompt)
        self.assertIn('COMBAT ENGINE', prompt)
        names = {t['function']['name'] for t in ToolRegistry().select(intent)}
        self.assertTrue(COMBAT_TOOLS <= names)
        self.assertTrue((RULES_TOOLS & {e["function"]["name"] for e in TOOL_DEFINITIONS}) <= names)

    def test_active_combat_uses_active_combatant_to_select_phase(self):
        self.state.party.combat = CombatState(active=True, order=[
            Combatant(name='Zombie', initiative=11, is_player=False, hp=10, max_hp=10, ac=8)
        ])
        intent = self.router.route('I look around', self.state)
        self.assertEqual(intent.phase, 'monster_turn')
        self.assertIn('MONSTER TURN', PromptComposer().compose(self.state, intent))
        self.assertIn('combat_event', {t['function']['name'] for t in ToolRegistry().select(intent)})

    def test_tool_registry_exposes_every_original_tool_exactly_once(self):
        expected = {entry['function']['name'] for entry in TOOL_DEFINITIONS}
        from tools import REACTION_TOOLS
        configured = set().union(NARRATIVE_TOOLS, RULES_TOOLS, COMBAT_TOOLS, REACTION_TOOLS)
        self.assertEqual(configured - {"catalog_action", "modify_character", "take_rest", "item_action", "submit_check", "submit_dm_adjudication", "resolve_pending_damage", "resolve_reaction_window", "resolve_effect_event"} | {"submit_resolution"}, expected)
        self.assertFalse(NARRATIVE_TOOLS & RULES_TOOLS)
        self.assertFalse(NARRATIVE_TOOLS & COMBAT_TOOLS)
        self.assertFalse(RULES_TOOLS & COMBAT_TOOLS)

    def test_malformed_tool_arguments_do_not_crash_worker(self):
        tool = SimpleNamespace(id='call1', function=SimpleNamespace(name='move_to_node', arguments='{'))
        result1 = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            role='assistant', content=None, tool_calls=[tool]))])
        result2 = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            role='assistant', content='You remain on the beach.', tool_calls=None))])
        client = Mock()
        client.chat.completions.create.side_effect = [result1, result2]
        recorded = []
        agent = AgentOrchestrator(self.state, client=client)
        messages = [{'role':'user','content':'I walk to the rest'}]
        reply = agent.run_turn(messages, on_tool=lambda *args: recorded.append(args))
        self.assertEqual(reply, 'You remain on the beach.')
        self.assertIn('error', json.loads(messages[2]['content']))
        self.assertEqual(messages[2]['tool_call_id'], 'call1')
        self.assertEqual(self.state.party.current_node, 'beach')
        self.assertEqual(len(recorded), 1)

    def test_player_choice_stops_tool_batch_and_preserves_history(self):
        args = {'kind': 'spell', 'id': 'guidance', 'actor': 'Lyra', 'targets': ['Lyra']}
        calls = [SimpleNamespace(id='choice', function=SimpleNamespace(
            name='resolve_action', arguments=json.dumps({'action': 'catalog_action', 'inputs': args}))),
            SimpleNamespace(id='move', function=SimpleNamespace(
                name='move_to_node', arguments='{"next_node_id":"rest"}'))]
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(role='assistant', content=None, tool_calls=calls))])
        agent = AgentOrchestrator(self.state, client=client)
        messages = [{'role': 'user', 'content': 'Lyra casts Guidance on herself'}]
        reply = agent.run_turn(messages)
        self.assertIn('Which skill', reply)
        self.assertEqual(self.state.party.current_node, 'beach')
        self.assertEqual(json.loads(messages[2]['content'])['status'], 'requires_input')
        self.assertEqual(messages[3]['tool_call_id'], 'move')
        client.chat.completions.create.assert_called_once()
        # The next turn retains the spell context even for a one-word answer.
        messages.append({'role': 'user', 'content': 'Arcana'})
        client.chat.completions.create.side_effect = [
            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                role='assistant', content='Guidance is active.', tool_calls=None))])]
        self.assertEqual(agent.run_turn(messages), 'Guidance is active.')
        self.assertIsNone(self.state.party.pending_for(PendingAction))
        self.assertEqual(json.loads(messages[-2]['content'])['status'], 'resolved')

    def test_room_transition_refreshes_the_next_prompt(self):
        first = SimpleNamespace(id='call1', function=SimpleNamespace(
            name='move_to_node', arguments='{"next_node_id":"rest"}'))
        result1 = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            role='assistant', content=None, tool_calls=[first]))])
        result2 = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            role='assistant', content='You arrive.', tool_calls=None))])
        client = Mock()
        client.chat.completions.create.side_effect = [result1, result2]
        agent = AgentOrchestrator(self.state, client=client)
        agent.run_turn([{'role':'user','content':'I travel to the rest'}])
        self.assertEqual(self.state.party.current_node, 'rest')
        first_prompt = client.chat.completions.create.call_args_list[0].kwargs['messages'][0]['content']
        second_prompt = client.chat.completions.create.call_args_list[1].kwargs['messages'][0]['content']
        self.assertIn('"name": "Beach"', first_prompt)
        self.assertIn('"name": "Rest"', second_prompt)
        self.assertNotIn('"node_id": "beach"', second_prompt)

    def test_disallowed_tool_cannot_mutate_state(self):
        intent = self.router.route('Look at sky', self.state)
        out = json.loads(ToolRegistry().execute('start_combat', {'player_initiatives':{}}, self.state, intent))
        self.assertIn('error', out)
        self.assertEqual(self.state.party.current_node, 'beach')

    def test_pending_adjudication_precedes_rest(self):
        from engines.rules.adjudication import queue_adjudication
        from unittest.mock import patch
        request = queue_adjudication(self.state, {"id": "test", "name": "Test"},
                                     "Lyra", "chest", {"op": "dm_adjudication",
                                     "category": "discovery", "instruction": "Inspect the chest contents."})["request"]
        call = SimpleNamespace(id="ruling", function=SimpleNamespace(
            name="submit_resolution", arguments=json.dumps({"operation": "submit_dm_adjudication", "inputs": {
                "request_id": request["id"], "outcome": "success", "summary": "A key is visible."}})))
        client = Mock()
        client.chat.completions.create.side_effect = [
            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))]),
            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=None, content="A key is visible."))])]
        with patch("agent.rest_commands.run_rest_command") as rest:
            reply = AgentOrchestrator(self.state, client=client).run_turn(
                [{"role": "user", "content": "The party takes a long rest"}])
            rest.assert_not_called()
        self.assertIsNone(self.state.party.pending_for(AdjudicationRequest))
        self.assertEqual(reply, "A key is visible.")
        self.assertEqual(client.chat.completions.create.call_args_list[0].kwargs["tool_choice"]["function"]["name"], "submit_resolution")

    def test_tool_budget_terminates_and_pairs_calls(self):
        tool = SimpleNamespace(id='call1', function=SimpleNamespace(name='move_to_node', arguments='{}'))
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(role='assistant',content=None,tool_calls=[tool]))])
        messages = [{'role':'user','content':'I stay'}]
        agent = AgentOrchestrator(self.state, client=client, max_tool_rounds=0)
        with self.assertRaisesRegex(RuntimeError, 'budget'):
            agent.run_turn(messages)
        self.assertEqual(messages[-1]['role'], 'tool')
        self.assertEqual(messages[-1]['tool_call_id'], 'call1')


if __name__ == '__main__':
    unittest.main()
