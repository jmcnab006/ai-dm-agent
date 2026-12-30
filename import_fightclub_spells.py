#!/usr/bin/env python3
"""Convert an authorized Fight Club 5e spell XML export into canonical JSON.

This is an offline *development tool*, not a game runtime dependency. It does
not scrape/download sources or merge 2014 content into the 2024 SRD catalog.
You are responsible for ensuring you have rights to the input and output.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from rules_catalog import validate_spell
from spell_schema import normalize_spell_entry

SCHOOL_CODES = {
    'A': 'Abjuration', 'C': 'Conjuration', 'D': 'Divination',
    'EN': 'Enchantment', 'EV': 'Evocation', 'I': 'Illusion',
    'N': 'Necromancy', 'T': 'Transmutation',
}

SAVES = {'strength': 'str', 'dexterity': 'dex', 'constitution': 'con',
         'intelligence': 'int', 'wisdom': 'wis', 'charisma': 'cha'}
SAVING_THROW = re.compile(
    r'\b(' + '|'.join(SAVES) + r')\s+saving\s+throw\b', re.I
)
SPELL_ATTACK = re.compile(r'\b(?:melee|ranged)\s+spell\s+attack\b|\bspell\s+attack\s+roll\b', re.I)
SOURCE_PAGE = re.compile(r'\bSource:\s*([^\n]*?)\s+p\.\s*(\d+)\b', re.I)
MATERIALS = re.compile(r'\bM\s*\((.*)\)', re.I | re.S)
SAFE_ID = re.compile(r'[^a-z0-9]+')


def tag_text(element: ET.Element, tag: str) -> str:
    """Return text for a simple tag; empty for omitted/blank elements."""
    return (element.findtext(tag) or '').strip()


def text_sections(text: str) -> tuple[str, str]:
    """Keep entire source text intact; expose higher-level section separately."""
    match = re.search(r'(?im)^\s*At Higher Levels:\s*', text)
    return text, text[match.end():].strip() if match else ''


def spell_identifier(name: str) -> str:
    """Make stable safe IDs without Python spell-specific exceptions."""
    import unicodedata
    unaccented = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii')
    return SAFE_ID.sub('_', unaccented.lower()).strip('_')


def parse_components(raw: str) -> dict:
    labels = [p.strip().upper() for p in raw.split(',')]
    material = MATERIALS.search(raw)
    return {
        'verbal': 'V' in labels,
        'somatic': 'S' in labels,
        'material': any(p == 'M' or p.startswith('M (') for p in labels),
        'material_text': material.group(1).strip() if material else '',
        # No safe general rule derives price or consumption from arbitrary
        # prose. Preserve material_text for a later curation pass.
        'material_cost_gp': None,
        'material_consumed': False,
    }


def inferred_requirements(text: str) -> tuple[str, str, list[str]]:
    """Extract only explicit wording, never assume omitted rolls mean 'none'.

    'situational' is an *unknown/unreviewed* value until curated.  Multiple
    save abilities and variant casting rules cannot be represented with the
    single ability slot; keep them for manual resolution instead.
    """
    attacks = 'spell' if SPELL_ATTACK.search(text) else 'situational'
    matches = set(SAVES[m.group(1).lower()] for m in SAVING_THROW.finditer(text))
    saves = next(iter(matches)) if len(matches) == 1 else 'situational'
    tags = ['requires_rules_review']
    if len(matches) > 1:
        tags.append('multiple_save_types')
    return attacks, saves, tags


def convert_spell(element: ET.Element, *, source_url: str = '') -> dict:
    """Convert one <spell> without losing repeated <roll> entries."""
    name = tag_text(element, 'name')
    if not name:
        raise ValueError('Encountered a spell without a name')
    try:
        level = int(tag_text(element, 'level'))
    except ValueError as exc:
        raise ValueError(f'{name}: invalid spell level') from exc
    if not 0 <= level <= 9:
        raise ValueError(f'{name}: invalid spell level {level}')

    body, higher_levels = text_sections(tag_text(element, 'text'))
    roll_texts = [(node.text or '').strip() for node in element.findall('roll')]
    roll_texts = [value for value in roll_texts if value]
    attack_roll, saving_throw, tags = inferred_requirements(body)
    school_code = tag_text(element, 'school')
    source_match = SOURCE_PAGE.search(body)
    raw_components = tag_text(element, 'components')

    entry = {
        'schema_version': 1,
        'id': spell_identifier(name),
        'name': name,
        'level': level,
        'school': SCHOOL_CODES.get(school_code.upper(), school_code),
        'classes': [part.strip() for part in tag_text(element, 'classes').split(',') if part.strip()],
        'ritual': tag_text(element, 'ritual').casefold() in {'yes', 'true', '1'},
        'casting_time': tag_text(element, 'time'),
        'range': tag_text(element, 'range'),
        'components': raw_components,
        'component_details': parse_components(raw_components),
        'duration': tag_text(element, 'duration'),
        'concentration': 'concentration' in tag_text(element, 'duration').casefold(),
        'description': body,
        'higher_levels': higher_levels,
        'rolls': roll_texts,
        'tags': tags,
        # The source XML is reference material, not a verified executable
        # combat spec. Do not guess damage, saves-on-success, or auto-hit.
        'resolution': 'manual',
        'mechanics': {
            'attack_roll': attack_roll,
            'saving_throw': saving_throw,
            'automatic_hit': False,
            'notes': 'Imported metadata; verify spell requirements before automated combat.',
        },
        'source': {
            'ruleset': 'phb_2014',
            'book': source_match.group(1).strip() if source_match else "Player's Handbook (2014)",
            'page': int(source_match.group(2)) if source_match else None,
            'citation': source_match.group(0) if source_match else '',
            'url': source_url,
            'origin': 'fightclub_xml',
            'license': '',
        },
    }
    return normalize_spell_entry(entry)


def read_spells(xml_file: Path, source_url: str = '') -> list[dict]:
    """Parse a local XML file, rejecting collisions rather than overwriting."""
    root = ET.parse(xml_file).getroot()
    if root.tag != 'compendium':
        raise ValueError('Expected a Fight Club <compendium> root')
    result = []
    ids: set[str] = set()
    for element in root.findall('spell'):
        entry = convert_spell(element, source_url=source_url)
        validate_spell(entry)
        if not entry['id'] or entry['id'] in ids:
            raise ValueError(f"Duplicate or empty spell ID: {entry['id']!r}")
        ids.add(entry['id'])
        result.append(entry)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('xml_file', type=Path, help='Locally obtained Fight Club spell XML file')
    parser.add_argument('--output', type=Path,
                        default=Path('rules/phb_2014/spells'),
                        help='Separate 2014 JSON catalog (default: rules/phb_2014/spells)')
    parser.add_argument('--source-url', default='', help='Optional attribution URL')
    parser.add_argument('--dry-run', action='store_true', help='Validate and count without writing files')
    parser.add_argument('--overwrite', action='store_true', help='Explicitly replace existing imported JSON')
    args = parser.parse_args(argv)
    spells = read_spells(args.xml_file, args.source_url)
    print(f'Validated {len(spells)} spell records from {args.xml_file}')
    if args.dry_run:
        return 0
    args.output.mkdir(parents=True, exist_ok=True)
    existing = [args.output / (spell['id'] + '.json') for spell in spells]
    if not args.overwrite and any(path.exists() for path in existing):
        raise FileExistsError('Existing files detected; use --overwrite to replace imported entries')
    for spell, path in zip(spells, existing):
        path.write_text(json.dumps(spell, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'Wrote {len(spells)} JSON spells to {args.output}')
    print('All imported spell effects are manual until curated; do not assume complete combat automation.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
