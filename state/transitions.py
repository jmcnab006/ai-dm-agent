"""Read-only state transition guard used by narrative and combat flow."""


def encounter_pending(state) -> bool:
    return (not state.party.combat.active
            and state.party.current_node not in state.party.resolved_encounter_nodes
            and bool(state.active_node.monsters))


def can_leave_scene(state) -> bool:
    """Advisory only. The authoritative move_to_node tool enforces the gate."""
    return not state.party.combat.active and not encounter_pending(state)
