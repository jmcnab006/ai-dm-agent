"""Verify and report all catalog cantrip execution contracts (not a DM rules simulator)."""
from __future__ import annotations

from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.audit_cantrips import REVIEW
from rules_catalog import load_entry
from effect_handlers import validate_effects

ROOT = Path(__file__).resolve().parents[1]

DAMAGE_TYPES = {
    'acid_splash': ('acid',), 'chill_touch': ('necrotic',),
    'eldritch_blast': ('force',), 'fire_bolt': ('fire',),
    'poison_spray': ('poison',), 'ray_of_frost': ('cold',),
    'sacred_flame': ('radiant',), 'shocking_grasp': ('lightning',),
    'starry_wisp': ('radiant',), 'vicious_mockery': ('psychic',),
    'sorcerous_burst': ('acid', 'cold', 'fire', 'lightning', 'poison', 'psychic', 'thunder'),
    'true_strike': ('radiant', 'bludgeoning', 'piercing', 'slashing'),
}


def _damage_types(effects):
    result = set()
    for effect in effects:
        if effect['op'] == 'apply_damage':
            result.update(effect.get('damage_type_choice', []))
            if effect.get('damage_type'):
                result.add(effect['damage_type'])
        elif effect['op'] == 'projectile_sequence':
            result.add(effect['damage_type'])
        for field in ('effects', 'on_failure', 'on_success'):
            result.update(_damage_types(effect.get(field, [])))
    return result


def verify():
    results = []
    for identifier, (coverage, note) in sorted(REVIEW.items()):
        spell = load_entry('spells', identifier)
        if spell['level'] != 0:
            raise AssertionError(f'{identifier} must be a cantrip')
        validate_effects(spell['effects'])
        if spell['resolution'] != 'effects':
            raise AssertionError(f'{identifier} has no executable or adjudication path')
        expected = set(DAMAGE_TYPES.get(identifier, ()))
        declared = _damage_types(spell['effects'])
        if declared != expected:
            raise AssertionError(f'{identifier} damage types: {declared} != {expected}')
        if spell['concentration'] and not any(
            x.get('concentration') for x in spell['effects']):
            raise AssertionError(f'{identifier} needs a concentration-linked effect')
        results.append((identifier, spell['name'], coverage, spell['duration'],
                        'yes' if spell['concentration'] else 'no',
                        ', '.join(sorted(declared)) or ('fire (hurl)' if identifier == 'produce_flame' else '—'),
                        note))
    if len(results) != 27:
        raise AssertionError(f'Expected 27 cantrips; got {len(results)}')
    return results


def write_report(path):
    rows = verify()
    lines = [
        '# Cantrip execution contracts — SRD 5.2.1', '',
        'Verified against the catalog and executable effect-operation validator.',
        'The coverage descriptions distinguish mechanical execution from DM adjudication.', '',
        '**Concentration:** one group per caster. Shared reconciliation removes replaced status',
        'effects, environmental lights, and their HUD representations in and out of combat.', '',
        '**Damage:** fixed types are authoritative; caster-selected types are validated.',
        'Produce Flame uses a persistent light and a separate repeatable fire hurl.',
        'For True Strike, players report weapon-based final damage and type; mixed',
        'weapon/radiant damage needs component-aware resolution when the weapon type',
        'differs from radiant at levels 5+. Do not assume it is fully automated.', '',
        '**Timed narrative spells:** Mage Hand, Minor Illusion, Prestidigitation,',
        'Thaumaturgy, and Message still use bounded DM adjudication; their ongoing',
        'world-object/scene consequences are not automatically persisted or displayed.',
        'This is a remaining gap, not a completed mechanical effect.', '',
        '| ID | Name | Coverage | Catalog duration | Concentration | Damage types | Notes |',
        '|---|---|---|---|---|---|---|',
    ]
    for row in rows:
        lines.append('| ' + ' | '.join(str(x).replace('|', '/') for x in row) + ' |')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return rows


if __name__ == '__main__':
    output = ROOT / 'reports/cantrip_verified_contracts.md'
    print(f'Validated {len(write_report(output))} cantrips; wrote {output}')
