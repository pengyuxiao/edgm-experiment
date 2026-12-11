from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.mr05_edit_validation import QualifiedSource
from edgm_second.mr_v2.array_use_impact import analyze, parent_dependency


class ArrayUseImpactTests(unittest.TestCase):
    def test_comma_result_depends_only_on_the_right_operand(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "control.c"
            source.write_text(
                "int f(int n) {\n"
                "    static int a[2][2] = {{1,2},{3,4}};\n"
                "    return (a[0][1], n) + (n, a[1][0]);\n"
                "}\n", encoding="ascii",
            )
            q = QualifiedSource(source, source.parent)
            index, = [i for i, node in enumerate(q.ast.nodes)
                      if node.kind.name == "VAR_DECL" and node.spelling == "a"]
            witness, _ = q.witness(index, 0, source.with_name("unused.c"))
            impact = analyze(q, witness)
            left, right = [row["parent"] for row in impact["sites"]]
        self.assertEqual((left["operator"], left["operand_side"], left["status"]),
                         (",", "left", "VALUE_DISCARDED"))
        self.assertEqual((right["operator"], right["operand_side"], right["status"]),
                         (",", "right", "TYPE_DEPENDENT"))
        self.assertEqual(impact["runtime_or_abi_closure"], "UNKNOWN")
        self.assertEqual(parent_dependency(left)["normal_result_type"], "OTHER_OPERAND_TYPE")
        self.assertEqual(parent_dependency(left)["operand_obligation"],
                         "DISCARDED_VALUE_STILL_REQUIRES_VALID_EXPRESSION")
        self.assertEqual(parent_dependency(right)["normal_result_type"], "RIGHT_OPERAND_TYPE")

    def test_fixed_result_type_does_not_discharge_operand_constraint(self):
        relation = parent_dependency({"status": "TYPE_DEPENDENT", "role": "BINARY_OPERATOR",
                                      "operator": "==", "operand_side": "right"})
        self.assertEqual(relation["normal_result_type"], "FIXED_INT")
        self.assertEqual(relation["operand_obligation"], "TYPE_OR_CONVERSION_RULE")
        self.assertEqual(relation["separate_violation_after_invalid_child"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
