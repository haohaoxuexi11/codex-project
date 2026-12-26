import unittest
from citation_audit import validate_audit


class AuditTests(unittest.TestCase):
    def test_quotes(self):
        sources = [{"id": "S1", "text": "试点持续三个月。"}]
        items = [{"claim": "试点三个月", "source_id": "S1", "quote": "试点持续三个月", "verdict": "supported"},
                 {"claim": "提高利润", "source_id": "S1", "quote": "利润提高", "verdict": "supported"}]
        result = validate_audit(items, sources)
        self.assertTrue(result[0]["quote_found"])
        self.assertEqual(result[1]["verdict"], "unverified")
