"""Audit already frozen C11 evidence; never invoke a compiler."""
import argparse
from collections import Counter
import json
from pathlib import Path

from edgm_second.aggregate_analysis import K
from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_parser import parse
from edgm_second.environment import PROJECT
from edgm_second.mr05_edit_validation import replay
from edgm_second.mr_v2.decision_context import verify_context
from edgm_second.mr_v2.eligibility import ActionEvidence, Origin, Review, assess
from edgm_second.mr_v2.integration import FLAGS, inspect_observation, verify
from edgm_second.mr_v2.native import Snapshot, offset_after
from edgm_second.source_edit import anchor, digest

BASE = PROJECT / "evidence"
FIXTURES = BASE / "mr_v2_integration"
NATIVE = BASE / "stage9a5"
MODEL = BASE / "stage9c/target_profile.json"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def load(path, expected=None):
    data = path.read_bytes()
    check(expected is None or digest(data) == expected, str(path))
    return json.loads(data)


def save(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def accepted(processes):
    return set(processes) == {"gcc", "clang"} and all(
        item["status"] == "ok" and item["returncode"] == 0 for item in processes.values())


def review(comparisons, contents=()):
    if any(c.get("unknown_categories") for c in comparisons) or any(
            state in {"UNKNOWN", "NOT_EXPRESSED"} for state in contents):
        return Review.UNKNOWN
    if not all(c["status"] == "NORMAL" for c in comparisons):
        return Review.REVIEW_REQUIRED
    return Review.CATEGORY_LOCATION_MATCH


def fixture_rows():
    barrier = load(FIXTURES / "pre_execution.json")
    frozen = load(FIXTURES / "frozen_plan.json", barrier["frozen_plan_sha256"])
    check(barrier["all_cases_replayed"] and barrier["case_count"] == len(frozen["cases"]) == 8,
          "Fixture freeze set mismatch")
    receipts = load(FIXTURES / "observations.json")
    index = {(r["mr"], r["role"], r["compiler"]): r for r in receipts}
    check(len(index) == len(receipts) == 32, "Duplicate or missing fixture observations")
    runtime = Path(frozen["runtime"])
    check(digest((runtime / "csmith.h").read_bytes()) == frozen["runtime_sha256"], "Fixture runtime")
    m = load(MODEL, frozen["target_profile_sha256"])
    target = {"profile": m["profile"], "bound_identity": m["identity"], "current_identity": m["identity"]}
    output = []
    for case in frozen["cases"]:
        o = case["oracle"]
        rule = o["action"]["rule_id"]
        source = Path(o["action"]["source"])
        data = Path(o["variant"]).read_bytes()
        control = source.read_bytes()
        check(digest(control) == o["action"]["source_sha256"] and verify(o, runtime, data, target=target)
              and verify_context(o, case["context"]), rule)
        control_processes, strict, statuses = {}, [], []
        for compiler, driver in frozen["drivers"].items():
            control_row = index[rule, "control", compiler]
            control_process = control_row["process"]
            check(control_process["command"] == [driver["path"], *FLAGS, "-I", str(runtime), str(source)],
                  "Control command mismatch")
            parsed = parse(control_process, compiler, driver["version"], "legal control",
                           sources={str(source): control}, rule_set="stage7a-c11-v1")
            verdict = compare({"category": None, "targets": []}, parsed)
            check(verdict == control_row["comparison"] and verdict["status"] == "NORMAL", "Control replay")
            control_processes[compiler] = control_process
            row = index[rule, "variant", compiler]
            result = inspect_observation(o, runtime, data, row["process"], compiler, driver, target=target)
            check(all(result[k] == row[k] for k in ("observation", "comparison", "content")), "Variant replay")
            strict.append(result["comparison"])
            statuses.extend(r["status"] for r in result["content"])
        diagnosis = review(strict, statuses)
        output.append(assess(ActionEvidence(
            rule, o["action_id"], Origin.FIXTURE, preconditions=True, ast_identity=True, source_edit=True,
            standard_constraint=True, frozen_before_observation=True, independently_replayed=True,
            legal_control_accepted=accepted(control_processes), diagnostics=diagnosis,
        )))
    return output, frozen, index


def historical_action(action, manifest_row, runtime, environment):
    folder = NATIVE / "actions" / action["id"]
    seal = load(folder / "barrier.json", manifest_row["barrier_sha256"])
    witness = load(folder / "Oracle.json", seal["oracle_sha256"])
    admission = load(folder / "admission.json", seal["admission_sha256"])
    receipts = load(folder / "receipts.json")
    p0, p1 = folder / "P0.c", folder / "P1.c"
    data = p1.read_bytes()
    check(seal["admitted"] and seal["flags"] == list(FLAGS) and manifest_row["admitted"]
          and admission["admitted"]
          and receipts["barrier_sha256"] == manifest_row["barrier_sha256"]
          and digest(p0.read_bytes()) == seal["p0_sha256"] == action["sha256"]
          and digest(data) == seal["p1_sha256"] == action["p1_sha256"], "Historical precompile chain")
    check(accepted(admission["p0"]), "Historical P0 acceptance")
    for name, control in admission["controls"].items():
        check(digest((folder / (name + ".c")).read_bytes()) == witness["controls"][name]["sha256"]
              and accepted(control["receipts"]) and control["comparison"]["status"] == "EQUAL",
              "Historical legal neighbor binding")
    check(len(admission["controls"]) == 2 and replay(action["source"], runtime, witness, p1, data),
          "Historical AST/proof/edit replay")
    comparisons = []
    for compiler, identity in environment["compilers"].items():
        process = receipts["processes"][compiler]
        check(process["command"] == [identity["path"], *FLAGS, "-I", str(runtime), str(p1)],
              "Historical receipt command")
        viewed = parse(process, compiler, identity["expected_version"], "receipts.json",
                       sources={str(p1): data}, rule_set="stage7a-c11-v1")
        compared = compare(witness, viewed)
        check(viewed == receipts["views"][compiler] and compared == receipts["comparisons"][compiler],
              "Historical raw diagnostic replay")
        comparisons.append(compared)
    return dict(frozen_before_observation=True, independently_replayed=True, legal_control_accepted=True,
                diagnostics=review(comparisons))


def native_rows(census):
    selection_path = NATIVE / "selection.json"
    selection = load(selection_path)
    manifest = load(NATIVE / "precompile_manifest.json")
    check(manifest["selection_sha256"] == digest(selection_path.read_bytes())
          and selection["partition_sha256"] == census["partition_sha256"], "Historical scope binding")
    indexed = {r["id"]: r for r in manifest["actions"]}
    selected = {(a["seed"], a["offset"]): a for a in selection["actions"]}
    check(len(indexed) == len(selected) == 24, "Historical action count")
    environment = load(NATIVE / "environment.json")
    runtime = Path(environment["runtime"]["path"])
    statuses = []
    preobserved = set()
    for seed in census["per_seed"]:
        for row in seed["array_qualified"]:
            key = seed["seed"], row["offset"]
            action = selected.get(key)
            fields = {}
            action_id = f'{seed["seed"]}:{row["offset"]}:axis0'
            if action is not None:
                check(action["axis"] == row["axis"] == 0 and action["targets"] == row["target_count"]
                      and action["p1_sha256"] == row["variant_sha256"]
                      and action["sha256"] == seed["source_sha256"], "Current and archived plan binding")
                fields = historical_action(action, indexed[action["id"]], runtime, environment)
                action_id = action["id"]
                preobserved.add(key)
            statuses.append(assess(ActionEvidence("V2-01", action_id, Origin.NATIVE,
                preconditions=True, ast_identity=True, source_edit=True, standard_constraint=True, **fields)))
    check(preobserved == set(selected), "Historical selected actions not found in current census")
    return statuses


def location_review(frozen, index):
    case = next(c["oracle"] for c in frozen["cases"] if c["oracle"]["action"]["rule_id"] == "V2-06")
    s = Snapshot(case["action"]["source"], frozen["runtime"])
    node, = [i for i, n in enumerate(s.ast.nodes) if n.kind == K.CXX_UNARY_EXPR
             and n.location.offset == case["action"]["offset"]]
    operand = s.expressions.sizeof_expression(node)
    check(operand is not None, "Frozen sizeof operand")
    member = s.ast.peel(operand)
    field = s.reference(member, K.FIELD_DECL)
    word = s.lexical(operand)[0]
    check(word[0] == "(" and word[1] == s.span(operand)[0], "Opening operand range")
    offsets = [offset_after(case["edits"], p) for p in word[1:]]
    data = Path(case["variant"]).read_bytes()
    opening = anchor(case["variant"], data, offsets[0], offsets[0], offsets[1], "sizeof_operand_open")
    relation = case["view"]["targets"][0]
    check({a["offset"] for a in relation["anchors"]}.isdisjoint({opening["offset"]}), "Frozen anchors drift")
    rows = []
    for tool in ("gcc", "clang"):
        row = index["V2-06", "variant", tool]
        observed, = [d for d in row["observation"]["diagnostics"]
                     if d["severity"] in {"error", "fatal error"}]
        check(observed["byte_offset"] == opening["offset"], "Primary offset not opening parenthesis")
        rows.append({"compiler": tool, "diagnostic": observed, "strict": row["comparison"],
                     "content": row["content"], "related_locations": [
                         d for d in row["observation"]["diagnostics"] if d["severity"] == "note"
                     ]})
    return {"target": relation, "independent_legal_ast_operand": s.ast.location(operand),
            "independent_field_declaration": s.identity(field), "declaration_edit": case["edits"],
            "observed_open_parenthesis": opening, "observations": rows,
            "standards_location_status": "C11_DOES_NOT_REQUIRE_EXACT_CARET",
            "project_diagnosis": "REVIEW_REQUIRED", "compiler_defect_confirmation": "UNKNOWN",
            "freeze_modified": False}


def main(directory):
    census = load(directory / "native_census.json")
    fixtures, frozen, observations = fixture_rows()
    native = native_rows(census)
    actions = fixtures + native
    summary = {}
    for property_ in ("fixture_validation", "native_applicable", "oracle_replay_qualified",
                      "formal_experiment_eligible", "learning_feedback_eligible", "positive_feedback_eligible"):
        summary[property_] = sum(a[property_] for a in actions)
    save(directory / "action_assessments.json", {
        "summary": summary, "by_origin": Counter(a["origin"] for a in actions),
        "new_structure_augmented_actions": 0, "new_compiler_calls": 0,
        "historical_native_receipts_replayed": 48, "fixture_receipts_replayed": 32, "actions": actions,
    })
    save(directory / "v2_06_location_review.json", location_review(frozen, observations))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    main(parser.parse_args().directory.resolve())
