"""Shared action boundary. Existing resolvers retain their validation contracts."""
from __future__ import annotations
from engines.rules.pending import PendingAction, ExecutionFrame


from contextlib import contextmanager


@contextmanager
def action_transaction(state):
    """One party-state commit boundary, with nested rollback savepoints."""
    snapshot = state.party.model_copy(deep=True)
    save = state.save_party
    requested = False

    def defer_save():
        nonlocal requested
        requested = True

    state.save_party = defer_save
    try:
        yield
        if requested or state.party != snapshot:
            save()
    except BaseException:
        state.party = snapshot
        raise
    finally:
        state.save_party = save


class RejectedAction(Exception):
    """A tool returned a mechanical validation error instead of raising."""


def dispatch_action(state, dispatch):
    """Execute an engine command atomically, including JSON error results."""
    import json
    if not hasattr(getattr(state, "party", None), "model_copy"):
        return dispatch()
    try:
        with action_transaction(state):
            result = dispatch()
            payload = json.loads(result)
            if isinstance(payload, dict) and "error" in payload:
                raise RejectedAction(result)
            return result
    except RejectedAction as exc:
        return str(exc)


class ActionInputRequired(ValueError):
    """A resolver needs a declared choice before it can finish."""

    def __init__(self, field, kind, choices):
        super().__init__(f"Select a recognized {kind} using {field}")
        self.requirement = {"field": field, "type": "choice", "kind": kind,
                            "choices": list(choices)}


def resolve_action(state, action, inputs):
    from uuid import uuid4
    if state.party.pending is not None:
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
    try:
        with action_transaction(state):
            result = handlers[action]()
            if result.get("status") == "reaction_prompt":
                state.party.execution_stack.append(ExecutionFrame(
                    id=uuid4().hex, action=action, inputs=inputs,
                    window_id=result["window"]["id"],
                    checkpoints=result.pop("checkpoints", {})))
            return result
    except ActionInputRequired as exc:
        with action_transaction(state):
            player = any(c.matches_name(str(inputs.get("actor", ""))) for c in state.party.characters)
            requirements = [{**exc.requirement, "selected_by": "player" if player else "dm"}]
            pending = PendingAction(id=uuid4().hex, action=action, inputs=inputs, requirements=requirements)
            state.party.pending = pending
            return {"status": "requires_input", "action_id": pending.id, "action": action,
                    "inputs": dict(inputs), "required_inputs": requirements}


def submit_resolution(state, inputs, action_id=None, operation=None):
    """Resume a stored choice or dispatch an existing mechanical continuation."""
    pending = state.party.pending_for(PendingAction)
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
        with action_transaction(state):
            state.party.pending = None
            return resolve_action(state, pending.action, {**pending.inputs, **inputs})
    from engines.rules.resolution import D20Request
    from engines.rules.adjudication import AdjudicationRequest
    expected = {D20Request: "submit_check", AdjudicationRequest: "submit_dm_adjudication"}
    if state.party.pending is not None and operation != expected.get(type(state.party.pending)):
        raise ValueError("Resolution operation does not match pending request")
    if action_id is not None:
        raise ValueError("No matching pending action")
    from tools import execute_tool
    import json
    if operation not in {"submit_check", "submit_dm_adjudication", "resolve_pending_damage", "resolve_reaction_window", "resolve_effect_event"}:
        raise ValueError("Unknown resolution operation")
    # Explicit event/window IDs identify a mechanical operation, not its payload.
    # A retry with the same inputs returns the recorded outcome; conflicting
    # retries are rejected. Reaction use and finish are distinct operations.
    identity = inputs.get("event_id") or inputs.get("window_id") or inputs.get("resolution_id") or inputs.get("request_id")
    key = json.dumps([operation, identity, inputs.get("decision") if operation == "resolve_reaction_window" else None]) if identity else None
    with action_transaction(state):
        receipts = state.party.resolution_receipts
        if key and key in receipts:
            receipt = receipts[key]
            if receipt["inputs"] != inputs:
                raise ValueError("Conflicting replay of completed resolution")
            return receipt["result"]
        result = json.loads(execute_tool(operation, inputs, state))
        if "error" in result:
            return result
        if operation == "resolve_reaction_window" and result.get("status") in {"resumed", "cancelled"}:
            stack = state.party.execution_stack
            if stack and stack[-1].window_id == identity:
                frame = stack.pop()
                if result["status"] == "resumed":
                    # The original inputs are authoritative, not reconstructed by the DM.
                    state._mechanical_checkpoints = frame.checkpoints
                    try:
                        resumed = resolve_action(state, frame.action, frame.inputs)
                    finally:
                        del state._mechanical_checkpoints
                    result = {**result, "continuation": resumed}
                else:
                    from catalog_actions import _clear_spell_reaction
                    _clear_spell_reaction(state, frame.inputs)
        if key:
            state.party.resolution_receipts[key] = {"inputs": inputs, "result": result}
        return result
