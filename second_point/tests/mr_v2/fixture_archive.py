"""Replay the eight predeclared Stage 9C pairs. Never invoke a compiler."""
import json
from pathlib import Path

from edgm_second.aggregate_analysis import record_key
from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_parser import parse
from edgm_second.mr_v2.base import compare_facts
from edgm_second.source_edit import digest

ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT / "second_point/evidence/stage9c"
VERSIONS = {"gcc": "15.1.0", "clang": "22.1.0"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def builtin(*tags):
    return {"levels": [{"kind": tag} for tag in tags]}


def resolve_records(prediction):
    records = {record_key(d["identity"]): d["fields"] for d in prediction["record_dependencies"]}
    return lambda identity: records.get(record_key(identity))


def verify_pair(rule):
    frozen = (ARCHIVE / "frozen_plan.json").read_bytes()
    barrier = json.loads((ARCHIVE / "pre_execution.json").read_bytes())
    check(barrier["plan_sha256"] == digest(frozen), "Frozen fixture plan changed")
    case, = [item for item in json.loads(frozen)["cases"] if item["mr"] == rule.legacy_id]
    sources = {}
    for role in ("control", "variant"):
        item = case[role]
        path = Path(item["path"])
        source = (ARCHIVE / path.parent.name / path.name).read_bytes()
        check(digest(source) == item["sha256"] == barrier["verified_sources"][str(path)], role)
        sources[role] = source
    edit = case["edit"]
    before = sources["control"]
    start, end = edit["start"], edit["end"]
    check(before[start:end] == edit["original"].encode(), "Original edit bytes mismatch")
    check(before[:start] + edit["replacement"].encode() + before[end:] == sources["variant"],
          "Control and variant do not satisfy frozen edit")
    control, variant = (case[k]["prediction"] for k in ("control", "variant"))
    proof = compare_facts(rule, control["facts"], variant["facts"],
                          control_records=resolve_records(control), variant_records=resolve_records(variant))
    check((proof.control.status, proof.variant.status, proof.status) ==
          ("ALLOWED", "DISALLOWED", "PROVED_LOCAL"), rule.rule_id)
    expected = case["expected_diagnostics"]
    check(proof.expected_category == expected["category"] and not proof.execution_eligible, rule.rule_id)
    observations = json.loads((ARCHIVE / "observations.json").read_bytes())
    rows = []
    for row in observations:
        if row["mr"] != rule.legacy_id:
            continue
        role, compiler = row["role"], row["compiler"]
        version = VERSIONS[compiler]
        path = case[role]["path"]
        process = row["process"]
        check(process["command"][-1] == path and
              process["returncode"] == (0 if role == "control" else 1), "Command identity or exit status")
        observation = parse(process, compiler, version, f"{rule.legacy_id}:{role}",
                            sources={path: sources[role]}, rule_set="stage7a-c11-v1")
        check(observation == row["observed"], "Archived diagnostic parsing changed")
        view = expected if role == "variant" else {"category": None, "targets": []}
        strict = compare(view, observation)
        check(strict == row["strict"], "Archived comparison changed")
        rows.append({"role": role, "compiler": compiler, "version": version,
                     "strict_status": strict["status"], "reasons": strict["anomaly_types"]})
    check({(r["role"], r["compiler"]) for r in rows} ==
          {(role, compiler) for role in sources for compiler in VERSIONS} and len(rows) == 4,
          "Archived receipt set is incomplete")
    return {"rule_id": rule.rule_id, "legacy_id": rule.legacy_id,
            "control": proof.control._asdict(), "variant": proof.variant._asdict(),
            "expected_category": proof.expected_category,
            "execution_eligible": proof.execution_eligible, "observations": rows,
            "fixture_source_hashes": {k: case[k]["sha256"] for k in sources},
            "frozen_plan_sha256": barrier["plan_sha256"]}
