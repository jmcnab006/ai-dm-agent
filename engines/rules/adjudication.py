"""Bounded, persisted AI-adjudication requests for non-mechanical spell effects.

The model proposes an outcome using the normal orchestrator tool loop. Python
validates the decision shape and binds it to the pending spell/scene; it does NOT
accept arbitrary model-authored mutations of world, inventory or character state.
"""
from __future__ import annotations

from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, Field

AdjudicationCategory = Literal["discovery", "location", "social", "illusion", "world"]


class AdjudicationRequest(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    actor: str = Field(min_length=1)
    spell_id: str = Field(min_length=1)
    spell_name: str = Field(min_length=1)
    category: AdjudicationCategory
    instruction: str = Field(min_length=10, max_length=800)
    target: str = Field(default="", max_length=160)
    description: str = Field(default="", max_length=6000)
    scene_id: str = Field(min_length=1)
    # The model can decide only a narrative outcome, not arbitrary state writes.
    allowed_outcomes: list[Literal["no_effect", "partial", "success", "uncertain"]] = Field(
        default_factory=lambda: ["no_effect", "partial", "success", "uncertain"])


class AdjudicationDecision(BaseModel):
    request_id: str
    spell_id: str
    actor: str
    category: AdjudicationCategory
    outcome: Literal["no_effect", "partial", "success", "uncertain"]
    summary: str = Field(min_length=1, max_length=600)
    # No free-form state_changes or fact records: the next phase will add
    # discovery permissions and explicit trusted fact identifiers.


def validate_spec(spec: dict) -> None:
    if set(spec) - {"when", "result"} != {"op", "category", "instruction"}:
        raise ValueError("dm_adjudication requires only op, category and instruction")
    if spec.get("category") not in {"discovery", "location", "social", "illusion", "world"}:
        raise ValueError("Invalid dm_adjudication category")
    instruction = spec.get("instruction")
    if not isinstance(instruction, str) or not 10 <= len(instruction.strip()) <= 800:
        raise ValueError("dm_adjudication instruction must be 10-800 characters")


def queue_adjudication(state, entry: dict, actor: str, target: str, spec: dict) -> dict:
    validate_spec(spec)
    if state.party.pending is not None:
        raise ValueError("Resolve the outstanding request before another")
    request = AdjudicationRequest(
        actor=actor, spell_id=entry["id"], spell_name=entry["name"],
        category=spec["category"], instruction=spec["instruction"], target=target,
        description=entry.get("description", ""), scene_id=state.party.current_node)
    state.party.pending = request
    state.save_party()
    return {"status": "pending_dm_adjudication", "request": request.model_dump(),
            "next_step": "Use submit_dm_adjudication after evaluating the spell against actual scene facts. "
                         "Do not assume a discovery, invent a fact, or modify world state."}


def submit_adjudication(state, *, request_id: str, outcome: str, summary: str) -> dict:
    request = state.party.pending_for(AdjudicationRequest)
    if request is None:
        raise ValueError("No pending DM adjudication")
    if request.id != request_id:
        raise ValueError("Adjudication request ID mismatch")
    if request.scene_id != state.party.current_node:
        raise ValueError("Scene changed since the spell was invoked")
    decision = AdjudicationDecision(
        request_id=request.id, spell_id=request.spell_id, actor=request.actor,
        category=request.category, outcome=outcome, summary=summary)
    if decision.outcome not in request.allowed_outcomes:
        raise ValueError("Outcome is not permitted for this adjudication")
    state.party.last_adjudication = decision
    state.party.pending = None
    from engines.rules.action_engine import resume_trigger_operations
    continuation = resume_trigger_operations(state, decision) if any(f.action == "trigger_operations" for f in state.party.execution_stack) else []
    state.save_party()
    return {"continuation": continuation, "status": "adjudicated", "decision": decision.model_dump(),
            "state_changes_applied": bool(continuation),
            "note": "This records a narrative decision only. Mechanical changes and discoveries "
                    "require their separate authorized tools."}
