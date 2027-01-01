"""Minimum relevant structured context for the selected engine set."""
from __future__ import annotations
from engines.rules.resolution import D20Request
from engines.rules.adjudication import AdjudicationRequest
import json


def _json(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, default=str)


class ContextBuilder:
    """Build private model context without embedding the entire catalog."""

    def build(self, state, intent) -> str:
        party = state.party
        node = state.active_node
        # Only include player sheets and scene information necessary for this
        # turn. Full JSON catalogs are retrieved by tools on demand.
        characters = [c.model_dump(by_alias=True, exclude_none=True) for c in party.characters]
        visible_items = [x.model_dump() for x in node.items if not x.hidden and not x.container]
        concealed_items = [x.model_dump() for x in node.items if x.hidden or x.container]
        sections = [
            "PLAYER CHARACTERS (private model context):\n" + _json(characters),
            "CURRENT SCENE (private DM information):\n" + _json({
                "node_id": party.current_node,
                "name": node.name,
                "read_aloud": node.read_aloud,
                "dm_secrets": node.dm_secrets,
                "checks": [c.model_dump() for c in node.checks],
                "exits": node.exits,
                "visible_items": visible_items,
                "monsters": [x.model_dump() for x in node.monsters],
            }),
            "OBSERVABLE ENVIRONMENT:\n" + _json(party.environment.model_dump()),
            "UNREVEALED SCENE ITEMS (DM-ONLY, NEVER REVEAL BEFORE DISCOVERY OR OPENING THE CONTAINER):\n" + _json(concealed_items),
        ]
        if party.pending_for(AdjudicationRequest) is not None:
            sections.append("PENDING DM ADJUDICATION (use submit_resolution (operation=submit_dm_adjudication); no automatic state writes):\n"
                            + _json(party.pending_for(AdjudicationRequest).model_dump()))
        if party.last_adjudication is not None:
            sections.append("LAST DM ADJUDICATION (already recorded; do not repeat):\n"
                            + _json(party.last_adjudication.model_dump()))
        if party.pending_for(D20Request) is not None:
            sections.append("PENDING PLAYER ROLL (resolve before further action):\n" + _json(party.pending_for(D20Request).model_dump(exclude_none=True)))
        if party.last_resolution is not None:
            sections.append("LAST D20 RESOLUTION (already applied; do not repeat):\n" + _json(party.last_resolution.model_dump(exclude_none=True)))
        if "narrative" in intent.engines:
            sections.append("STORY OVERVIEW (DM-only):\n" + _json(state.module.overview.model_dump()))
            sections.append("PASSIVE PERCEPTION TOTALS:\n" + _json({c.name: c.passive_perception_score for c in party.characters}))
            sections.append("RESOLVED ENCOUNTER NODES:\n" + _json(party.resolved_encounter_nodes))
        if "combat" in intent.engines:
            sections.append("ACTIVE COMBAT STATE:\n" + _json(party.combat.model_dump()))
        return "\n\n".join(sections)
