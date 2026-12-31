"""Persistent effect lifecycle and an acknowledged, encounter-wide due-event queue.

Queue entries contain only mechanics established by the rules/DM. Turn progression
never invents player rolls or applies pending damage. Acknowledgement and damage
resolution are separate from creation; events survive save/load until resolved.
"""
from __future__ import annotations

from uuid import uuid4

from state_manager import CombatState, Combatant

PHASES = frozenset({"start", "end"})


def _queue(combat: CombatState) -> list[dict]:
    return combat.effect_events


def pending_effect_events(combat: CombatState) -> list[dict]:
    """Expose pending events for DM review, ordered by creation."""
    return [dict(e) for e in _queue(combat) if e["status"] == "pending"]


def add_effect(combat: CombatState, target: Combatant, *, name: str, source: str,
               caster: Combatant | None = None, rounds: int | None = None,
               expires_at: str = "end", trigger_at: str | None = None,
               repeat_save: dict | None = None, damage: dict | None = None,
               concentration: bool = False) -> dict:
    """Register an effect with explicit timings and optional repeated triggers.

    Damage ``amount`` may be None for per-trigger, player-declared rolled damage.
    A save and damage in the same specification produce one atomic save+damage
    event; ``half_on_success`` is explicit in the damage specification.
    """
    if not isinstance(name, str) or not name.strip() or not isinstance(source, str):
        raise ValueError("Effect name/source required")
    if rounds is not None and (type(rounds) is not int or rounds < 1):
        raise ValueError("rounds must be positive")
    if expires_at not in PHASES or (trigger_at is not None and trigger_at not in PHASES):
        raise ValueError("Invalid trigger/expiry phase")
    if repeat_save is not None:
        from combat_events import SAVE_ABILITIES
        if (not isinstance(repeat_save, dict) or repeat_save.get("ability") not in SAVE_ABILITIES
                or type(repeat_save.get("dc")) is not int or repeat_save["dc"] < 1):
            raise ValueError("Invalid repeat saving throw")
        if trigger_at is None:
            raise ValueError("Repeated saves require trigger_at")
    if damage is not None:
        from combat_engine import DAMAGE_TYPES
        if (not isinstance(damage, dict) or damage.get("type") not in DAMAGE_TYPES
                or (damage.get("amount") is not None and (type(damage["amount"]) is not int or damage["amount"] < 0))
                or type(damage.get("half_on_success", False)) is not bool):
            raise ValueError("Damage requires a valid type and optional nonnegative amount")
        if trigger_at is None:
            raise ValueError("Delayed damage requires trigger_at")
    if concentration and (caster is None or not caster.name):
        raise ValueError("Concentration requires a caster")
    ident = uuid4().hex
    if concentration:
        from combat_events import begin_concentration
        begin_concentration(caster, name)
        caster.concentration["instance_id"] = ident
    entry = {"id": ident, "name": name, "source": source,
             "caster": caster.name if caster else None, "concentration": concentration,
             "rounds": rounds, "expires_at": expires_at, "trigger_at": trigger_at,
             "repeat_save": repeat_save, "damage": damage,
             "triggered_at": None}
    target.effect_state.setdefault("active_effects", []).append(entry)
    return {"type": "effect_started", "target": target.name, "id": ident, "effect": name}


def tick_effects(combat: CombatState, target: Combatant, phase: str) -> list[dict]:
    """Create one durable due event per affected combatant turn/phase.

    The token prevents duplicate events when turn advancement is retried. Events
    already queued remain pending even if the source expires, unless the DM
    explicitly dismisses them (e.g. when determining an untriggered area).
    """
    if phase not in PHASES:
        raise ValueError("Invalid phase")
    events, kept = [], []
    token = f"{combat.round_num}:{combat.turn_index}:{target.name.casefold()}:{phase}"
    for effect in target.effect_state.get("active_effects", []):
        caster = next((u for u in combat.order if u.name == effect.get("caster")), None)
        if effect.get("concentration") and (caster is None or not caster.concentration or caster.concentration.get("instance_id") != effect["id"]):
            events.append({"type": "effect_expired", "effect": effect["name"], "target": target.name, "reason": "concentration_ended"})
            continue
        first_tick = effect.get("last_tick") != token
        if first_tick:
            effect["last_tick"] = token
            if effect.get("trigger_at") == phase and (effect.get("repeat_save") or effect.get("damage")):
                save = effect.get("repeat_save")
                damage = effect.get("damage")
                event_type = ("effect_save_damage_due" if save and damage else
                              "effect_save_due" if save else "effect_damage_due")
                due = {"id": uuid4().hex, "effect_id": effect["id"], "type": event_type,
                       "effect": effect["name"], "target": target.name, "status": "pending",
                       "turn": token, "ability": save["ability"] if save else None,
                       "dc": save["dc"] if save else None,
                       "amount": damage.get("amount") if damage else None,
                       "damage_type": damage["type"] if damage else None,
                       "half_on_success": damage.get("half_on_success", False) if damage else False}
                # A single queue owns all due work. Never duplicate it in combatant state.
                _queue(combat).append(due)
                events.append(dict(due))
            if effect.get("expires_at") == phase and effect.get("rounds") is not None:
                effect["rounds"] -= 1
                if effect["rounds"] <= 0:
                    events.append({"type": "effect_expired", "effect": effect["name"], "target": target.name, "reason": "duration"})
                    if (effect.get("concentration") and caster is not None and caster.concentration
                            and caster.concentration.get("instance_id") == effect["id"]):
                        caster.concentration = None
                    continue
        kept.append(effect)
    target.effect_state["active_effects"] = kept
    return events


