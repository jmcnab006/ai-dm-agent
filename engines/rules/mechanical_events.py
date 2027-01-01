"""Synchronous mechanical lifecycle dispatch; existing effect queue owns deferred work."""
from dataclasses import dataclass


@dataclass(frozen=True)
class MechanicalEvent:
    type: str
    target: object


def dispatch(event: MechanicalEvent, *, combat=None):
    """Execute lifecycle work in fixed order, without AI-facing event tools."""
    if event.type in ('turn_started', 'turn_ended'):
        from combat_events import tick_conditions
        from engines.combat.persistent_effects import tick_effects, expire_caster_turn_effects
        phase = 'start' if event.type == 'turn_started' else 'end'
        results = tick_conditions(event.target, phase)
        if combat is not None:
            results.extend(tick_effects(combat, event.target, phase))
            results.extend(expire_caster_turn_effects(combat, event.target, phase))
        return results
    if event.type in ('short_rest_completed', 'long_rest_completed'):
        results = []
        for feature in [*event.target.features, *event.target.feats]:
            recharge = feature.get('recharge')
            if recharge not in ('Short Rest', 'Long Rest'):
                continue
            if event.type == 'short_rest_completed' and recharge != 'Short Rest':
                continue
            if type(feature.get('max_uses')) is not int or 'uses_remaining' not in feature:
                continue
            before = feature['uses_remaining']
            feature['uses_remaining'] = feature['max_uses']
            results.append({'type': 'resource_restored', 'target': event.target.name,
                            'resource': feature.get('name', feature.get('id', 'unnamed')), 'before': before,
                            'after': feature['uses_remaining']})
        return results
    raise ValueError(f'Unsupported mechanical event: {event.type}')


def validate_trigger(trigger):
    """Validate the executable subset of the event vocabulary."""
    from engines.rules.status_effects import validate_roll_modifier
    if not isinstance(trigger, dict) or set(trigger) != {"event", "activation", "conditions", "effects"}:
        raise ValueError("Invalid mechanical trigger fields")
    if trigger["event"] != "after_roll" or trigger["activation"] != "automatic":
        raise ValueError("Unsupported event or activation policy")
    conditions = trigger["conditions"]
    if not isinstance(conditions, dict) or set(conditions) - {"kind", "ability", "skill"}:
        raise ValueError("Invalid roll trigger conditions")
    effects = trigger["effects"]
    if not isinstance(effects, list) or not effects:
        raise ValueError("Trigger requires effects")
    for effect in effects:
        if not isinstance(effect, dict) or effect.get("op") != "roll_modifier" or set(effect) - {"op", "dice", "value"}:
            raise ValueError("Unsupported roll trigger operation")
        validate_roll_modifier({**conditions, **{k: v for k, v in effect.items() if k != "op"}})


def matching_roll_effects(source, context):
    """Select declared operations in catalog order; no dice are rolled here."""
    for trigger in source.get("triggers", []):
        validate_trigger(trigger)
        conditions = dict(trigger["conditions"])
        if conditions.get("skill") == "$effect_choice":
            conditions["skill"] = str(source.get("choice") or "").casefold()
        if all(value is None or context.get(key) == value for key, value in conditions.items()):
            yield from trigger["effects"]
