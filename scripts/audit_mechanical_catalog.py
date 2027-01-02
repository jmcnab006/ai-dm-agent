"""Deterministic inventory of declared mechanics, not a gameplay certification."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from effect_handlers import HANDLERS
from engines.rules.mechanical_events import ROLL_EVENTS, TURN_EVENTS
from rules_catalog import CATALOG, load_entry


def audit(root=CATALOG):
    operations = Counter()
    events = Counter()
    coverage = {}
    entries = {}

    def walk(value, ops, triggers):
        if isinstance(value, dict):
            if isinstance(value.get('op'), str):
                ops.add(value['op'])
            if 'activation' in value and isinstance(value.get('event'), str):
                triggers.add(value['event'])
            for child in value.values():
                walk(child, ops, triggers)
        elif isinstance(value, list):
            for child in value:
                walk(child, ops, triggers)

    for kind in ('spells', 'abilities', 'monsters', 'items'):
        counts = Counter()
        for path in sorted((root / kind).glob('*.json')):
            entry = (json.loads(path.read_text(encoding='utf-8')) if kind == 'items'
                     else load_entry(kind, path.stem, root))
            ops, triggers = set(), set()
            # Only executable effect declarations, not reference prose or stat blocks.
            walk(entry.get('effects', []), ops, triggers)
            if kind == 'spells':
                status = ('manual' if entry['resolution'] == 'manual' else
                          'adjudication_declared' if 'dm_adjudication' in ops else
                          'effects_declared' if ops else 'empty_effects')
            elif kind == 'abilities':
                status = 'effects_declared' if ops else 'empty_effects'
            else:
                status = 'reference_or_specialized_runtime'
            counts[status] += 1
            operations.update(ops)
            events.update(triggers)
            entries[f'{kind}/{path.stem}'] = {'status': status, 'operations': sorted(ops),
                                             'trigger_events': sorted(triggers)}
        coverage[kind] = dict(sorted(counts.items()))
    return {'coverage': coverage, 'registered_operations': sorted(HANDLERS),
            'operation_entry_counts': dict(sorted(operations.items())),
            'unused_in_scanned_effects': sorted(set(HANDLERS) - operations.keys()),
            'supported_trigger_events': sorted(set(ROLL_EVENTS) | TURN_EVENTS),
            'trigger_entry_counts': dict(sorted(events.items())), 'entries': entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=CATALOG)
    parser.add_argument('--summary', action='store_true', help='Omit per-entry details')
    args = parser.parse_args()
    result = audit(args.root)
    if args.summary:
        result.pop('entries')
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