def resolve_effect_event(state, event_id: str, *, target_name: str | None = None,
                         player_total: int | None = None, damage: int | None = None,
                         dismiss: bool = False) -> dict:
    """Resolve/acknowledge a pending event exactly once and persist the outcome.

    Player saving throws are never rolled; monster saves use existing rules.
    Roll-dependent damage must be declared by the player/DM before resolution.
    Resolution occurs only after all inputs are validated.
    """
    from combat_events import find_unit, resolve_save
    from effect_handlers import EffectContext, execute_effects
    combat = state.party.combat
    event = next((e for e in _queue(combat) if e["id"] == event_id and e["status"] == "pending"), None)
    if event is None:
        raise ValueError("No unresolved effect event with that ID")
    if target_name is not None and target_name.casefold() != event["target"].casefold():
        raise ValueError("Event target mismatch")
    target = find_unit(combat, event["target"])
    if type(dismiss) is not bool:
        raise ValueError("dismiss must be a boolean")
    if dismiss:
        result = {"status": "dismissed", "event_id": event_id, "target": target.name}
    else:
        needs_save = event["ability"] is not None
        needs_damage = event["damage_type"] is not None
        if needs_save and target.is_player and type(player_total) is not int:
            raise ValueError("Player must report a saving throw total")
        if player_total is not None and type(player_total) is not int:
            raise ValueError("player_total must be an integer")
        if not needs_save and player_total is not None:
            raise ValueError("Event does not require a saving throw")
        if not needs_damage and damage is not None:
            raise ValueError("Event does not require damage")
        amount = event["amount"] if damage is None else damage
        if needs_damage and (type(amount) is not int or amount < 0):
            raise ValueError("Nonnegative reported damage required for this event")
        if needs_damage and event["amount"] is not None and damage is not None and damage != event["amount"]:
            raise ValueError("Damage differs from the established delayed amount")
        save = (resolve_save(target, event["ability"], event["dc"], player_total=player_total)
                if needs_save else None)
        if needs_damage:
            applied = amount // 2 if save and save["success"] and event["half_on_success"] else amount
            if save and save["success"] and not event["half_on_success"]:
                applied = 0
            caster = next((unit for unit in combat.order if unit.name == event.get("caster")), target)
            ctx = EffectContext(state=state, actor=caster, target=target, values={"damage": applied})
            execute_effects(ctx, [{"op": "apply_damage", "damage_type": event["damage_type"]}])
            mechanics = ctx.events
        else:
            mechanics = []
        if target.is_player:
            sheet = next((c for c in state.party.characters if c.matches_name(target.name)), None)
            if sheet:
                sheet.hp = target.hp
        result = {"status": "resolved", "event_id": event_id, "target": target.name,
                  "remaining_hp": target.hp, "save": save, "events": mechanics}
    event["status"] = result["status"]
    event["result"] = result
    state.save_party()
    return result


def resolve_pending_damage(state, target_name: str, event_id: str) -> dict:
    """Existing Acid Arrow command; now backed by the general event queue."""
    event = next((e for e in _queue(state.party.combat) if e["id"] == event_id and e["status"] == "pending"), None)
    if event is None or event["type"] != "effect_damage_due":
        raise ValueError("No unresolved due damage event for target")
    return resolve_effect_event(state, event_id, target_name=target_name)
