"""SRD 5.2.1 D20 tests and durable, intentionally small action lifecycle.

No model calls, dice rolls, global state or scene-specific rulings here. Player
roll totals are trusted; natural die values are optional, never inferred.
"""
from __future__ import annotations

from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, Field, model_validator

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
ABILITY_NAMES = dict(zip(("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"), ABILITIES))
SKILLS = {
    "acrobatics": "dex", "animal handling": "wis", "arcana": "int", "athletics": "str",
    "deception": "cha", "history": "int", "insight": "wis", "intimidation": "cha",
    "investigation": "int", "medicine": "wis", "nature": "int", "perception": "wis",
    "performance": "cha", "persuasion": "cha", "religion": "int", "sleight of hand": "dex",
    "stealth": "dex", "survival": "wis",
}


def canonical_ability(value: str) -> str:
    ability = str(value).strip().casefold()
    result = ABILITY_NAMES.get(ability, ability)
    if result not in ABILITIES:
        raise ValueError(f"Unknown ability: {value}")
    return result


def ability_modifier(score: int) -> int:
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 30:
        raise ValueError("Ability score must be an integer from 1 to 30")
    return (score - 10) // 2


def proficiency_bonus(level: int) -> int:
    if isinstance(level, bool) or not isinstance(level, int) or not 1 <= level <= 20:
        raise ValueError("Character level must be 1 through 20")
    return 2 + (level - 1) // 4


class D20Request(BaseModel):
    """A test request, never a license to auto-roll player dice."""
    id: str = Field(default_factory=lambda: uuid4().hex)
    actor: str = Field(min_length=1)
    kind: Literal["ability_check", "saving_throw", "attack_roll"]
    ability: str
    skill: str | None = None
    dc: int = Field(ge=0, le=100)
    target: str = ""
    description: str = ""
    modifier: int = 0          # Explicit OTHER modifier, not a replacement for ability/proficiency
    advantage: bool = False
    disadvantage: bool = False
    expertise: bool = False
    # Optional referee-provided proficiency, e.g. a situational skill/weapon training ruling.
    proficient: bool | None = None

    @model_validator(mode="after")
    def validate_fields(self):
        self.ability = canonical_ability(self.ability)
        if self.skill:
            self.skill = self.skill.strip().casefold().replace("_", " ").replace("-", " ")
            if self.skill not in SKILLS:
                raise ValueError(f"Unknown skill: {self.skill}")
            if self.kind != "ability_check":
                raise ValueError("Skills apply only to ability checks")
        if self.expertise and self.proficient is False:
            raise ValueError("Expertise requires proficiency")
        return self


class D20Outcome(BaseModel):
    id: str
    status: Literal["resolved"] = "resolved"
    kind: str
    actor: str
    target: str = ""
    total: int
    dc: int
    success: bool
    natural: int | None = None
    reported_total: int | None = None
    status_modifiers: list[dict] = Field(default_factory=list)
    modifier_breakdown: dict[str, int]
    mode: Literal["normal", "advantage", "disadvantage"]
    description: str = ""


class ResolutionEvent(BaseModel):
    """Minimal event footprint for future discovery/combat integrations."""
    type: Literal["check_requested", "check_resolved"]
    resolution_id: str
    actor: str
    result: D20Outcome | None = None


def mode_for(request: D20Request) -> str:
    if request.advantage == request.disadvantage:
        return "normal"
    return "advantage" if request.advantage else "disadvantage"


