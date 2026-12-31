"""Rebuild a complete, source-grounded spell effect contract inventory.

This reports executable coverage, not complete rules fidelity. Only the
catalog's declared resolution, operations and metadata determine status.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPELLS = ROOT / 'rules/srd_5_2_1/spells'
REPORT = ROOT / 'reports/spell_effect_contracts.md'


def generate():
    entries = [json.loads(path.read_text(encoding='utf-8')) for path in sorted(SPELLS.glob('*.json'))]
    counts = Counter(entry['resolution'] for entry in entries)
    rows = [
        '# Spell Effect Contract Audit — SRD 5.2.1', '',
        'This file inventories **all** catalog entries. `effects` means an executable graph is registered, **not** that every special case of the spell is automatic. The full description remains authoritative. DM confirmation is required for distance, sight, geometry, material resources, unusual targets and unsupported mechanics.', '',
        f'Catalog: **{len(entries)} spells** · Effects: **{counts["effects"]}** · Manual: **{counts["manual"]}**.', '',
        '## Current mechanical coverage', '',
        'Shared `catalog_action`: direct damage, healing, temporary HP, status changes, persistent modifiers, concentration links, projectile allocation, area/multi-type damage, chaining, delayed damage, and predeclared spell reaction preflight. NPC/world effects and unsupported complex wording can remain manual.', '',
        '## Full catalog', '',
        '| Spell ID | Level | Catalog | Concentration | Duration | Effect operations |',
        '|---|---:|---|---|---|---|',
    ]
    for entry in entries:
        ops = ', '.join(str(item['op']) for item in entry.get('effects', [])) or '—'
        duration = entry.get('duration','').replace('|','/').replace('\n',' ')
        rows.append(f'| `{entry["id"]}` | {entry["level"]} | {entry["resolution"]} | {"yes" if entry.get("concentration") else "no"} | {duration} | `{ops}` |')
    rows += ['', '## Follow-up policy', '',
             '- Convert manual entries only when the engine can represent their mechanical outcomes and targeting without guessing.',
             '- For duration spells, define reversible modifiers, cancellation, concentration ownership and start/end triggers before marking executable.',
             '- For summon/area/teleport spells, create appropriate typed scene objects, monster catalog references or DM adjudication as appropriate to the SRD 5.2.1 text.',
             '- For one-time spell casting, the player honor system retains slot and component declarations; do not invent player roll totals.', '']
    REPORT.write_text('\n'.join(rows), encoding='utf-8')
    return counts

if __name__ == '__main__':
    result = generate()
    print(f'{sum(result.values())} spells: {result["effects"]} effects, {result["manual"]} manual; {REPORT}')
