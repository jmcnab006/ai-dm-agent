from types import SimpleNamespace as _TestNamespace
test_state = _TestNamespace(party=_TestNamespace())
import unittest
from types import SimpleNamespace
from engines.rules.mechanical_events import MechanicalContext, dispatch


class MechanicalEventsTests(unittest.TestCase):
    def test_rest_recharge(self):
        short = dict(name='Short', recharge='Short Rest', max_uses=2, uses_remaining=0)
        long = dict(name='Long', recharge='Long Rest', max_uses=3, uses_remaining=0)
        actor = SimpleNamespace(name='Actor', features=[short], feats=[long])
        result = dispatch(MechanicalContext(test_state, actor, actor, event='short_rest_completed'))
        self.assertEqual(short['uses_remaining'], 2)
        self.assertEqual(long['uses_remaining'], 0)
        self.assertEqual(result[0]['before'], 0)
        dispatch(MechanicalContext(test_state, actor, actor, event='long_rest_completed'))
        self.assertEqual(long['uses_remaining'], 3)

    def test_unknown_event(self):
        with self.assertRaises(ValueError):
            dispatch(MechanicalContext(test_state, None, None, event='unknown'))

    def test_roll_trigger_filters_and_rejects_unsupported_activation(self):
        from engines.rules.mechanical_events import matches, validate_trigger
        trigger = dict(event='after_roll', activation='automatic',
                       conditions={'all': [{'field':'kind','equals':'ability_check'}, {'field':'skill','equals':'$effect_choice'}]},
                       effects=[dict(op='roll_modifier', dice='1d4')])
        source = dict(choice='Perception', triggers=[trigger])
        self.assertTrue(matches(trigger["conditions"], dict(kind="ability_check", skill="perception"), source))
        self.assertFalse(matches(trigger["conditions"], dict(kind="ability_check", skill="arcana"), source))
        with self.assertRaises(ValueError):
            validate_trigger(dict(trigger, activation='player_choice'))

    def test_before_roll_advantage_cancellation(self):
        from engines.rules.status_effects import roll_advantage
        from engines.rules.mechanical_events import validate_trigger
        trigger = dict(event='before_roll', activation='automatic', conditions={'field':'skill','equals':'intimidation'}, effects=[{'op':'grant_advantage'}, {'op':'grant_disadvantage'}])
        validate_trigger(trigger)
        unit = SimpleNamespace(effect_state={'active_effects':[{'triggers':[trigger]}]})
        self.assertEqual(roll_advantage(test_state, unit, 'ability_check', 'cha', 'intimidation'), (True, True))
        self.assertEqual(roll_advantage(test_state, unit, 'ability_check', 'cha', 'persuasion'), (False, False))
        with self.assertRaises(ValueError):
            validate_trigger(dict(trigger, event='after_roll'))

    def test_context_requires_state(self):
        with self.assertRaisesRegex(ValueError, "requires game state"):
            MechanicalContext(None, None, None)
