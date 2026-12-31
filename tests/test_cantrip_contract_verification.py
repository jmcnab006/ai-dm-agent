"""Keep the full cantrip spell/damage/concentration contract checked in CI."""
import unittest
from scripts.verify_cantrip_contracts import verify, DAMAGE_TYPES


class CantripContractVerificationTests(unittest.TestCase):
    def test_all_cantrip_contracts(self):
        rows = verify()
        self.assertEqual(len(rows), 27)
        self.assertEqual(len(set(row[0] for row in rows)), 27)
        self.assertEqual(len(DAMAGE_TYPES), 12)


if __name__ == '__main__':
    unittest.main()
