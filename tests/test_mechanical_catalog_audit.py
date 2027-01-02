import json
from pathlib import Path
import unittest

from scripts.audit_mechanical_catalog import audit


class MechanicalCatalogAuditTests(unittest.TestCase):
    def test_snapshot_and_nested_operations(self):
        result = audit()
        entries = result.pop('entries')
        snapshot = Path(__file__).resolve().parents[1] / 'reports/mechanical_catalog_audit.json'
        self.assertEqual(result, json.loads(snapshot.read_text(encoding='utf-8')),
                         'Regenerate the mechanical catalog audit after catalog changes')
        confusion = entries['spells/confusion']
        self.assertIn('roll_dice', confusion['operations'])
        self.assertIn('turn_ended', confusion['trigger_events'])
        self.assertEqual(entries['spells/fear']['status'], 'adjudication_declared')
        self.assertEqual(set(result['operation_entry_counts']) - set(result['registered_operations']), set())
