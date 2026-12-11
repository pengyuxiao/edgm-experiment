import unittest

from edgm_second.mr_v2.v2_02_indirection import RULE
from mr_v2.fixture_archive import builtin, verify_pair


class RuleTests(unittest.TestCase):
    def test_frozen_c11_pair(self):
        result = verify_pair(RULE)
        self.assertEqual([row["strict_status"] for row in result["observations"] if row["role"] == "variant"],
                         ["NORMAL", "NORMAL"])
        self.assertFalse(result["execution_eligible"])

    def test_known_pointer_and_unknown_are_separate(self):
        self.assertEqual(RULE.decide({"operand": builtin("POINTER", "INT")}).status, "ALLOWED")
        self.assertEqual(RULE.decide({}).status, "UNKNOWN")
