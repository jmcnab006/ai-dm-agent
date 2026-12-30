"""JSON-native spell schema defaults. No XML parsing, web requests or spell-name rules.

JSON Schema's ``default`` keywords document defaults but do not insert them.
This module applies those declared defaults to catalogs when entries are loaded.
Existing fields, including custom ``mechanics`` and executable ``effects``, are
preserved unchanged. The resulting dictionary is detached from its input.
"""
from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

SPELL_SCHEMA_FILE = Path(__file__).resolve().parent / 'rules' / 'schema' / 'spell.schema.json'


@lru_cache(maxsize=1)
def spell_schema() -> dict[str, Any]:
    """Read the version-controlled JSON contract (offline)."""
    return json.loads(SPELL_SCHEMA_FILE.read_text(encoding='utf-8'))


def _apply_defaults(value: dict[str, Any], specification: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(value)
    for key, field in specification.get('properties', {}).items():
        if key not in result or (isinstance(result[key], str) and not result[key].strip()):
            # Blank values are absent metadata, except for required identity.
            if key not in {'id', 'name', 'level'} and 'default' in field:
                result[key] = copy.deepcopy(field['default'])
        if isinstance(result.get(key), dict) and field.get('type') == 'object':
            result[key] = _apply_defaults(result[key], field)
    return result


def normalize_spell_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Supply optional JSON-schema defaults without changing original data.

    This performs normalization, not schema validation. Existing strict rules
    validation still rejects invalid types and contradictory combat mechanics.
    """
    if not isinstance(entry, dict):
        raise ValueError('Spell entry must be a JSON object')
    result = _apply_defaults(entry, spell_schema())
    # A new cantrip does not expend slots; explicit input takes precedence.
    if 'requires_spell_slot' not in entry and result.get('level') == 0:
        result['requires_spell_slot'] = False
    # Existing catalog's concentration requirement can be structured or
    # derived from the canonical duration wording when absent.
    if 'concentration' not in entry and isinstance(result.get('duration'), str):
        result['concentration'] = 'concentration' in result['duration'].casefold()
    if 'mechanics' not in entry:
        result['mechanics'] = _apply_defaults({}, spell_schema()['properties']['mechanics'])
    return result
