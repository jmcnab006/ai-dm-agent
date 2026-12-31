"""SRD 5.2.1-inspired, deterministic monster mechanics.

The LLM chooses an action and supplies observed player rolls. This module
resolves *monster* dice, resistances, immunity, triggered traits, recharge and
limited uses. It does not roll player saves, track positioning, choose targets,
or silently execute arbitrary effects written in adventure descriptions.

SRD material is used under CC BY 4.0. See docs/combat-engine.md for the
required attribution and source link. No runtime web access is required.
"""

import random
import re
from typing import Dict, Any

from state_manager import Combatant, MonsterAbility

# Names must be canonical in adventure JSON. Case-insensitive matching prevents
# inconsistent tool arguments such as "Fire" versus "fire".
DAMAGE_TYPES = frozenset({
    "acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic",
    "piercing", "poison", "psychic", "radiant", "slashing", "thunder",
})
ABILITY_HANDLERS = {"undead_fortitude", "regeneration"}


def validate_monster_abilities(abilities: list[MonsterAbility]) -> None:
    """Reject unknown passive mechanics instead of silently ignoring rules.

    Actions use the generic resource/recharge handler, but only damage rolls
    and save requests are emitted. Descriptions alone are NOT executable code.
    """
    seen = set()
    for ability in abilities:
        if ability.id in seen:
            raise ValueError(f"Duplicate monster ability ID: {ability.id}")
        seen.add(ability.id)
        if ability.type == "passive":
            if ability.id not in ABILITY_HANDLERS:
                if ability.mechanics.get("trigger") not in {"on_zero_hp", "on_damage", "on_turn_start", "on_turn_end"}:
                    raise ValueError(f"Unsupported passive ability: {ability.id}")
                from effect_handlers import validate_effects
                validate_effects(ability.mechanics.get("effects"))
        elif ability.type != "action":
            raise ValueError(f"Unsupported ability type: {ability.type}")
        config = ability.mechanics
        if ability.type == "action":
            minimum = config.get("recharge_min")
            uses = config.get("max_uses")
            if minimum is not None and (type(minimum) is not int or minimum not in range(1, 7)):
                raise ValueError(f"Invalid recharge_min on {ability.id}: expected 1-6")
            if uses is not None and (type(uses) is not int or uses < 0):
                raise ValueError(f"Invalid max_uses on {ability.id}")
            if minimum is not None and uses is not None:
                raise ValueError(f"{ability.id}: use recharge_min OR max_uses, not both")
            dice = config.get("damage_dice")
            if dice is not None and not re.fullmatch(r"\d+d\d+(?:[+-]\d+)?", dice):
                raise ValueError(f"Invalid damage_dice on {ability.id}")
            dtype = config.get("damage_type")
            if dtype is not None and str(dtype).lower() not in DAMAGE_TYPES:
                raise ValueError(f"Unknown damage_type on {ability.id}")


def initialize_monster_resources(unit: Combatant) -> None:
    """Set every action ready at encounter start; copy per-day use budgets."""
    validate_monster_abilities(unit.abilities)
    for ability in unit.abilities:
        if ability.type == "action":
            unit.ability_ready.setdefault(ability.id, True)
            max_uses = ability.mechanics.get("max_uses")
            if max_uses is not None:
                unit.ability_uses_remaining.setdefault(ability.id, max_uses)


def _roll_dice(notation: str) -> int:
    """Roll one validated expression; dice of a critical hit handled by caller."""
    match = re.fullmatch(r"(\d+)d(\d+)([+-]\d+)?", notation)
    if not match:
        raise ValueError(f"Invalid dice notation: {notation}")
    count, sides, bonus = int(match[1]), int(match[2]), int(match[3] or 0)
    if not (1 <= count <= 100 and 2 <= sides <= 1000):
        raise ValueError("Dice expression outside supported bounds")
    return sum(random.randint(1, sides) for _ in range(count)) + bonus


def roll_damage(notation: str, critical: bool = False) -> int:
    """Roll monster damage; on a critical hit, double *dice only*.

    SRD 5.2.1 doubles damage dice for critical hits, but flat modifiers are
    added once. For example, critical 1d6+2 means 2d6+2, not 2d6+4.
    """
    match = re.fullmatch(r"(\d+)d(\d+)([+-]\d+)?", notation)
    if not match:
        raise ValueError(f"Invalid dice notation: {notation}")
    count, sides, bonus = int(match[1]), int(match[2]), int(match[3] or 0)
    if not (1 <= count <= 100 and 2 <= sides <= 1000):
        raise ValueError("Dice expression outside supported bounds")
    number_of_dice = count * (2 if critical else 1)
    return max(0, sum(random.randint(1, sides) for _ in range(number_of_dice)) + bonus)


