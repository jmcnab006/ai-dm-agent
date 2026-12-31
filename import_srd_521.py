#!/usr/bin/env python3
"""Extract CC-BY-4.0 SRD 5.2.1 PDF spell and monster entries to JSON.

This is a *conservative* source importer. It never invents combat mechanics.
Ambiguous or incomplete entries cause a nonzero exit and remain in a staging
folder; the live catalog is not changed until the entire batch validates.
Requires PyMuPDF: python -m pip install pymupdf
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

SOURCE = 'https://media.dndbeyond.com/compendium-images/srd/5.2/SRD_CC_v5.2.1.pdf'
ATTRIBUTION = ('This work includes material from the System Reference Document 5.2.1 '
               '(“SRD 5.2.1”) by Wizards of the Coast LLC, available at '
               'https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under '
               'the Creative Commons Attribution 4.0 International License, '
               'available at https://creativecommons.org/licenses/by/4.0/legalcode.')
ABILITIES = ('str', 'dex', 'con', 'int', 'wis', 'cha')
STAT = re.compile(r'^(Str|Dex|Con|Int|Wis|Cha)\s+(\d+)\s+[+−-]?\d+', re.I)
ROLL = re.compile(r'(?<!\w)\d+d\d+(?:\s*[+−-]\s*\d+)?', re.I)
CAST = ('Casting Time:', 'Range:', 'Components:', 'Component:', 'Duration:')
META = re.compile(r'^Level\s+([0-9])\s+(\w+)(?:\s+\((.*?)\))?|^(\w+)\s+Cantrip(?:\s+\((.*?)\))?', re.I)
MONSTER_SECTIONS = ('Traits', 'Actions', 'Bonus Actions', 'Reactions', 'Legendary Actions', 'Mythic Actions')
DATA_KEYS = ('AC', 'HP', 'Speed', 'Skills', 'Senses', 'Languages', 'CR', 'Resistances', 'Immunities',
             'Vulnerabilities', 'Gear', 'Initiative', 'Saving Throws')


@dataclass(frozen=True)
class Line:
    text: str
    page: int  # printed SRD page, PDF index + 1 (the cover/title occupies PDF page 1)
    x: float
    y: float
    size: float
    color: int
    bold: bool


def slug(s: str) -> str:
    value = re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')
    if not value or not value[0].isalpha():
        raise ValueError('Invalid catalog name: ' + repr(s))
    return value


def clean(s: str) -> str:
    return re.sub(r'\s+', ' ', s.replace('\u00ad', '').replace('−', '-')).strip()


def paragraphs(lines: list[str]) -> str:
    """Join wrapped PDF lines but preserve section boundaries and paragraphs."""
    out: list[str] = []
    for raw in lines:
        text = clean(raw)
        if not text:
            continue
        if not out:
            out.append(text)
        elif out[-1].endswith('-') and not out[-1].endswith(' -'):
            out[-1] = out[-1][:-1] + text
        elif text.startswith(('Using a Higher-Level Spell Slot.', 'Cantrip Upgrade.', 'At Higher Levels.')):
            out.append(text)
        else:
            out[-1] += ' ' + text
    return '\n\n'.join(out)


def page_lines(doc, start: int, stop: int) -> list[Line]:
    """Read visual columns individually; row-wise PDF extraction scrambles them."""
    all_lines: list[Line] = []
    for page_idx in range(start, min(stop, len(doc))):
        page = doc[page_idx]
        bound = page.rect
        # Clip excludes folio and running page footer; keep title at top.
        margins = (35, 30, 25, 32)
        mid = bound.width / 2
        for left, right in ((margins[0], mid - 4), (mid + 4, bound.width - margins[2])):
            clip = page.rect.__class__(left, margins[1], right, bound.height - margins[3])
            tree = page.get_text('dict', clip=clip, flags=0)
            extracted = []
            for block in tree.get('blocks', []):
                if 'lines' not in block:
                    continue
                for line in block['lines']:
                    spans = [s for s in line['spans'] if clean(s.get('text', ''))]
                    if not spans:
                        continue
                    raw = ''.join(s['text'] for s in spans)
                    value = clean(raw)
                    if not value or value.startswith(('System Reference Document 5.2.1',)):
                        continue
                    primary = max(spans, key=lambda s: len(s['text']))
                    font = primary.get('font', '')
                    extracted.append(Line(value, page_idx + 1, min(s['bbox'][0] for s in spans),
                                          min(s['bbox'][1] for s in spans),
                                          float(primary['size']), int(primary.get('color', 0)),
                                          'bold' in font.lower()))
            ordered = sorted(extracted, key=lambda l: (round(l.y, 1), l.x))
            # Grid cells in SRD monster stat blocks may be separate PDF text
            # objects even when they share a visual row. Recombine horizontal
            # peers so STR / score / modifier / save can be parsed together.
            grouped: list[Line] = []
            for part in ordered:
                if grouped and part.page == grouped[-1].page and abs(part.y - grouped[-1].y) < 1.8:
                    prior = grouped[-1]
                    grouped[-1] = Line(prior.text + ' ' + part.text, prior.page,
                                       prior.x, prior.y, max(prior.size, part.size),
                                       prior.color, prior.bold or part.bold)
                else:
                    grouped.append(part)
            all_lines.extend(grouped)
    return all_lines


def is_red(line: Line) -> bool:
    """SRD entry headings use a saturated red; body copy is black/gray."""
    r, g, b = (line.color >> 16) & 255, (line.color >> 8) & 255, line.color & 255
    return r > 80 and r > g * 1.18 and r > b * 1.18


def spell_heading(lines: list[Line], i: int) -> bool:
    s = lines[i].text
    if not is_red(lines[i]) or not re.fullmatch(r'[\w\'’–\- ,()/]+', s):
        return False
    if s in {'Spell Descriptions', 'Spells', 'Using a Higher-Level Spell Slot'}:
        return False
    following = [l.text for l in lines[i + 1:i + 5]]
    return any(META.match(t) for t in following) and any(t.startswith('Casting Time:') for t in lines_text(lines[i+1:i+9]))


def lines_text(items: list[Line]) -> list[str]:
    return [l.text for l in items]


def split_spell_blocks(lines: list[Line]):
    indices = [i for i in range(len(lines)) if spell_heading(lines, i)]
    for n, at in enumerate(indices):
        end = indices[n + 1] if n + 1 < len(indices) else len(lines)
        yield lines[at:end]


def parse_spell(block: list[Line]) -> dict:
    name = block[0].text
    meta = next((META.match(l.text) for l in block[1:5] if META.match(l.text)), None)
    if meta is None:
        raise ValueError(f'{name}: missing spell level')
    if meta.group(1) is not None:
        level, school, classes = int(meta.group(1)), meta.group(2), meta.group(3)
    else:
        level, school, classes = 0, meta.group(4), meta.group(5)
    fields = {}
    description = []
    current = None
    started = False
    for line in block[1:]:
        t = line.text
        if META.match(t) and not started:
            continue
        key = next((k for k in CAST if t.startswith(k)), None)
        if key:
            current = key[:-1].lower().replace(' ', '_')
            fields[current] = t[len(key):].strip()
            started = True
        elif started:
            if current and not description and (t.startswith('(') or
                          (fields.get(current, '').endswith(',') and current == 'components')):
                fields[current] += ' ' + t
            else:
                description.append(t)
                current = None
    if len(fields) != 4 or not description:
        raise ValueError(f'{name}: incomplete spell metadata {list(fields)}')
    desc = paragraphs(description)
    components = fields.get('components', fields.get('component', ''))
    mat = re.search(r'\bM\s*\((.*)\)', components)
    range_ft = re.search(r'(?<!\d)(\d+)\s*(?:feet|foot|ft\.)', fields['range'], re.I)
    save = re.findall(r'(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\s+saving throw', desc, re.I)
    save_map = {'strength':'str','dexterity':'dex','constitution':'con',
                'intelligence':'int','wisdom':'wis','charisma':'cha'}
    ability = save_map[save[0].lower()] if len(set(x.lower() for x in save)) == 1 else ('situational' if save else 'none')
    atk = 'spell' if 'spell attack' in desc.lower() else ('situational' if 'attack roll' in desc.lower() else 'none')
    higher = re.search(r'(Using a Higher-Level Spell Slot\.|At Higher Levels\.|Cantrip Upgrade\.)(.*)', desc, re.S)
    entry = {
        'schema_version': 1, 'id': slug(name), 'name': name,
        'ruleset': 'srd_5_2_1', 'level': level, 'school': school,
        'classes': [s.strip() for s in (classes or '').split(',') if s.strip()],
        'ritual': 'ritual' in fields['casting_time'].lower(),
        'casting_time': fields['casting_time'], 'range': fields['range'],
        'components': components,
        'component_details': {'verbal': bool(re.search(r'\bV\b', components)),
                              'somatic': bool(re.search(r'\bS\b', components)),
                              'material': bool(re.search(r'\bM\b', components)),
                              'material_text': mat.group(1) if mat else ''},
        'duration': fields['duration'],
        'concentration': 'concentration' in fields['duration'].lower(),
        'description': desc, 'higher_levels': higher.group(0) if higher else '',
        'rolls': [clean(r) for r in ROLL.findall(desc)],
        'resolution': 'manual', 'effects': [],
        'mechanics': {'attack_roll': atk, 'saving_throw': ability, 'automatic_hit': False},
        'tags': ['requires_rules_review'],
        'source': {'ruleset': 'srd_5_2_1', 'book': 'System Reference Document 5.2.1',
                   'page': block[0].page, 'url': SOURCE, 'license': 'CC-BY-4.0'}
    }
    return entry


def monster_heading(lines: list[Line], i: int) -> bool:
    """Identify red monster title with a repeated gray-band stat-block name."""
    line = lines[i]
    if not is_red(line) or line.text in MONSTER_SECTIONS or line.text in {'Monsters A–Z','Animals'}:
        return False
    # The grey-band statblock heading is followed immediately by size/type.
    # Unlike the chapter heading, it is the actual beginning of a statblock.
    return (i + 1 < len(lines) and
            re.match(r'^(Tiny|Small|Medium|Large|Huge|Gargantuan)\s', lines[i+1].text) is not None and
            any(s.text.startswith('AC ') for s in lines[i+1:i+9]) and
            any(s.text.startswith('HP ') for s in lines[i+1:i+11]))


def split_monster_blocks(lines: list[Line]):
    starts = [i for i in range(len(lines)) if monster_heading(lines, i)]
    for n, at in enumerate(starts):
        yield lines[at:starts[n+1] if n+1 < len(starts) else len(lines)]


def extract_ac(block: list[Line]) -> int:
    for t in lines_text(block):
        m = re.match(r'AC\s+(\d+)', t)
        if m:
            return int(m.group(1))
    raise ValueError('missing AC')


def named_features(lines: list[str]) -> list[dict]:
    """Reconstruct wrapped named abilities without inventing effect mechanics."""
    result: list[dict] = []
    for raw in lines:
        t = clean(raw)
        # Feature names end in a period; body prose wraps across PDF lines.
        m = re.match(r"^([A-Z][A-Za-z0-9’'(),/– -]{1,75})\.\s*(.*)$", t)
        is_title = bool(m and len(m.group(1).split()) <= 12 and
                        not m.group(1).startswith(('If ', 'When ', 'The ', 'While ', 'Until ')))
        if is_title:
            result.append({'name': m.group(1), 'description': m.group(2),
                           'resolution': 'manual'})
        elif result:
            prior = result[-1]['description']
            result[-1]['description'] = ((prior[:-1] + t) if prior.endswith('-')
                                         else (prior + ' ' + t).strip())
    return result


def parse_monster(block: list[Line], document=None) -> dict:
    name = block[0].text
    text = lines_text(block)
    type_line = next((t for t in text[1:8] if re.match(r'^(Tiny|Small|Medium|Large|Huge|Gargantuan)\s', t)), '')
    mtype = re.match(r'^(Tiny|Small|Medium|Large|Huge|Gargantuan)\s+([^,]+)(?:,\s*(.*))?', type_line)
    if not mtype:
        raise ValueError(f'{name}: missing size/type')
    hp_line = next((t for t in text if t.startswith('HP ')), '')
    hp_match = re.search(r'^HP\s+(\d+)\s*\(([^)]+)\)', hp_line)
    if not hp_match:
        raise ValueError(f'{name}: missing HP/dice')
    cr_line = next((t for t in text if re.match(r'^CR\s', t)), '')
    cr_match = re.search(r'CR\s+(\d+(?:/\d+)?)', cr_line)
    if not cr_match:
        raise ValueError(f'{name}: missing CR')
    scores = {}
    saves = {}
    # The PDF places score/mod/save cells across three narrow columns. Read
    # their geometric cell positions instead of flattened text order.
    if document is not None:
        grid_rows = (
            (next((line for line in block if re.match(r'^Str\s*\d+', line.text)), None), ('str','dex','con')),
            (next((line for line in block if re.match(r'^Int\s*\d+', line.text)), None), ('int','wis','cha')),
        )
        for row, keys in grid_rows:
            if row is None:
                continue
            page = document[row.page - 1]
            xleft, y = row.x, row.y
            raw = page.get_text('dict', flags=0)
            cells = [[], [], []]
            for container in raw['blocks']:
                for line in container.get('lines', []):
                    for span in line['spans']:
                        if abs(span['bbox'][1] - y) > 4.0:
                            continue
                        x = span['bbox'][0]
                        bin_index = int((x - xleft) // 77.0)
                        if 0 <= bin_index <= 2:
                            cells[bin_index].append((x, span['text']))
            for key, cell in zip(keys, cells):
                txt = clean(''.join(t for _, t in sorted(cell)))
                # Save is the last signed modifier on each stat cell.
                values = re.findall(r'[+−-]\d+', txt)
                score = re.search(r'\b(\d+)\b', txt)
                if score and values:
                    scores[key] = int(score.group(1))
                    saves[key] = int(values[-1].replace('−','-'))
    if document is None:
        ability_pattern = re.compile(r'\b(Str|Dex|Con|Int|Wis|Cha)\s+(\d+)\s*([+−-]\d+)\s*([+−-]\d+)', re.I)
        for t in text:
            for match in ability_pattern.finditer(t):
                key = match.group(1).lower()
                scores[key] = int(match.group(2))
                saves[key] = int(match.group(4).replace('−','-'))
    if set(scores) != set(ABILITIES):
        raise ValueError(f'{name}: incomplete ability-score grid {sorted(scores)}')
    # SRD displays total SAVE scores for all six; values are explicitly populated.
    speed_line = next((t for t in text if t.startswith('Speed ')), '')
    speeds = {}
    for mode, num in re.findall(r'(Speed\s+|Swim\s+|Fly\s+|Burrow\s+|Climb\s+)(\d+)\s*ft', speed_line, re.I):
        speeds[{'speed':'walk'}.get(mode.strip().lower(), mode.strip().lower())] = int(num)
    skills_line = next((t for t in text if t.startswith('Skills ')), '')
    skills = {k.strip().lower().replace(' ', '_'): int(v) for k,v in
              re.findall(r'([A-Za-z][A-Za-z ]+?)\s+([+−-]\d+)(?=,|$)', skills_line.removeprefix('Skills ').replace('−','-'))}
    initiative = re.search(r'Initiative\s+([+−-]\d+)', ' '.join(text[:14]))
    initiative_bonus = int(initiative.group(1).replace('−','-')) if initiative else None
    lang = next((t[10:].strip() for t in text if t.startswith('Languages ')), '')
    sense_line = next((t[7:].strip() for t in text if t.startswith('Senses ')), '')
    senses = {}
    for s,dist in re.findall(r'(Darkvision|Blindsight|Tremorsense|Truesight)\s+(\d+)\s*ft', sense_line, re.I):
        senses[s.lower()] = {'range_ft': int(dist)}
    perception = re.search(r'Passive Perception\s+(\d+)', sense_line)
    damage_resist = next((t[12:].strip() for t in text if t.startswith('Resistances ')), '')
    immunities = next((t[11:].strip() for t in text if t.startswith('Immunities ')), '')
    vulnerabilities = next((t[16:].strip() for t in text if t.startswith('Vulnerabilities ')), '')
    sections = {s: [] for s in MONSTER_SECTIONS}
    current = 'Traits'
    title_seen = 0
    for t in text:
        if t in MONSTER_SECTIONS:
            current = t
            title_seen = 1
            continue
        if title_seen and t:
            sections[current].append(t)
    # Reassemble wrapped action paragraphs before parsing; PDF lines often put
    # a Hit: clause on the line *after* the Melee Attack Roll clause.
    attacks, actions = [], []
    action_blocks = []
    for t in sections['Actions']:
        if re.match(r'^[A-Z][\w’\' -]{1,70}\.\s+', t):
            action_blocks.append(t)
        elif action_blocks:
            action_blocks[-1] += ' ' + t
    for t in action_blocks:
        m = re.match(r'^([A-Z][\w’\' -]+)\.\s+(.*)', t)
        if not m:
            continue
        attack = re.search(r'(Melee|Ranged) Attack Roll:\s*([+−-]\d+)', t, re.I)
        dice = re.search(r'Hit:\s*\d+\s*\((\d+d\d+\s*[+−-]?\s*\d*)\)\s*(\w+) damage', t, re.I)
        action = {'name': m.group(1), 'text': m.group(2), 'resolution': 'manual'}
        actions.append(action)
        if attack and dice and not re.search(r'\bplus\s+\d+\s*\(', t, re.I):
            # Only install a combat attack with a complete, verified damage
            # expression. Unsupported actions remain narrative/manual.
            entry = {'id': slug(m.group(1)), 'name': m.group(1), 'kind': attack.group(1).lower(),
                     'attack_bonus': int(attack.group(2).replace('−','-')), 'description': m.group(2),
                     'damage': [{'dice': re.sub(r'\s+', '', dice.group(1)),
                                 'damage_type': dice.group(2).lower()}]}
            reach = re.search(r'reach\s+(\d+)\s*ft', t, re.I)
            if reach:
                entry['reach_ft'] = int(reach.group(1))
            attacks.append(entry)
    def split_items(s):
        return [clean(v).lower() for v in s.split(',') if clean(v)]
    # The SRD combines damage and condition immunities after a semicolon.
    # Do not misclassify condition names as damage types.
    damage_immunity_text, _, condition_immunity_text = immunities.partition(';')
    monster = {
        'name': name, 'size': mtype.group(1), 'creature_type': mtype.group(2),
        'alignment': mtype.group(3) or 'Unaligned',
        'ac': extract_ac(block), 'hp': int(hp_match.group(1)), 'hit_dice': clean(hp_match.group(2)),
        'ability_scores': scores, 'saving_throws': saves, 'skills': skills,
        'initiative_bonus': initiative_bonus, 'speed': speeds,
        'speed_description': speed_line.removeprefix('Speed ').strip(),
        'senses': senses, 'passive_perception': int(perception.group(1)) if perception else None,
        'languages': [clean(v) for v in lang.split(',') if clean(v) and clean(v).lower() != 'none'], 'cr': cr_match.group(1),
        'proficiency_bonus': int(p.group(1)) if (p := re.search(r'PB\s*([+−-]\d+)', cr_line)) else None,
        'damage_resistances': split_items(damage_resist), 'damage_immunities': split_items(damage_immunity_text),
        'damage_vulnerabilities': split_items(vulnerabilities),
        'condition_immunities': split_items(condition_immunity_text), 'attacks': attacks, 'actions': actions,
        'notable_traits': named_features(sections['Traits']),
        'bonus_actions': [{'text': x} for x in sections['Bonus Actions']],
        'reactions': [{'text': x} for x in sections['Reactions']],
        'legendary_actions': [{'text': x} for x in sections['Legendary Actions']],
        'stat_block_text': paragraphs(text),
    }
    # Preserve unparsed source fields instead of pretending they were modeled.
    return {'schema_version':1, 'id':slug(name), 'name':name, 'ruleset':'srd_5_2_1',
            'source': f'System Reference Document 5.2.1, p. {block[0].page}', 'license':'CC BY 4.0',
            'provenance': {'ruleset':'srd_5_2_1', 'book':'System Reference Document 5.2.1',
                           'page':block[0].page,'url':SOURCE,'license':'CC-BY-4.0'}, 'monster':monster}


def reconcile(new: dict, existing: dict | None, kind: str) -> dict:
    """Existing executable effects remain curated; never infer them from prose."""
    if not existing:
        return new
    merged = copy.deepcopy(new)
    if kind == 'spells':
        for key in ('resolution', 'effects', 'mechanics', 'upcast', 'targeting', 'notes', 'requirements'):
            if key in existing:
                merged[key] = copy.deepcopy(existing[key])
    elif kind == 'monsters':
        # Keep explicit combat features curated by hand while refreshing SRD text/stats.
        for key in ('abilities',):
            if key in existing.get('monster', {}):
                merged['monster'][key] = copy.deepcopy(existing['monster'][key])
    merged['tags'] = sorted(set(merged.get('tags', [])) | {'requires_rules_review'}) if kind == 'spells' else merged.get('tags', [])
    return merged


def build(pdf: Path, root: Path, staging: Path, *, min_spells: int = 339,
          min_monsters: int = 330) -> dict:
    """Strict atomic importer; no partial updates when extraction is uncertain."""
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError('PyMuPDF is required: python -m pip install pymupdf') from exc
    document = pymupdf.open(pdf)
    if len(document) < 340 or 'System Reference Document 5.2.1' not in document[0].get_text():
        raise ValueError('Input is not the complete SRD 5.2.1 PDF (expected 364 pages)')
    # PDF page index is 0 based; printed page numbers are one greater.
    spell_lines = page_lines(document, 105, 175)
    monster_lines = page_lines(document, 257, len(document))
    items = {'spells': {}, 'monsters': {}}
    failures = []
    for kind, blocks, fn in (
        ('spells', split_spell_blocks(spell_lines), parse_spell),
        ('monsters', split_monster_blocks(monster_lines), parse_monster),
    ):
        for block in blocks:
            try:
                record = fn(block, document) if kind == 'monsters' else fn(block)
                key = record['id']
                if key in items[kind]:
                    raise ValueError(f'Duplicate ID {key}')
                items[kind][key] = record
            except (ValueError, TypeError) as exc:
                failures.append(f'{kind}, page {block[0].page}, {block[0].text}: {exc}')
    report = {'source': SOURCE, 'pages': len(document), 'counts': {k: len(v) for k,v in items.items()},
              'minimums': {'spells': min_spells, 'monsters': min_monsters}, 'issues': failures,
              'status': 'blocked'}
    if len(items['spells']) < min_spells or len(items['monsters']) < min_monsters:
        report['issues'].append('Coverage below expected minimum; no catalog changes applied')
    # Stage every item; never overwrite live catalog while validating.
    if staging.resolve() == root.resolve() or root.resolve() in staging.resolve().parents:
        raise ValueError('Staging must be separate from the live catalog')
    staging.mkdir(parents=True, exist_ok=True)
    # Discard previous staging output, not unrelated user files.
    for kind in ('spells', 'monsters', 'abilities'):
        if (staging / kind).exists():
            shutil.rmtree(staging / kind)
    (staging / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    if report['issues']:
        return report
    from rules_catalog import validate_catalog
    for kind, entries in items.items():
        (staging / kind).mkdir(exist_ok=True)
        for key, entry in entries.items():
            path = root / kind / (key + '.json')
            old = json.loads(path.read_text()) if path.exists() else None
            merged = reconcile(entry, old, kind)
            (staging / kind / (key + '.json')).write_text(json.dumps(merged, indent=2, ensure_ascii=False) + '\n')
    # Include existing catalog entries not found in the PDF during stage validation.
    for kind in ('spells', 'monsters', 'abilities'):
        (staging / kind).mkdir(exist_ok=True)
        for path in (root / kind).glob('*.json'):
            if not (staging / kind / path.name).exists():
                shutil.copy2(path, staging / kind / path.name)
    try:
        report['validated_counts'] = validate_catalog(staging)
    except Exception as exc:
        report['issues'].append(f'Catalog validation failed: {exc}')
        (staging / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        return report
    report['status'] = 'ready'
    (staging / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def install(staging: Path, root: Path) -> None:
    if json.loads((staging / 'report.json').read_text())['status'] != 'ready':
        raise ValueError('Import not ready; inspect report.json before retrying')
    # Existing catalog is preserved on disk until all staged files validate.
    for kind in ('spells', 'monsters'):
        (root / kind).mkdir(parents=True, exist_ok=True)
        for path in (staging / kind).glob('*.json'):
            shutil.copy2(path, root / kind / path.name)
    (root / 'SRD_5_2_1_ATTRIBUTION.txt').write_text(ATTRIBUTION + '\n')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path, help='Exact downloaded SRD_CC_v5.2.1.pdf')
    parser.add_argument('--root', type=Path, default=Path(__file__).parent / 'rules' / 'srd_5_2_1')
    parser.add_argument('--staging', type=Path, default=Path('srd_521_staging'))
    parser.add_argument('--install', action='store_true', help='Install only if all validations pass')
    parser.add_argument('--min-spells', type=int, default=339)
    parser.add_argument('--min-monsters', type=int, default=330)
    args = parser.parse_args(argv)
    report = build(args.pdf, args.root, args.staging,
                   min_spells=args.min_spells, min_monsters=args.min_monsters)
    print(json.dumps(report, indent=2))
    if report['status'] != 'ready':
        return 1
    if args.install:
        install(args.staging, args.root)
        print('Installed validated SRD catalogs')
    return 0


if __name__ == '__main__':
    sys.exit(main())
