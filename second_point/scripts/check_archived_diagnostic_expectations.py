"""Evaluate existing upstream assertions and classify sealed MR V2 coverage offline."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
import runpy
import subprocess

from edgm_second.diagnostic_evaluation import evaluate
from edgm_second.diagnostic_parser import VERSIONS, parse
from edgm_second.mr_v2.integration import content_evidence, parse_receipt
from edgm_second.source_edit import digest

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "second_point/evidence"
FROZEN = "b7f39a300abb6c51bd7aa55e3f87ebd54fde7109"
OUTPUT = "second_point/evidence/mr_v2_independent_evaluation/results.json"
DG_ERROR = re.compile(r'\{ dg-error "([^"]+)" \}')
# Independent scope annotation from fixture source and N1570, not a message map.
SCOPE = {
    "gcc-105149": ("7.16.1.1p2", "va_arg type operand; library rule outside the constraints section"),
    "gcc-107164": ("6.7.2.3p3", "enum tag rules; first directive corresponds to the incomplete enum constraint"),
    "gcc-111708": ("6.2.2p3,p4,p7", "function linkage and scope; mixed linkage does not mandate these messages"),
    "gcc-119001": ("6.7.2.1p3,p18;6.7.9p2", "flexible array in union and initialization under GCC extensions"),
    "gcc-32122": (None, "GNU computed goto; no corresponding ISO C11 constraint"),
    "gcc-63543": ("6.5.2.3p2", "member reference through an incomplete struct or union"),
}


def rel(path):
    return path.relative_to(ROOT).as_posix()


def load(path):
    return json.loads(path.read_bytes())


def freeze():
    protected = ("src", "scripts", "config", "second_point/src",
                 "second_point/docs/MR_V2_RULE_WORKBOOK.xlsx", "second_point/evidence",
                 f":(exclude){OUTPUT}")
    if subprocess.run(["git", "diff", "--quiet", FROZEN, "--", *protected], cwd=ROOT).returncode:
        raise ValueError("FROZEN_IMPLEMENTATION_CHANGED")
    return {"commit": FROZEN, "tracked_baseline_tree_entries": subprocess.check_output(
        ["git", "ls-tree", FROZEN, "src", "scripts", "config", "second_point/src",
         "second_point/evidence", "second_point/docs/MR_V2_RULE_WORKBOOK.xlsx"],
        cwd=ROOT, text=True).splitlines()}


def upstream():
    stage = BASE / "stage8a"
    assertions, observations, controls = [], [], []
    for path in sorted((stage / "bugs").glob("*/*/trigger.c")):
        case = path.parent.name
        source = path.read_bytes()
        directives = [(number, match[1]) for number, line in enumerate(source.decode().splitlines(), 1)
                      for match in DG_ERROR.finditer(line)]
        if not directives and case != "gcc-96377":
            continue
        provenance = load(path.with_name("source.json"))
        if digest(source) != provenance["original_trigger_sha256"]:
            raise ValueError(f"SOURCE_IDENTITY_CHANGED:{case}")
        receipts = sorted((stage / "reproduction" / case).glob("source_native/gcc*/1/result.json"))
        for line, pattern in directives:
            clause, basis = SCOPE[case]
            assertions.append({"id": f"{case}:{line}", "file": rel(path), "source_sha256": digest(source),
                               "upstream_test": provenance["regression_test_reference"],
                               "expected_source_line": line, "expected_column": None,
                               "upstream_message_regexp": pattern, "c11_reference": clause,
                               "semantics": basis, "mr_v2_end_to_end": "OUT_OF_SCOPE",
                               "receipt_count": len(receipts)})
        for receipt in receipts:
            saved = load(receipt)
            command = saved["command"]
            physical = command[-1]
            if saved["source_sha256"] != digest(source) or not physical.endswith("/" + rel(path)):
                raise ValueError(f"RECEIPT_NOT_BOUND:{case}")
            version = saved["tool_version"]
            output = parse(saved, "gcc", version, rel(receipt), sources={physical: source},
                           rule_set="c11-diagnostic-quality-v2")
            errors = [d for d in output["diagnostics"] if d["severity"] in {"error", "fatal error"}]
            details = {"receipt": rel(receipt), "receipt_sha256": digest(receipt.read_bytes()),
                       "driver_sha256": saved["tool_sha256"], "version": version,
                       "args": command[1:-1], "evaluator_version_calibrated": version == VERSIONS["gcc"]}
            if not directives:
                controls.append({"upstream_test": provenance["regression_test_reference"],
                                 "kind": "compile-only acceptance control, no dg-error",
                                 "source_sha256": digest(source), "returncode": saved["returncode"],
                                 "visible_error_fatal": len(errors), **details})
            for line, pattern in directives:
                expected_text = [d for d in errors if d["file"] == physical
                                 and re.search(pattern, d["raw_message"])]
                exact_line = [d for d in expected_text if d["line"] == line]
                observations.append({"id": f"{case}:{line}", **details,
                                     "upstream_phrase_and_line": bool(exact_line),
                                     "matching_phrase_other_lines": [d["line"] for d in expected_text if d not in exact_line],
                                     "diagnostics_at_expected_line": [
                                         {"line": d["line"], "column": d["column"], "message": d["raw_message"],
                                          "category": d["diagnostic_category"], "parse_status": d["parse_status"]}
                                         for d in errors if d["file"] == physical and d["line"] == line]})
    return {"assertions": assertions, "observations": observations, "acceptance_controls": controls,
            "observed_directives": sum(bool(a["receipt_count"]) for a in assertions),
            "matched_phrase_and_line": sum(o["upstream_phrase_and_line"] for o in observations),
            "replay_scope": "Only positive inline dg-error phrase and line assertions against archived syntax-only receipts. This is not a DejaGnu run.",
            "scope_counts": Counter(a["mr_v2_end_to_end"] for a in assertions),
            "sources": {"directive_contract": "https://gcc.gnu.org/onlinedocs/gccint/Directives.html",
                        "standard_minimum": "https://www.sigbus.info/n1570#5.1.1.3"}}


def completeness(result, content, evidence):
    if result["dimensions"]["category_and_position_contract"] == "UNKNOWN":
        return "REASONABLE_ABSTENTION"
    modeled_facts = evidence["facts"]
    if (modeled_facts and content and all(
            all(review["claims"].get(key, {}).get("status") in {"CORRECT", "INCORRECT"}
                for key in modeled_facts) for review in content)):
        return "COMPLETE"
    return "PARTIAL"


def mr_coverage():
    old_script = ROOT / "second_point/scripts/replay_mr_v2_diagnostic_quality.py"
    prior = runpy.run_path(str(old_script))["mr_replay"]()
    foundation_path = BASE / "mr_v2_foundation/fixed_regression.json"
    integration = BASE / "mr_v2_integration"
    foundation = load(foundation_path)
    earlier = load(integration / "frozen_plan.json")
    plans = {item["oracle"]["action"]["rule_id"]: item["oracle"] for item in earlier["cases"]}
    items = []
    for item in foundation["cases"]:
        for compiler, obs in item["observations"].items():
            items.append((item["oracle"], item["P1"].encode(), compiler, obs["variant"],
                          foundation["drivers"][compiler]["version"], "foundation"))
    for obs in load(integration / "observations.json"):
        if obs["role"] == "variant":
            rule = obs["mr"]
            items.append((plans[rule], (integration / f"{rule}.c").read_bytes(), obs["compiler"],
                          obs["process"], earlier["drivers"][obs["compiler"]]["version"], "integration"))
    rows = []
    for item, archived in zip(items, prior["observations"], strict=True):
        plan, source, compiler, receipt, version, cohort = item
        observed, content = parse_receipt(plan, source, receipt, compiler, version)
        result = evaluate(plan["view"], observed, content,
                          oracle_valid=plan["status"] == "QUALIFIED_BOUNDED_CONFORMANCE")
        rule = plan["action"]["rule_id"]
        if (rule, compiler, result["status"], result["dimensions"]) != (
                archived["rule"], archived["compiler"], archived["status"], archived["dimensions"]):
            raise ValueError(f"ARCHIVED_RESULT_DRIFT:{rule}:{compiler}")
        evidence = content_evidence(plan)
        rows.append({"rule": rule, "cohort": cohort, "compiler": compiler,
                     "scope": completeness(result, content, evidence), "dimensions": result["dimensions"],
                     "overall": result["status"], "standard_diagnostic": result["standard_diagnostic_obligation"],
                     "content_reasons": [r["reason"] for r in content],
                     "modeled_field_results": [{key: r["claims"].get(key, {}).get("status", "UNRESOLVED")
                                                for key in evidence["facts"]} for r in content]})
    return {"rows": rows, "coverage": Counter(r["scope"] for r in rows),
            "source_artifact_hashes": {rel(p): digest(p.read_bytes()) for p in (
                foundation_path, integration / "frozen_plan.json", integration / "observations.json")},
            "dimensions": {key: Counter(r["dimensions"][key] for r in rows) for key in rows[0]["dimensions"]}}


def blinded_labels():
    result = []
    for name in ("stage13_independent_evaluation/blind_review.csv",
                 "c11_corpus_and_independent_evaluation/unified_blind_review.csv",
                 "mr_v2_pilot/blind_review.csv"):
        path = BASE / name
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        result.append({"path": rel(path), "sha256": digest(path.read_bytes()), "rows": len(rows),
                       "signed_rows": sum(bool(r["reviewer"].strip()) for r in rows)})
    return result


if __name__ == "__main__":
    print(json.dumps({"freeze": freeze(), "upstream": upstream(), "project_regression": mr_coverage(),
                      "human_labels": blinded_labels(), "new_compiler_calls": 0,
                      "independent_accuracy": {
                          "category": None, "exact_line_and_column": None, "semantic_content": None,
                          "reason": "No signed independent labels. Upstream asserts a message regex and a line, not this evaluator's category taxonomy, column, or source-bound content claims."}},
                     indent=2, ensure_ascii=False, sort_keys=True))