def _defense_damage(unit: Combatant, amount: int, damage_type: str | None) -> tuple[int, list[dict]]:
    """Apply immunity, then resistance (floor), then vulnerability.

    SRD order is important: resistance/vulnerability do not stack within their
    categories. The engine assumes pre-resistance damage has already had any
    bonuses/penalties applied by the action producing the damage.
    """
    events = []
    if damage_type is None:
        if unit.damage_resistances or unit.damage_immunities or unit.damage_vulnerabilities:
            raise ValueError("damage_type is required for a monster with damage defenses")
        return amount, events
    dtype = damage_type.lower()
    if dtype not in DAMAGE_TYPES:
        raise ValueError(f"Unknown damage type: {dtype}")
    if dtype in [x.lower() for x in unit.damage_immunities]:
        events.append({"type": "immunity", "damage_type": dtype})
        return 0, events
    effect_resistances = [kind.lower() for effect in unit.effect_state.get("active_effects", [])
                          for kind in effect.get("resistance", [])]
    if dtype in [x.lower() for x in unit.damage_resistances] or dtype in effect_resistances:
        amount //= 2
        events.append({"type": "resistance", "damage_type": dtype})
    if dtype in [x.lower() for x in unit.damage_vulnerabilities]:
        amount *= 2
        events.append({"type": "vulnerability", "damage_type": dtype})
    # Resistance spell: once per creature turn, DM rolls 1d4. This is a
    # reduction, not damage resistance (which halves), and never below zero.
    token = unit.effect_state.get("current_turn_token")
    if amount > 0:
        for effect in unit.effect_state.get("active_effects", []):
            if (effect.get("capability") == "damage_reduction_d4_once_per_turn"
                    and effect.get("choice") == dtype
                    and effect.get("last_reduction_turn") != token):
                reduction = random.randint(1, 4)
                amount = max(0, amount - reduction)
                effect["last_reduction_turn"] = token
                events.append({"type": "damage_reduction", "source": effect["name"],
                               "damage_type": dtype, "d4_roll": reduction,
                               "remaining_damage": amount})
                break
    return amount, events


def apply_monster_damage(unit: Combatant, damage: int, damage_type: str | None = None,
                         critical: bool = False) -> Dict[str, Any]:
    """Resolve a single hit and triggered post-damage traits exactly once.

    Pass a nonnegative integer amount *already containing* any critical dice;
    critical says whether the attack was critical, not whether to double again.
    Critical defaults to False unless the attacker explicitly reported one.
    The caller persists mutated unit HP only after this function succeeds.
    """
    if type(damage) is not int or damage < 0:
        raise ValueError("damage must be a nonnegative integer")
    if unit.is_player:
        raise ValueError("damage_monster requires a monster")
    if unit.hp <= 0 and not any(a.id == "regeneration" and
        a.mechanics.get("allow_at_zero", False) for a in unit.abilities):
        raise ValueError("Cannot damage a monster already at 0 HP")
    if type(critical) is not bool:
        raise ValueError("critical must be a boolean")
    dealt, events = _defense_damage(unit, damage, damage_type)
    before = unit.hp
    relevant = next((a for a in unit.abilities if a.id == "undead_fortitude"
                     and not a.mechanics.get("effects")), None)
    # An omitted critical flag is an ordinary hit. Damage type is still
    # required for lethal Undead Fortitude so radiant bypass works correctly.
    if relevant and dealt >= before and dealt > 0 and damage_type is None:
        raise ValueError("damage_type required for lethal Undead Fortitude damage")
    unit.hp = max(0, before - dealt)
    if damage_type is not None and dealt > 0:
        for ability in unit.abilities:
            if ability.id == "regeneration":
                blocked = [x.lower() for x in ability.mechanics.get("blocked_by", [])]
                if damage_type.lower() in blocked:
                    unit.regeneration_suppressed = True
                    events.append({"type": "regeneration_suppressed", "damage_type": damage_type.lower()})
    if unit.hp == 0 and dealt > 0 and relevant:
        # Monster saving throws are rolled by Python, never the LLM.
        if damage_type.lower() != "radiant" and critical is not True:
            bonus = unit.saving_throws.get("con", 0)
            dc = 5 + dealt
            roll = random.randint(1, 20)
            total = roll + bonus
            success = total >= dc
            if success:
                unit.hp = 1
            events.append({"type": "undead_fortitude", "roll": roll, "bonus": bonus,
                           "total": total, "dc": dc, "success": success})
        else:
            events.append({"type": "undead_fortitude_bypassed", "reason": "critical" if critical else "radiant"})
    return {"monster": unit.name, "damage": damage, "damage_type": damage_type,
            "effective_damage": dealt, "previous_hp": before, "remaining_hp": unit.hp,
            "defeated": unit.hp == 0, "events": events}


