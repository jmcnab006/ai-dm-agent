"""Synchronous mechanical lifecycle dispatch; existing effect queue owns deferred work."""
from engines.rules.mechanical_context import MechanicalContext


def dispatch(ctx: MechanicalContext):
    """Dispatch lifecycle and declarative roll events through one context."""
    if ctx.event in ROLL_EVENTS:
        from effect_handlers import HANDLERS
        for trigger in ctx.source.get("triggers", []):
            validate_trigger(trigger)
            if trigger["event"] == ctx.event and matches(trigger["conditions"], ctx.values, ctx.source):
                for effect in trigger["effects"]:
                    HANDLERS[effect["op"]](ctx, effect)
        return ctx.events
    if ctx.event in ('turn_started', 'turn_ended'):
        from combat_events import tick_conditions
        from engines.combat.persistent_effects import tick_effects, expire_caster_turn_effects
        phase = 'start' if ctx.event == 'turn_started' else 'end'
        results = tick_conditions(ctx.target, phase)
        if ctx.combat is not None:
            results.extend(tick_effects(ctx.combat, ctx.target, phase))
            results.extend(expire_caster_turn_effects(ctx.combat, ctx.target, phase))
        return results
    if ctx.event in ('short_rest_completed', 'long_rest_completed'):
        results = []
        for feature in [*ctx.target.features, *ctx.target.feats]:
            recharge = feature.get('recharge')
            if recharge not in ('Short Rest', 'Long Rest'):
                continue
            if ctx.event == 'short_rest_completed' and recharge != 'Short Rest':
                continue
            if type(feature.get('max_uses')) is not int or 'uses_remaining' not in feature:
                continue
            before = feature['uses_remaining']
            feature['uses_remaining'] = feature['max_uses']
            results.append({'type': 'resource_restored', 'target': ctx.target.name,
                            'resource': feature.get('name', feature.get('id', 'unnamed')), 'before': before,
                            'after': feature['uses_remaining']})
        return results
    raise ValueError(f'Unsupported mechanical event: {ctx.event}')


ROLL_EVENTS = {"before_roll": {"grant_advantage", "grant_disadvantage"},
               "after_roll": {"roll_modifier"}}
FIELDS = {"kind", "ability", "skill"}


def validate_condition(condition, depth=0):
    if depth > 8 or not isinstance(condition, dict) or not condition:
        raise ValueError("Invalid mechanical condition")
    if set(condition) in ({"all"}, {"any"}):
        children = next(iter(condition.values()))
        if not isinstance(children, list) or not 1 <= len(children) <= 32:
            raise ValueError("Invalid condition group")
        for child in children:
            validate_condition(child, depth + 1)
    elif set(condition) == {"not"}:
        validate_condition(condition["not"], depth + 1)
    elif set(condition) in ({"field", "equals"}, {"field", "in"}):
        if condition["field"] not in FIELDS:
            raise ValueError("Unknown event field")
        values = condition.get("in", [condition.get("equals")])
        if not isinstance(values, list) or not 1 <= len(values) <= 32:
            raise ValueError("Invalid condition values")
        from engines.rules.resolution import SKILLS
        allowed = {"kind": {"attack_roll", "saving_throw", "ability_check"},
                   "ability": {"str", "dex", "con", "int", "wis", "cha", None},
                   "skill": {None, "$effect_choice", *SKILLS}}
        if any(not isinstance(v, (str, type(None))) or v not in allowed[condition["field"]] for v in values):
            raise ValueError("Invalid event field value")
    else:
        raise ValueError("Unsupported condition operator")


def matches(condition, context, source):
    if "all" in condition:
        return all(matches(c, context, source) for c in condition["all"])
    if "any" in condition:
        return any(matches(c, context, source) for c in condition["any"])
    if "not" in condition:
        return not matches(condition["not"], context, source)
    values = condition.get("in", [condition.get("equals")])
    values = [str(source.get("choice") or "").casefold() if v == "$effect_choice" else v for v in values]
    return condition["field"] in context and context[condition["field"]] in values


def validate_trigger(trigger):
    from engines.rules.status_effects import validate_roll_modifier
    if not isinstance(trigger, dict) or set(trigger) != {"event", "activation", "conditions", "effects"}:
        raise ValueError("Invalid mechanical trigger fields")
    if trigger["event"] not in ROLL_EVENTS or trigger["activation"] != "automatic":
        raise ValueError("Unsupported event or activation policy")
    validate_condition(trigger["conditions"])
    effects = trigger["effects"]
    if not isinstance(effects, list) or not 1 <= len(effects) <= 32:
        raise ValueError("Trigger requires effects")
    for effect in effects:
        if not isinstance(effect, dict) or effect.get("op") not in ROLL_EVENTS[trigger["event"]]:
            raise ValueError("Unsupported event operation")
        if effect["op"] == "roll_modifier":
            if set(effect) not in ({"op", "dice"}, {"op", "value"}):
                raise ValueError("Invalid roll modifier fields")
            validate_roll_modifier({"kind": "attack_roll", **{k: v for k, v in effect.items() if k != "op"}})
        elif set(effect) != {"op"}:
            raise ValueError("Unexpected advantage fields")

