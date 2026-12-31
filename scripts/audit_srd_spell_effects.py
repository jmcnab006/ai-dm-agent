"""Rebuild a conservative, non-authoritative triage list for SRD spell automation.

This report classifies *engineering work*, not the spells' official mechanics.
The classification is heuristic: inspect each source description before adding
executable effects. No catalog files are modified by this script.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPELLS = ROOT / 'rules/srd_5_2_1/spells'
OUTPUT = ROOT / 'reports/spell_effect_coverage.md'

RECOMMENDATIONS = {
    'resource_and_casting': 'Add safe spell-slot/upcast scaling, caster ability modifiers, components, and resource validation before converting healing/variable-cost spells.',
    'sustained_or_delayed': 'Add persistent timed effects, concentration-linked expiry, recurring saves, start/end-turn triggers, and delayed damage.',
    'summons_and_creations': 'Add typed summoned entities, terrain/object state, creation and equipment lifecycle; avoid inventing creature attacks.',
    'targeting_and_multiattack': 'Add per-projectile attacks and damage, variable target/allocation rules, geometry, and explicit DM-confirmed targeting.',
    'conditions_and_reactions': 'Add event-driven status expiry, trigger-aware conditions, choice selection, and reaction timing.',
    'narrative_or_world': 'Keep as DM-adjudicated until a discovery, travel, world-state, or social-interaction model exists.',
    'other_manual': 'Requires review of the source spell text to decide whether an effect graph can faithfully represent every relevant rule.',
}

def classify(entry):
    name = entry['id']; description = entry.get('description','').casefold()
    mechanics = entry.get('mechanics',{})
    if re.search(r'\b(summon|conjure|create|animate|transform|teleport|plane shift|resurrect)\b', name.replace('_',' ')) or re.search(r'you (?:summon|conjure|create) (?:a|an) (?:creature|spirit)', description):
        return 'summons_and_creations'
    if any(s in name for s in ('scorching_ray','eldritch_blast','magic_missile','ice_knife','chromatic_orb','meteor_swarm','prismatic_spray','arcane_sword')):
        return 'targeting_and_multiattack'
    if re.search(r'\b(?:each turn|at the (?:start|end) of (?:each|its|your|the) (?:turn|turns)|until the spell ends|on (?:a|your) later turn|whenever a creature|repeat(?:s)? the sav(?:e|ing throw))\b',description):
        return 'sustained_or_delayed'
    if any(s in name for s in ('heal','cure_wounds','restoration','resurrection')) or 'spellcasting ability modifier' in description:
        return 'resource_and_casting'
    if mechanics.get('attack_roll')=='spell' and any(s in description for s in ('next attack', 'can’t regain', 'speed is reduced', 'opportunity attack', 'poisoned condition')):
        return 'conditions_and_reactions'
    if mechanics.get('saving_throw') not in ('none',None) or 'condition' in description:
        return 'conditions_and_reactions'
    if mechanics.get('attack_roll')=='spell':
        return 'targeting_and_multiattack'
    return 'narrative_or_world'

def generate():
    groups=defaultdict(list); entries=[]
    for file in sorted(SPELLS.glob('*.json')):
        entry=json.loads(file.read_text(encoding='utf8')); entries.append(entry)
        if entry['resolution']=='manual': groups[classify(entry)].append(entry['name'])
    lines=['# SRD 5.2.1 spell automation coverage', '',
      'This is an **engineering triage**, not an official SRD classification. A spell can need more than one subsystem. '
      'Read the full source text before promoting a spell from `manual` to `effects`.', '',
      f"Catalog total: **{len(entries)}**. Executable: **{sum(e['resolution']=='effects' for e in entries)}**. Manual: **{sum(e['resolution']=='manual' for e in entries)}**.", '',
      '## Executable spell names', '',
      ', '.join(sorted(e['name'] for e in entries if e['resolution']=='effects')), '',
      '## Remaining manual spells and suggested next capabilities', '']
    for key,desc in RECOMMENDATIONS.items():
        names=sorted(groups[key]);lines.extend([f'### {key.replace("_"," ").title()} ({len(names)})','',desc,'',', '.join(names) if names else '(none)',''])
    lines.extend(['## Safety and scope', '',
      '- An `effects` graph describes the implemented mechanical subset; room geometry and legal targets remain DM-controlled.',
      '- Upcast slot scaling, ability modifier bonuses, concentration and recurring/delayed effects are not yet generalized.',
      '- Do not convert multi-ray or multi-type damage spells to single-target/single-roll graphs: that changes outcomes.',
      '- Treat `manual` as a required adjudication path, not as an error or invented automatic success.', ''])
    OUTPUT.write_text('\n'.join(lines),encoding='utf8');print(OUTPUT, {k:len(v) for k,v in groups.items()})
if __name__=='__main__': generate()
