"""Shared action boundary. Existing resolvers retain their validation contracts."""
from __future__ import annotations


class ActionInputRequired(ValueError):
    """A resolver needs a declared choice before it can finish."""

    def __init__(self, field, kind, choices):
        super().__init__(f"Select a recognized {kind} using {field}")
        self.requirement = {"field": field, "type": "choice", "kind": kind,
                            "choices": list(choices)}


def resolve_action(state, action, inputs):
    from uuid import uuid4
    from state_manager import PendingAction
    if state.party.pending_action is not None:
        raise ValueError("Resolve the pending action first")
    from catalog_actions import resolve_catalog_action
    from engines.rules.character_resources import modify_character, take_rest
    from inventory import resolve_item_action
    handlers = {
        'catalog_action': lambda: resolve_catalog_action(state, inputs),
        'modify_character': lambda: modify_character(state, **inputs),
        'take_rest': lambda: take_rest(state, **inputs),
        'item_action': lambda: {'status': 'ok', **resolve_item_action(state, inputs)},
    }
    if not isinstance(action, str) or action not in handlers or not isinstance(inputs, dict):
        raise ValueError('Unknown action or invalid inputs')
    if state.party.combat.pending_reaction and action == 'catalog_action':
        raise ValueError('Pending reaction window must resolve before action continues')
    snapshot = state.party.model_copy(deep=True)
    save = state.save_party
    requested = False
    def defer_save():
        nonlocal requested
        requested = True
    # Existing resolvers may request saves while executing nested operations.
    state.save_party = defer_save
    try:
        result = handlers[action]()
        if requested:
            save()
        return result
    except ActionInputRequired as exc:
        state.party = snapshot
        player = any(c.matches_name(str(inputs.get("actor", ""))) for c in snapshot.characters)
        requirements = [{**exc.requirement, "selected_by": "player" if player else "dm"}]
        pending = PendingAction(id=uuid4().hex, action=action, inputs=inputs, requirements=requirements)
        state.party.pending_action = pending
        save()
        return {"status": "requires_input", "action_id": pending.id, "action": action,
                "inputs": dict(inputs), "required_inputs": requirements}
    except Exception:
        state.party = snapshot
        raise
    finally:
        state.save_party = save


def submit_resolution(state, inputs, action_id=None, operation=None):
    """Resume a stored choice or dispatch an existing mechanical continuation."""
    pending = state.party.pending_action
    if pending is not None:
        if action_id != pending.id or operation is not None:
            raise ValueError("Expected the pending action ID")
        fields = {r["field"] for r in pending.requirements}
        if set(inputs) != fields:
            raise ValueError("Supply exactly the requested fields")
        for requirement in pending.requirements:
            value = inputs[requirement["field"]]
            if not isinstance(value, str) or value.casefold() not in {str(c).casefold() for c in requirement["choices"]}:
                raise ValueError("Invalid choice")
        snapshot = state.party.model_copy(deep=True)
        save = state.save_party
        state.party.pending_action = None
        state.save_party = lambda: None
        try:
            result = resolve_action(state, pending.action, {**pending.inputs, **inputs})
            save()
            return result
        except Exception:
            state.party = snapshot
            raise
        finally:
            state.save_party = save
    if action_id is not None:
        raise ValueError("No matching pending action")
    from tools import execute_tool
    import json
    if operation not in {"submit_check", "submit_dm_adjudication", "resolve_pending_damage", "resolve_reaction_window", "resolve_effect_event"}:
        raise ValueError("Unknown resolution operation")
    return json.loads(execute_tool(operation, inputs, state))
