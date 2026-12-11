import unittest

from edgm_second.mr_v2.v2_05_bitfield_width import RULE
from mr_v2.fixture_archive import verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["NORMAL", "NORMAL"])
        self.assertFalse(result["execution_eligible"])

    def test_width_needs_target_and_positive_ice(self):
        facts = {"expression": {"form": "literal", "value": 17}, "named": True, "type_kind": "UINT"}
        self.assertEqual(RULE.decide(facts).status, "UNKNOWN")
        self.assertEqual(RULE.decide({**facts, "max_width": 16}).status, "DISALLOWED")
        self.assertEqual(RULE.decide({**facts, "max_width": 32}).status, "ALLOWED")
