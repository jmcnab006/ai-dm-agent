"""Shared action boundary. Existing resolvers retain their validation contracts."""
from __future__ import annotations


class ActionInputRequired(ValueError):
    """A resolver needs a declared choice before it can finish."""

    def __init__(self, field, kind, choices):
        super().__init__(f"Select a recognized {kind} using {field}")
        self.requirement = {"field": field, "type": "choice", "kind": kind,
                            "choices": list(choices)}


def resolve_action(state, action, inputs):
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
        return {"status": "requires_input", "action": action, "inputs": dict(inputs),
                "required_inputs": [{**exc.requirement, "selected_by": "player" if player else "dm"}]}
    except Exception:
        state.party = snapshot
        raise
    finally:
        state.save_party = save
