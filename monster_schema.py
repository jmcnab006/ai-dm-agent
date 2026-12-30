"""Canonical JSON-only monster schema and non-mutating default normalization.

JSON Schema `default` is an annotation, so explicitly materialize defaults at
catalog load time. No XML dependency, web lookup, or monster-name exceptions.
"""
from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

MONSTER_SCHEMA_FILE = Path(__file__).resolve().parent / "rules/schema/monster.schema.json"


@lru_cache(maxsize=1)
def monster_schema() -> dict[str, Any]:
    """Load the offline, versioned monster JSON Schema."""
    return json.loads(MONSTER_SCHEMA_FILE.read_text(encoding="utf-8"))


def _defaults(value: dict[str, Any], specification: dict[str, Any]) -> dict[str, Any]:
    """Apply declared defaults recursively without altering source records.

    An empty string is *not* treated as missing information unless it belongs
    to an optional descriptive field: identity and other explicit input remain
    unchanged. Lists are preserved as-is. Unknown keys are not removed.
    """
    result = copy.deepcopy(value)
    for key, rule in specification.get("properties", {}).items():
        if key not in result and "default" in rule:
            result[key] = copy.deepcopy(rule["default"])
        if rule.get("type") == "object" and isinstance(result.get(key), dict):
            result[key] = _defaults(result[key], rule)
    return result


def normalize_monster_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Return a complete JSON monster entry without mutating the original.

    Missing save bonuses are deliberately NOT populated with zero: the combat
    model derives them from ability scores. Missing passive perception and
    initiative remain null for the same reason. Defaults are not evidence of
    factual monster traits, and executable effects still require validation.
    """
    if not isinstance(entry, dict) or not isinstance(entry.get("monster"), dict):
        raise ValueError("Monster entry must contain a monster JSON object")
    result = _defaults(entry, monster_schema())
    return result
