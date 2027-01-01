import unittest
from types import SimpleNamespace
from engines.rules.mechanical_events import MechanicalEvent, dispatch


class MechanicalEventsTests(unittest.TestCase):
    def test_rest_recharge(self):
        short = dict(name='Short', recharge='Short Rest', max_uses=2, uses_remaining=0)
        long = dict(name='Long', recharge='Long Rest', max_uses=3, uses_remaining=0)
        actor = SimpleNamespace(name='Actor', features=[short], feats=[long])
        result = dispatch(MechanicalEvent('short_rest_completed', actor))
        self.assertEqual(short['uses_remaining'], 2)
        self.assertEqual(long['uses_remaining'], 0)
        self.assertEqual(result[0]['before'], 0)
        dispatch(MechanicalEvent('long_rest_completed', actor))
        self.assertEqual(long['uses_remaining'], 3)

    def test_unknown_event(self):
        with self.assertRaises(ValueError):
            dispatch(MechanicalEvent('unknown', None))

    def test_roll_trigger_filters_and_rejects_unsupported_activation(self):
        from engines.rules.mechanical_events import matching_roll_effects, validate_trigger
        trigger = dict(event='after_roll', activation='automatic',
                       conditions=dict(kind='ability_check', skill='$effect_choice'),
                       effects=[dict(op='roll_modifier', dice='1d4')])
        source = dict(choice='Perception', triggers=[trigger])
        self.assertEqual(list(matching_roll_effects(source, dict(kind='ability_check', skill='perception'))), trigger['effects'])
        self.assertEqual(list(matching_roll_effects(source, dict(kind='ability_check', skill='arcana'))), [])
        with self.assertRaises(ValueError):
            validate_trigger(dict(trigger, activation='player_choice'))
