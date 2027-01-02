"""Synchronous mechanical lifecycle dispatch; execution frames own deferred work."""
from engines.rules.mechanical_context import MechanicalContext


def dispatch(ctx: MechanicalContext):
    """Dispatch lifecycle and declarative roll events through one context."""
    if ctx.event in ROLL_EVENTS:
        execute_triggers(ctx)
        return ctx.events
    if ctx.event in ('turn_started', 'turn_ended'):
        if ctx.state is None or ctx.combat is not ctx.state.party.combat:
            raise ValueError('Turn dispatch requires authoritative game state')
        from combat_events import tick_conditions
        from engines.combat.persistent_effects import tick_effects, expire_caster_turn_effects
        phase = 'start' if ctx.event == 'turn_started' else 'end'
        results = tick_conditions(ctx.target, phase)
        if ctx.combat is not None:
            results.extend(tick_effects(ctx.state, ctx.target, phase))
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
            if type(feature.get('max_uses')) is not int or type(feature.get('uses_remaining')) is not int or not 0 <= feature['uses_remaining'] <= feature['max_uses']:
                continue
            before = feature['uses_remaining']
            feature['uses_remaining'] = min(feature['max_uses'], before + 1) if (
                ctx.event == 'short_rest_completed' and feature.get('short_rest_recovery') == 'one'
            ) else feature['max_uses']
            results.append({'type': 'resource_restored', 'target': ctx.target.name,
                            'resource': feature.get('name', feature.get('id', 'unnamed')), 'before': before,
                            'after': feature['uses_remaining']})
        return results
    raise ValueError(f'Unsupported mechanical event: {ctx.event}')


def execute_triggers(ctx: MechanicalContext, *, token: str | None = None):
    """Evaluate one active source for either a roll or a lifecycle event."""
    from effect_handlers import execute_effects
    results = []
    for index, trigger in enumerate(ctx.source.get("triggers", [])):
        if trigger["event"] != ctx.event:
            continue
        validate_trigger(trigger)
        if not matches(trigger["conditions"], ctx.values, ctx.source):
            continue
        key = str(index)
        if token is not None:
            counts = ctx.source.setdefault("trigger_counts", {})
            count = counts.get(key, 0)
            limit = trigger.get("usage", {}).get("limit")
            if limit is not None and count >= limit:
                continue
            tokens = ctx.source.setdefault("trigger_tokens", {})
            if tokens.get(key) == token:
                continue
        start = len(ctx.events)
        if token is not None:
            from engines.rules.action_engine import start_trigger_operations
            start_trigger_operations(ctx, trigger["effects"], f'{ctx.source["id"]}:{index}:{token}')
        else:
            execute_effects(ctx, trigger["effects"])
        if token is not None:
            counts[key] = count + 1
            tokens[key] = token
            results.append({"type": "effect_triggered", "id": f'{ctx.source["id"]}:{index}:{token}',
                            "effect": ctx.source["name"], "target": ctx.target.name,
                            "events": ctx.events[start:]})
    return results


ROLL_EVENTS = {"before_roll": {"grant_advantage", "grant_disadvantage"},
               "after_roll": {"roll_modifier"}}
TURN_EVENTS = {"turn_started", "turn_ended", "movement_completed"}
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
    if condition == {"always": True}:
        return True
    if "all" in condition:
        return all(matches(c, context, source) for c in condition["all"])
    if "any" in condition:
        return any(matches(c, context, source) for c in condition["any"])
    if "not" in condition:
        return not matches(condition["not"], context, source)
    values = condition.get("in", [condition.get("equals")])
    values = [str(source.get("choice") or "").casefold() if v == "$effect_choice" else v for v in values]
    return condition["field"] in context and context[condition["field"]] in values


