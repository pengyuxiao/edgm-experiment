"""Check automatic triage with frozen real receipts and labelled teaching fixtures."""
import argparse
from collections import Counter
from pathlib import Path

from audit_mr_v2_native_eligibility import RUNTIME
from evaluate_mr_v2_offline import update_check
from validate_mr_v2_method import load, save

from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.diagnostic_evaluation import evaluate
from edgm_second.diagnostic_parser import VERSIONS, parse
from edgm_second.environment import PROJECT
from edgm_second.mr_v2.decision_context import context_packet, verify_context
from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, Purpose, assess_automatic
from edgm_second.mr_v2.integration import evaluate_observation
from edgm_second.source_edit import digest

BASE = PROJECT / "evidence"
ARCHIVE = BASE / "mr_v2_integration"
PILOT = BASE / "mr_v2_pilot"
TEACHING = BASE / "mr_v2_comprehensive/diagnostics.json"
EXPECTED = {
    "S01": "MATCH", "S02": "MISMATCH", "S03": "MISMATCH", "S04": "MISMATCH",
    "S05": "MISMATCH", "S06": "UNKNOWN", "S07": "UNKNOWN", "S08": "UNKNOWN", "S09": "UNKNOWN",
}


def parse_receipt(process, compiler, path, source, reference):
    return parse(process, compiler, VERSIONS[compiler], reference, sources={path: source},
                 rule_set="stage7a-c11-v1")


def teaching_fixture(row, plan):
    path = plan["variant"]
    source = Path(path).read_bytes()
    if digest(source) != plan["variant_sha256"]:
        raise ValueError("TEACHING_SOURCE_CHANGED")
    text = row["raw_text"]
    process = {"stderr": text, "status": "nonzero" if text else "ok", "returncode": int(bool(text))}
    observation = parse_receipt(process, row["compiler_format"], path, source, row["id"])
    facts = {key: {"expected": value, "proven": True, "reference": plan["action_id"],
                   "exhaustive": key not in {"actual_type", "formal_type", "control_type"}}
             for key, value in plan["content_facts"].items()}
    evidence = {"path": path, "source_sha256": plan["variant_sha256"], "targets": plan["view"]["targets"],
                "facts": facts}
    reviews = [{"diagnostic_id": d["diagnostic_id"], **review_bound(d, evidence, source)}
               for d in observation["diagnostics"]]
    automatic = evaluate(plan["view"], observation, reviews)
    if automatic["status"] != EXPECTED[row["id"]]:
        raise ValueError(f'TEACHING_VERDICT_DRIFT:{row["id"]}')
    return {"id": row["id"], "origin": "SYNTHETIC_TEACHING_ONLY", **automatic}


def main():
    pilot = load(PILOT / "frozen_pilot.json")
    historical = {row["oracle"]["action"]["rule_id"]: row["oracle"]
                  for row in load(ARCHIVE / "frozen_plan.json")["cases"]}
    plans = {p["action_id"]: p for p in (*pilot["oracle_rows"], *historical.values())}
    fixture_rows = [teaching_fixture(row, plans[row["oracle_id"]])
                    for row in load(TEACHING)["fixtures"]]
    if set(EXPECTED) != {row["id"] for row in fixture_rows}:
        raise ValueError("TEACHING_SCOPE_CHANGED")

    pilot_rows = []
    for plan in pilot["oracle_rows"]:
        source = Path(plan["variant"])
        for compiler, driver in pilot["driver_set"].items():
            receipt = load(PILOT / f"{source.stem}-{compiler}-receipt.json")
            result = evaluate_observation(plan, RUNTIME, source.read_bytes(), receipt, compiler, driver)
            disposition = assess_automatic(ActionEvidence("V2-07", plan["action_id"],
                                           Origin.STRUCTURE_AUGMENTED),
                                           purpose=Purpose.HISTORICAL_REPLAY, result=result)
            if result["status"] != "MATCH" or disposition["automatic_disposition"] != "RECORD_AUTOMATICALLY":
                raise ValueError("PILOT_AUTOMATION_DRIFT")
            pilot_rows.append({**result, "disposition": disposition})

    archived = []
    for case in load(ARCHIVE / "observations.json"):
        compiler = case["compiler"]
        if case["role"] == "control":
            process = case["process"]
            path = str(Path(process["command"][-1]).resolve())
            source = Path(path).read_bytes()
            plan = historical[case["mr"]]
            if digest(source) != plan["action"]["source_sha256"]:
                raise ValueError("FROZEN_CONTROL_SOURCE_CHANGED")
            observation = parse_receipt(process, compiler, path, source, str(ARCHIVE))
            result = evaluate({"targets": [], "category": None}, observation)
        else:
            plan = historical[case["mr"]]
            result = evaluate(plan["view"], case["observation"], case["content"])
        if result["strict_status"] != case["comparison"]["status"]:
            raise ValueError("ARCHIVED_STRICT_STATUS_CHANGED")
        archived.append({"mr": case["mr"], "role": case["role"], "compiler": compiler, **result})

    groups = {"real_pilot": pilot_rows, "archived_fixtures": archived, "teaching": fixture_rows}
    contexts = [context_packet(plan) for plan in pilot["oracle_rows"]]
    if not all(verify_context(plan, packet) and packet["eligible_for_training"] is False
               for plan, packet in zip(pilot["oracle_rows"], contexts, strict=True)):
        raise ValueError("DECISION_CONTEXT_IDENTITY_CHANGED")
    math_check = update_check()
    if math_check != load(BASE / "mr_v2_comprehensive/sensitivity.json")["hand_update"]:
        raise ValueError("TEACHING_REWARD_STATE_DRIFT")
    return {**groups, "summary": {name: dict(Counter(r["status"] for r in rows))
                                  for name, rows in groups.items()},
            "decision_validation": {
                "pilot_actions": [p["action_id"] for p in contexts],
                "unique_source_hashes": len({p["seed_id"] for p in contexts}),
                "unique_semantic_contexts": len({p["semantic_context_signature"] for p in contexts}),
                "numeric_cross_mr_encoding": "NOT_CALIBRATED",
                "teaching_update": math_check,
            },
            "new_compiler_calls": 0, "human_labels": 0, "new_defects": 0,
            "training_feedback_events": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, main())