def start_monster_turn(unit: Combatant) -> list[dict]:
    """Apply start-of-turn regeneration and recharge for the active monster.

    A regeneration ability with allow_at_zero may restore a creature from 0 HP
    (troll-style), but the current initiative scheduler skips zero-HP units;
    full dying/death/turn-at-zero rules are not yet implemented in the game.
    Thus only *living* monsters reach this routine automatically for now.
    """
    if unit.is_player:
        return []
    if unit.hp <= 0 and not any(a.id == "regeneration" and
            a.mechanics.get("allow_at_zero", False) for a in unit.abilities):
        return []
    events = []
    for ability in unit.abilities:
        if ability.id == "regeneration":
            amount = ability.mechanics.get("hp", 0)
            if type(amount) is not int or amount < 0:
                raise ValueError("regeneration hp must be a nonnegative integer")
            if unit.regeneration_suppressed:
                events.append({"type": "regeneration_blocked", "ability": ability.id})
            elif amount and (unit.hp > 0 or ability.mechanics.get("allow_at_zero", False)):
                before = unit.hp
                unit.hp = min(unit.max_hp, unit.hp + amount)
                events.append({"type": "regeneration", "healed": unit.hp - before})
            unit.regeneration_suppressed = False
        elif ability.type == "action" and "recharge_min" in ability.mechanics:
            if not unit.ability_ready.get(ability.id, True):
                roll = random.randint(1, 6)
                ready = roll >= ability.mechanics["recharge_min"]
                if ready:
                    unit.ability_ready[ability.id] = True
                events.append({"type": "recharge", "ability": ability.id,
                               "roll": roll, "ready": ready})
    return events


def use_monster_action(unit: Combatant, ability_id: str) -> Dict[str, Any]:
    """Expend a monster action resource and produce a save/damage instruction.

    Does not roll player saves or apply damage to them. The DM must request a
    player's roll, then use update_hp following the agreed outcome. Damage dice
    are rolled here *once* when the action is declared; the tool result is a
    structured request, not an automatic area-effect resolver.
    """
    ability = next((x for x in unit.abilities if x.id == ability_id and x.type == "action"), None)
    if ability is None:
        raise ValueError(f"Unknown monster action: {ability_id}")
    if unit.hp <= 0:
        raise ValueError("Defeated monster cannot use actions")
    if not unit.ability_ready.get(ability.id, True):
        raise ValueError(f"{ability.name} is not recharged")
    if ability.id in unit.ability_uses_remaining and unit.ability_uses_remaining[ability.id] == 0:
        raise ValueError(f"{ability.name} has no uses remaining")
    dice = ability.mechanics.get("damage_dice")
    rolled = _roll_dice(dice) if dice else None
    if "recharge_min" in ability.mechanics:
        unit.ability_ready[ability.id] = False
    if ability.id in unit.ability_uses_remaining:
        unit.ability_uses_remaining[ability.id] -= 1
    return {"status": "declared", "monster": unit.name, "ability": ability.name,
            "description": ability.description, "damage": rolled,
            "damage_type": ability.mechanics.get("damage_type"),
            "save_ability": ability.mechanics.get("save_ability"),
            "save_dc": ability.mechanics.get("save_dc"),
            "half_on_success": ability.mechanics.get("half_on_success", False),
            "note": "Ask players for required saving throws; damage is not automatically applied."}


def add_monster_condition(unit: Combatant, condition: str) -> Dict[str, Any]:
    """Record an explicitly chosen condition, respecting condition immunity.

    This only tracks labels; action restrictions, durations and advantage are
    not yet automated. Do not treat this as a full condition mechanics engine.
    """
    condition = condition.strip().lower()
    if not condition:
        raise ValueError("condition must be nonempty")
    if condition in {x.lower() for x in unit.condition_immunities}:
        return {"status": "immune", "condition": condition, "monster": unit.name}
    if condition not in unit.conditions:
        unit.conditions.append(condition)
    return {"status": "applied", "condition": condition, "monster": unit.name}