def resolve_d20(state, request: D20Request, character, *, total: int, natural: int | None = None, effect_target=None) -> D20Outcome:
    """Compare a *reported total* to the DC; no player dice are rolled.

    A natural 1/20 changes outcome only for attack rolls, per SRD 5.2.1.
    If a natural result is supplied, validate but do not reconstruct dice or
    infer whether a player applied advantage correctly.
    """
    if isinstance(total, bool) or not isinstance(total, int):
        raise ValueError("Reported total must be an integer")
    if natural is not None and (isinstance(natural, bool) or not isinstance(natural, int) or not 1 <= natural <= 20):
        raise ValueError("Natural die result must be an integer from 1 to 20")
    if not character.matches_name(request.actor):
        raise ValueError("Actor does not match the character")
    scores = character.ability_scores
    score_mod = ability_modifier(scores[ABILITIES.index(request.ability)]) if scores is not None else 0
    if request.proficient is not None:
        trained = request.proficient
    elif request.kind == "ability_check":
        trained = bool(request.skill and any(str(s).casefold() == request.skill for s in character.skills))
    elif request.kind == "saving_throw":
        trained = any(canonical_ability(str(s)) == request.ability for s in character.saves)
    else:
        # Weapon proficiency is not inferred from class; caller must opt in.
        trained = False
    bonus = character.proficiency_bonus if character.proficiency_bonus is not None else proficiency_bonus(character.level)
    if request.expertise and not trained:
        raise ValueError("Expertise requires proficiency")
    breakdown = {"ability": score_mod, "proficiency": bonus * (2 if request.expertise else 1) if trained else 0,
                 "other": request.modifier}
    from engines.rules.status_effects import roll_modifier
    reported_total = total
    adjustment = roll_modifier(state, effect_target if effect_target is not None else character, request.kind,
                               ability=request.ability, skill=request.skill, reported_total=total)
    total = adjustment["total"]
    success = total >= request.dc
    if request.kind == "attack_roll" and natural in (1, 20):
        success = natural == 20
    return D20Outcome(id=request.id, kind=request.kind, actor=character.name,
                      target=request.target, total=total, dc=request.dc, success=success,
                      reported_total=reported_total, status_modifiers=adjustment["breakdown"],
                      natural=natural, modifier_breakdown=breakdown,
                      mode=mode_for(request), description=request.description)


def request_check(state, request: D20Request) -> dict:
    if state.party.pending is not None:
        raise ValueError("Resolve the pending check before creating another")
    if not any(c.matches_name(request.actor) for c in state.party.characters):
        raise ValueError("Unknown player character")
    character = next(c for c in state.party.characters if c.matches_name(request.actor))
    combat = getattr(state.party, "combat", None)
    unit = next((u for u in combat.order if u.is_player and character.matches_name(u.name)), None) if combat and combat.active else None
    from engines.rules.status_effects import roll_advantage
    advantage, disadvantage = roll_advantage(state, unit or character, request.kind, request.ability, request.skill)
    request = request.model_copy(update={"advantage": request.advantage or advantage,
                                         "disadvantage": request.disadvantage or disadvantage})
    state.party.pending = request
    state.save_party()
    return {"status": "awaiting_player_roll", "request": request.model_dump(exclude_none=True),
            "event": ResolutionEvent(type="check_requested", resolution_id=request.id, actor=request.actor).model_dump(exclude_none=True)}


def submit_check(state, *, total: int, natural: int | None = None, resolution_id: str | None = None) -> dict:
    request = state.party.pending_for(D20Request)
    if request is None:
        raise ValueError("No pending D20 check")
    if resolution_id is not None and resolution_id != request.id:
        raise ValueError("Resolution ID does not match pending check")
    character = next((c for c in state.party.characters if c.matches_name(request.actor)), None)
    if character is None:
        raise ValueError("Pending check character no longer exists")
    combat = getattr(state.party, "combat", None)
    unit = next((u for u in combat.order if u.is_player and character.matches_name(u.name)), None) if combat and combat.active else None
    result = resolve_d20(state, request, character, total=total, natural=natural, effect_target=unit)
    state.party.pending = None
    state.party.last_resolution = result
    from engines.rules.action_engine import resume_trigger_operations
    continuation = resume_trigger_operations(state, result) if any(f.action == "trigger_operations" for f in getattr(state.party, "execution_stack", [])) else []
    state.save_party()
    return {"status": "resolved", "result": result.model_dump(exclude_none=True),
            **({"continuation": continuation} if continuation else {}),
            "event": ResolutionEvent(type="check_resolved", resolution_id=request.id,
                                     actor=character.name, result=result).model_dump(exclude_none=True)}
