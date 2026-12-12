"""Replay sealed MR V2 and indexed EIDETIC receipts without running a compiler."""
from collections import Counter
import csv
import json
from pathlib import Path
import runpy

from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_evaluation import SCHEMA, evaluate
from edgm_second.mr_v2.integration import content_evidence, parse_receipt
from edgm_second.source_edit import digest

PROJECT = Path(__file__).resolve().parents[1]
EVIDENCE = PROJECT / "evidence"


def load(path):
    return json.loads(path.read_bytes())


def mr_replay():
    foundation = EVIDENCE / "mr_v2_foundation/fixed_regression.json"
    integration = EVIDENCE / "mr_v2_integration"
    fixed = load(foundation)
    sealed = {**{key: fixed[key] for key in ("drivers", "flags")},
              "cases": [{k: v for k, v in row.items() if k != "observations"} for row in fixed["cases"]]}
    sealed_bytes = (json.dumps(sealed, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if digest(sealed_bytes) != fixed["precompile_sha256"]:
        raise ValueError("FOUNDATION_SEAL_CHANGED")
    plan_path = integration / "frozen_plan.json"
    prior = load(plan_path)
    if digest(plan_path.read_bytes()) != load(integration / "pre_execution.json")["frozen_plan_sha256"]:
        raise ValueError("INTEGRATION_SEAL_CHANGED")
    prior_plans = {r["oracle"]["action"]["rule_id"]: r["oracle"] for r in prior["cases"]}
    rows = []
    plans = [r["oracle"] for r in fixed["cases"]] + list(prior_plans.values())
    for case in fixed["cases"]:
        plan, source = case["oracle"], case["P1"].encode()
        for compiler, item in case["observations"].items():
            observation, _ = parse_receipt(plan, source, item["variant"], compiler,
                                           fixed["drivers"][compiler]["version"], current=False)
            strict = compare(plan["view"], observation,
                             oracle_valid=plan["status"] == "QUALIFIED_BOUNDED_CONFORMANCE")
            if strict["status"] != item["evaluation"]["strict_status"]:
                raise ValueError("FOUNDATION_LEGACY_REPLAY_CHANGED")
            rows.append(assessment(plan, source, item["variant"], compiler,
                                   fixed["drivers"][compiler]["version"], item["evaluation"]["status"]))
    for item in load(integration / "observations.json"):
        if item["role"] == "variant":
            plan = prior_plans[item["mr"]]
            source = (integration / f'{item["mr"]}.c').read_bytes()
            rows.append(assessment(plan, source, item["process"], item["compiler"],
                                   prior["drivers"][item["compiler"]]["version"], None))
    with (PROJECT / "docs/MR_V2_SPECIFICATION_MATRIX.csv").open(encoding="utf-8-sig", newline="") as stream:
        specs = {row["id"]: row for row in csv.DictReader(stream)}
    coverage = {}
    for plan in sorted(plans, key=lambda item: item["action"]["rule_id"]):
        rule = plan["action"]["rule_id"]
        facts = content_evidence(plan)["facts"]
        coverage[rule] = {"rule": specs[rule]["name"], "standard": plan["standard"],
                          "scope": specs[rule]["structure"],
                          "diagnostic_quality_spec": specs[rule]["diagnostic_boundary"],
                          "content_model": "MODELED" if facts else "NOT_MODELED",
                          "proven_fixture_facts": facts}
    if len(rows) != 48 or len(coverage) != 24:
        raise ValueError("FIXTURE_DENOMINATOR_CHANGED")
    return {"foundation_sha256": digest(foundation.read_bytes()),
            "integration_plan_sha256": digest(plan_path.read_bytes()), "observations": rows,
            "foundation_outcomes": Counter(row["status"] for row in rows if row["archived_overall"]),
            "foundation_unknown_reasons": Counter(row["reason"] for row in rows
                                                  if row["archived_overall"] and row["status"] == "UNKNOWN"),
            "rule_content_coverage": coverage}


def assessment(plan, source, receipt, compiler, version, legacy):
    observation, content = parse_receipt(plan, source, receipt, compiler, version)
    result = evaluate(plan["view"], observation, content,
                      oracle_valid=plan["status"] == "QUALIFIED_BOUNDED_CONFORMANCE")
    return {"rule": plan["action"]["rule_id"], "compiler": compiler, "version": version,
            "archived_overall": legacy, "status": result["status"], "reason": result["reason"],
            "dimensions": result["dimensions"], "strict_reasons": result["strict_reasons"],
            "standard_minimum": result["standard_diagnostic_obligation"],
            "content_reasons": [review["reason"] for review in content]}


def eidetic_index_replay():
    legacy_index = EVIDENCE / "stage3/historical_defect_index.json"
    rows = []
    for item in load(legacy_index)["records"]:
        relative = Path(item["metadata_reference"]).relative_to("/home/pyx/edgm-experiment")
        path = PROJECT.parent / relative
        across_compilers = relative.parts[1] == "diff_round1"
        labels = ("gcc", "clang") if across_compilers else ("A", "B")
        tool = "48_compile_diff_errors_norm.py" if across_compilers else "83_compile_diff_opt_errors_norm.py"
        entry = {"id": item["historical_id"], "metadata": str(relative),
                 "raw_references": [str(Path(p).relative_to("/home/pyx/edgm-experiment"))
                                    for p in item["raw_diagnostic_references"]],
                 "oracle": "UNKNOWN", "label": "UNADJUDICATED",
                 "oracle_blockers": ["PREOBSERVATION_ORACLE_MISSING", "COMPILER_IDENTITY_UNBOUND",
                                     "SOURCE_TO_RECEIPT_BINDING_UNPROVED"]}
        if path.is_file():
            record = load(path)
            a, b = (record[label] for label in labels)
            compare_pair = runpy.run_path(str(PROJECT.parent / "scripts" / tool))["same_errors_doctor"]
            has_a, has_b = [bool(r["rc"] or r["errors"]) for r in (a, b)]
            entry["eidetic_pair"] = ("AGREE" if has_a == has_b and
                                      (not has_a or compare_pair(a["errors"], b["errors"])) else "DIFFER")
        else:
            entry["eidetic_pair"] = "METADATA_UNAVAILABLE"
        rows.append(entry)
    return {"index_sha256": digest(legacy_index.read_bytes()), "unadjudicated_pairs": rows}


if __name__ == "__main__":
    print(json.dumps({"evaluation_schema": SCHEMA, "new_compiler_calls": 0,
                      "fixed_fixture_replay": mr_replay(),
                      "eidetic_index_replay": eidetic_index_replay()},
                     indent=2, ensure_ascii=False, sort_keys=True))