def validate_result_condition(condition, depth=0):
    if depth > 8 or not isinstance(condition, dict):
        raise ValueError("Invalid result condition")
    if set(condition) in ({"all"}, {"any"}):
        children = next(iter(condition.values()))
        if not isinstance(children, list) or not 1 <= len(children) <= 32:
            raise ValueError("Invalid result condition group")
        for child in children:
            validate_result_condition(child, depth + 1)
    elif set(condition) == {"not"}:
        validate_result_condition(condition["not"], depth + 1)
    elif set(condition) in ({"field", "equals"}, {"field", "in"}):
        import re
        if not isinstance(condition["field"], str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", condition["field"]):
            raise ValueError("Invalid mechanical result name")
        values = condition.get("in", [condition.get("equals")])
        if not isinstance(values, list) or not 1 <= len(values) <= 32 or any(type(v) not in (bool, int, str) for v in values):
            raise ValueError("Invalid mechanical result values")
    else:
        raise ValueError("Invalid result condition operator")


def result_matches(condition, values):
    validate_result_condition(condition)
    def fields(c):
        if "field" in c:
            return {c["field"]}
        if "not" in c:
            return fields(c["not"])
        return set().union(*(fields(child) for child in next(iter(c.values()))))
    if not fields(condition) <= values.keys():
        return False
    if "all" in condition:
        return all(result_matches(c, values) for c in condition["all"])
    if "any" in condition:
        return any(result_matches(c, values) for c in condition["any"])
    if "not" in condition:
        return not result_matches(condition["not"], values)
    return any(type(values[condition["field"]]) is type(v) and values[condition["field"]] == v for v in condition.get("in", [condition.get("equals")]))


def validate_trigger(trigger):
    from engines.rules.status_effects import validate_roll_modifier
    if not isinstance(trigger, dict) or set(trigger) - {"event", "activation", "conditions", "effects", "usage"} or not {"event", "activation", "conditions", "effects"} <= set(trigger):
        raise ValueError("Invalid mechanical trigger fields")
    if trigger["event"] in TURN_EVENTS:
        from effect_handlers import validate_effects
        from combat_engine import DAMAGE_TYPES
        if trigger["activation"] != "automatic" or trigger["conditions"] != {"always": True}:
            raise ValueError("Turn triggers require automatic activation and owner timing")
        usage = trigger.get("usage")
        if usage is not None and (not isinstance(usage, dict) or set(usage) != {"limit"} or type(usage["limit"]) is not int or usage["limit"] < 1):
            raise ValueError("Invalid trigger usage")
        effects = trigger["effects"]
        validate_effects(effects)
        if not 1 <= len(effects) <= 32:
            raise ValueError("Turn trigger requires operations")
        def leaves(operations):
            for op in operations:
                if op["op"] == "branch":
                    yield from leaves(op["effects"])
                else:
                    yield op
        for op in leaves(effects):
            if op["op"] in {"roll_dice", "turn_behavior"}:
                if op["op"] == "turn_behavior" and trigger["event"] != "turn_started":
                    raise ValueError("Invalid turn behavior operation")
                continue
            if op["op"] == "dm_adjudication":
                continue
            if "when" in op:
                validate_result_condition(op["when"])
            if op["op"] == "saving_throw":
                if set(op) - {"when", "result"} != {"op", "ability", "dc"} or op["ability"] not in {"str", "dex", "con", "int", "wis", "cha"} or not (op["dc"] == "save_dc" or type(op["dc"]) is int and 1 <= op["dc"] <= 100):
                    raise ValueError("Invalid trigger saving throw")
                continue
            if op["op"] == "expire_effect":
                if set(op) - {"when"} != {"op"}:
                    raise ValueError("Effect expiration requires a preceding save")
                continue
            if op.get("op") != "apply_damage" or op.get("damage_type") not in DAMAGE_TYPES or set(op) - {"op", "damage_type", "amount", "dice", "when", "scale"} or ("amount" in op) == ("dice" in op):
                raise ValueError("Invalid turn damage operation")
            if "amount" in op and (type(op["amount"]) is not int or op["amount"] < 0):
                raise ValueError("Invalid turn damage amount")
            if "scale" in op and op["scale"] != "half":
                raise ValueError("Conditional damage requires a preceding save")
        return
    if "usage" in trigger or trigger["event"] not in ROLL_EVENTS or trigger["activation"] != "automatic":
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

