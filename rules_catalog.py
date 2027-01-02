"""Versioned, local SRD 5.2.1 rules catalog (no network or dynamic code execution).

Adventure authors can add JSON definitions under rules/srd_5_2_1 or load a
custom catalog directory explicitly. All definitions are validated before use.
Templates are deep-copied, so encounter overrides do not modify the catalog.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

CATALOG = Path(__file__).resolve().parent / "rules" / "srd_5_2_1"
_ID = re.compile(r"^[a-z][a-z0-9_]*$")


def load_entry(kind: str, entry_id: str, root: Path | None = None) -> dict[str, Any]:
    """Read one spell/monster/ability by safe ID; never accept relative paths."""
    if kind not in {"spells", "monsters", "abilities"} or not _ID.fullmatch(entry_id):
        raise ValueError("Invalid catalog kind or ID")
    path = (root or CATALOG) / kind / f"{entry_id}.json"
    if not path.is_file():
        raise ValueError(f"Unknown {kind} catalog entry: {entry_id}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("id") != entry_id:
        raise ValueError(f"Invalid catalog entry identity: {path}")
    if kind == "spells":
        from spell_schema import normalize_spell_entry
        data = normalize_spell_entry(data)
        # Keep the returned reference metadata complete while honoring older
        # validators that reject blank optional strings. Invalid types remain.
        reference_fields = {
            "school", "casting_time", "range", "components", "duration",
            "description", "higher_levels",
        }
        validation_view = {
            key: value for key, value in data.items()
            if key not in reference_fields or value != ""
        }
        validate_spell(validation_view)
    elif kind == "abilities":
        validate_ability(data)
    else:
        if not isinstance(data.get("monster"), dict):
            raise ValueError("Monster template lacks 'monster' object")
        # Existing rich stat-block validation remains authoritative; defaults
        # are added afterward so missing save/initiative values can still be
        # derived from ability scores rather than falsely read as zero.
        if "ruleset" in data:
            from monster_compendium import validate_monster_entry
            validate_monster_entry(data)
            from monster_schema import normalize_monster_entry
            data = normalize_monster_entry(data)
    return copy.deepcopy(data)


def _spell_key(value: str) -> str:
    """Treat spaces, punctuation, and underscores alike in spell names."""
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def resolve_spell_id(spoken: str, root: Path | None = None) -> str | None:
    """Resolve a spell name or ID uniquely, without spell-specific aliases.

    Used for AI tool IDs such as 'firebolt', when the canonical ID is
    'fire_bolt'. Never guess if normalized names collide.
    """
    key = _spell_key(spoken)
    if not key:
        return None
    matches = set()
    for path in (root or CATALOG).joinpath("spells").glob("*.json"):
        raw = json.loads(path.read_text(encoding="utf-8"))
        names = [path.stem, raw.get("name", ""), *(raw.get("aliases") or [])]
        if any(isinstance(name, str) and _spell_key(name) == key for name in names):
            matches.add(path.stem)
    return next(iter(matches)) if len(matches) == 1 else None


def find_spell_in_text(text: str, root: Path | None = None) -> dict[str, Any] | None:
    """Find an unambiguous spell even when players omit word separators.

    'Fire Bolt', 'Firebolt', and 'fire-bolt' match the same JSON entry.
    Distinct mentioned spells remain ambiguous.
    """
    matched = set()
    for path in (root or CATALOG).joinpath("spells").glob("*.json"):
        raw = json.loads(path.read_text(encoding="utf-8"))
        names = [path.stem.replace("_", " "), raw.get("name", ""), *(raw.get("aliases") or [])]
        for name in names:
            if not isinstance(name, str) or not name.strip():
                continue
            parts = re.findall(r"[a-z0-9]+", name.casefold())
            if not parts:
                continue
            pattern = r"(?<!\w)" + r"[\s_-]*".join(map(re.escape, parts)) + r"(?!\w)"
            if re.search(pattern, text, re.I):
                matched.add(path.stem)
                break
    return load_entry("spells", next(iter(matched)), root) if len(matched) == 1 else None


def validate_spell(data: dict[str, Any]) -> None:
    """Reject unsupported spells rather than narrating an unimplemented effect."""
    if not isinstance(data.get("name"), str) or not data["name"]:
        raise ValueError("Spell must have a name")
    if not isinstance(data.get("level"), int) or data["level"] not in range(10):
        raise ValueError("Spell level must be 0-9")
    aliases = data.get("aliases", [])
    if not isinstance(aliases, list) or any(not isinstance(a, str) or not a.strip() for a in aliases):
        raise ValueError("Spell aliases must be a list of nonempty strings")
    if len({_spell_key(a) for a in aliases}) != len(aliases):
        raise ValueError("Duplicate normalized spell aliases")
    if data.get("resolution") not in {"effects", "manual"}:
        raise ValueError("Spell resolution must be effects or manual")
    mechanics = data.get("mechanics")
    if not isinstance(mechanics, dict):
        raise ValueError("Spell must declare mechanics: attack_roll and saving_throw")
    if mechanics.get("attack_roll") not in {"none", "spell", "situational"}:
        raise ValueError("attack_roll must be none, spell, or situational")
    if mechanics.get("saving_throw") not in {
        "none", "str", "dex", "con", "int", "wis", "cha", "situational"
    }:
        raise ValueError("saving_throw must be none, a saving ability, or situational")
    if type(mechanics.get("automatic_hit", False)) is not bool:
        raise ValueError("automatic_hit must be true or false")
    if mechanics.get("automatic_hit") and (mechanics["attack_roll"] != "none" or mechanics["saving_throw"] != "none"):
        raise ValueError("Automatic-hit spells cannot require attack rolls or saves")
    if "damage_type" in mechanics and not isinstance(mechanics["damage_type"], str):
        raise ValueError("damage_type must be a string")
    if data["resolution"] == "effects":
        from effect_handlers import validate_effects
        validate_effects(data.get("effects"))
    elif data.get("effects"):
        raise ValueError("Manual spell cannot declare executable effects")


def validate_ability(data: dict[str, Any]) -> None:
    """Ensure a reusable ability names a supported trigger and effect graph."""
    if data.get("trigger") not in {
        "on_damage", "on_zero_hp", "on_turn_start", "on_turn_end", "on_hit",
        "on_save_failed", "on_save_succeeded", "on_action", "on_reaction",
    }:
        raise ValueError(f"Unknown ability trigger: {data.get('trigger')}")
    if "activation" in data:
        spec = data["activation"]
        if (not isinstance(spec, dict) or spec.get("budget") not in {"action", "bonus_action", "free"}
                or spec.get("target") not in {"self", "creature"}
                or not (spec.get("cost") == "chosen" or type(spec.get("cost")) is int and spec["cost"] > 0)
                or set(spec) - {"budget", "target", "cost", "pool", "class", "min_level", "combat_only"}
                or any(not isinstance(spec[k], str) or not spec[k] for k in ("pool", "class") if k in spec)
                or type(spec.get("min_level", 1)) is not int or not 1 <= spec.get("min_level", 1) <= 20
                or type(spec.get("combat_only", False)) is not bool
                or data["trigger"] != "on_action"):
            raise ValueError("Invalid resource-backed activation")
    from effect_handlers import validate_effects
    validate_effects(data.get("effects"))


def resolve_monster_template(raw: dict[str, Any], root: Path | None = None) -> dict[str, Any]:
    """Merge a catalog template with adventure overrides, preserving names/HP.

    An adventure node can use {"template": "zombie", "name": "Zombie Sailor",
    "hp": 28}. The merge is shallow for top-level stat-block keys; explicit
    lists replace template lists, intentionally avoiding accidental duplication.
    """
    if not isinstance(raw, dict) or "template" not in raw:
        return raw
    entry = load_entry("monsters", raw["template"], root)
    merged = entry["monster"]
    overrides = {key: copy.deepcopy(value) for key, value in raw.items() if key != "template"}
    # Rich templates merge nested dictionaries, preserving other abilities,
    # scores, and senses. Lists are intentionally replaced by overrides.
    if "ruleset" in entry:
        from monster_compendium import MonsterStatBlock
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = {**merged[key], **value}
            else:
                merged[key] = value
        block = MonsterStatBlock.model_validate(merged)
        projected = block.combat_snapshot()
        for key in ("attack_bonus", "damage_dice", "dex_mod"):
            if key in overrides:
                projected[key] = overrides[key]
        return projected
    merged.update(overrides)
    return merged


def validate_catalog(root: Path | None = None) -> dict[str, int]:
    """Validate every JSON catalog entry; return category counts for CI."""
    root = root or CATALOG
    counts: dict[str, int] = {}
    for kind in ("spells", "monsters", "abilities"):
        files = sorted((root / kind).glob("*.json"))
        for path in files:
            load_entry(kind, path.stem, root)
            if kind == "monsters":
                from state_manager import Monster
                entry = load_entry(kind, path.stem, root)
                # Rich bestiary entries must be projected to the legacy combat
                # shape before the old Monster model can validate them.
                if "ruleset" in entry:
                    from monster_compendium import MonsterStatBlock
                    snapshot = MonsterStatBlock.model_validate(entry["monster"]).combat_snapshot()
                    Monster(**snapshot)
                else:
                    Monster(**entry["monster"])
        counts[kind] = len(files)
    return counts
