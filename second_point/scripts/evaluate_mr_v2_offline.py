"""Research evaluator for archived diagnostics and explicitly synthetic decisions."""
import argparse
from collections import Counter, defaultdict
from math import isclose, sqrt
from pathlib import Path
import runpy
from statistics import mean
from types import SimpleNamespace

from validate_mr_v2_method import load, save

from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_content_v2 import review_bound
from edgm_second.diagnostic_parser import VERSIONS, parse
from edgm_second.environment import PROJECT
from edgm_second.joint_reward import RewardLogicHarness
from edgm_second.linucb import LinUCB, SYNTHETIC
from edgm_second.mr_v2.array_use_impact import parent_dependency
from edgm_second.mr_v2.integration import canonical
from edgm_second.mr_v2.simulation import POLICIES, pool, run
from edgm_second.source_edit import digest

BASE = PROJECT / "evidence"
PILOT = BASE / "mr_v2_pilot"
HISTORICAL = BASE / "mr_v2_integration"

# Labels are assigned to deliberately changed observations, not obtained from the parser.
# The frozen Oracle payloads are never changed.
CASES = (
    ("S01", "V2-07", "gcc", "normal", "expression in static assertion is not constant",
     0, None, "CORRECT", "OBSERVED"),
    ("S02", "V2-07", "gcc", "category", "'sizeof' applied to a bit-field",
     0, "TARGET_CATEGORY_MISMATCH", "UNKNOWN", "OBSERVED"),
    ("S03", "V2-07", "clang", "position", "static assertion expression is not an integral constant expression",
     1, "TARGET_LOCATION_MISMATCH", "CORRECT", "OBSERVED"),
    ("S04", "V2-03", "gcc", "content", "incompatible type for argument 1 of 'different_function'",
     0, None, "INCORRECT", "OBSERVED"),
    ("S05", "V2-07", "gcc", "missing", "",
     0, "MISSING_TARGET_DIAGNOSTIC", None, "UNKNOWN"),
    ("S06", "V2-07", "clang", "unknown_wording", "non-calibrated diagnostic wording",
     0, "TARGET_CATEGORY_MISMATCH", "UNKNOWN", "OBSERVED"),
    ("S07", "V2-07", "gcc", "unbound_coordinate", "error: expression in static assertion is not constant",
     0, "UNPARSED_DIAGNOSTIC", "UNKNOWN", "OBSERVED"),
    ("S08", "V2-08", "gcc", "equivalent_type_spelling",
     "'_Generic' selector of type 'long int' is not compatible with any association",
     0, None, "UNKNOWN", "OBSERVED"),
    ("S09", "V2-08", "gcc", "wrong_type_inside_unclosed_spelling_model",
     "'_Generic' selector of type 'int' is not compatible with any association",
     0, None, "UNKNOWN", "OBSERVED"),
)


def assess(plan, text, compiler, returncode):
    path = plan["variant"]
    source = Path(path).read_bytes()
    if digest(source) != plan["variant_sha256"]:
        raise ValueError("SOURCE_IDENTITY_CHANGED")
    process = {"stderr": text, "status": "nonzero" if returncode else "ok", "returncode": returncode}
    observation = parse(process, compiler, VERSIONS[compiler], plan["action_id"],
                        sources={path: source}, rule_set="stage7a-c11-v1")
    view = plan["view"]
    comparison = compare(view, observation)
    facts = {key: {"expected": value, "proven": True, "reference": plan["action_id"],
                   "exhaustive": key not in {"actual_type", "formal_type", "control_type"}}
             for key, value in plan["content_facts"].items()}
    evidence = {"path": path, "source_sha256": plan["variant_sha256"],
                "targets": view["targets"], "facts": facts}
    errors = [d for d in observation["diagnostics"] if d["severity"] in {"error", "fatal error"}]
    return {"normative_diagnostic_observation": "OBSERVED" if errors else "UNKNOWN",
            "strict": comparison["status"], "anomaly_types": comparison["anomaly_types"],
            "category_unresolved": comparison["unknown_categories"],
            "exact_location_edges": sum(bool(edge["location_targets"]) for edge in comparison["edges"]),
            "content": [review_bound(d, evidence, source)["status"] for d in errors]}


def compare_diagnostics():
    pilot = load(PILOT / "frozen_pilot.json")["oracle_rows"]
    historic = {x["oracle"]["action"]["rule_id"]: x["oracle"]
                for x in load(HISTORICAL / "frozen_plan.json")["cases"]}
    fixtures = []
    for ident, mr, compiler, scenario, message, shift, anomaly, content, normative in CASES:
        plan = pilot[0] if mr == "V2-07" else historic[mr]
        target, = plan["view"]["targets"]
        # V2-07 uses the operand; V2-03 uses the actual argument; V2-08 uses the cast.
        point = next(a for a in target["anchors"] if a["role"] == {
            "V2-07": "assertion_operand", "V2-03": "argument", "V2-08": "cast"}[mr])
        source = plan["variant"]
        text = (f'{source}:{point["line"]}:{point["column"] + shift}: error: {message}\n'
                if message and scenario != "unbound_coordinate" else message)
        result = assess(plan, text, compiler, int(bool(message)))
        expected = {"project_anomaly": anomaly, "content": content,
                    "normative_diagnostic_observation": normative}
        actual = result["anomaly_types"]
        if (anomaly not in actual if anomaly is not None else result["strict"] != "NORMAL"):
            raise ValueError(f"DIAGNOSTIC_COMPARATOR_REGRESSION:{ident}")
        if result["content"] != ([content] if content is not None else []) or                 result["normative_diagnostic_observation"] != normative:
            raise ValueError(f"DIAGNOSTIC_DIMENSION_REGRESSION:{ident}")
        fixtures.append({"id": ident, "origin": "RESEARCHER_AUTHORED_TEXT_FIXTURE",
                         "compiler_format": compiler, "raw_text": text, "scenario": scenario,
                         "oracle_id": plan["action_id"], "expected": expected, "result": result})
    stored = [q for q in load(HISTORICAL / "observations.json")
              if q["role"] == "variant" and q["mr"] in {"V2-03", "V2-06", "V2-08"}]
    archive = []
    for q in stored:
        result = assess(historic[q["mr"]], q["process"]["stderr"], q["compiler"], q["process"]["returncode"])
        if result["strict"] != q["comparison"]["status"] or                 result["content"] != [c["status"] for c in q["content"]]:
            raise ValueError("HISTORIC_RESULT_DRIFT")
        archive.append({"mr": q["mr"], "compiler": q["compiler"], "result": result})
    return {"fixtures": fixtures, "historic_real_receipts": archive,
            "real_pilot_independent_human_labels": 0, "new_compiler_calls": 0,
            "historic_sha256": digest((HISTORICAL / "observations.json").read_bytes())}


def impact_axes():
    frozen = load(PILOT / "native_impact.json")
    rows = []
    for action in frozen["rows"]:
        for site in action["sites"]:
            rows.append({"source": action["seed"], "declaration_offset": action["declaration"]["offset"],
                         "reference_range": site["reference"], "terminal_range": site["terminal"],
                         **parent_dependency(site["parent"])})
    if len(rows) != 515:
        raise ValueError("IMPACT_DENOMINATOR_CHANGED")
    return {"frozen_sha256": digest((PILOT / "native_impact.json").read_bytes()), "rows": rows,
            "normal_result_type": dict(Counter(r["normal_result_type"] for r in rows)),
            "operand_obligation": dict(Counter(r["operand_obligation"] for r in rows))}


def probability(row, environment):
    strong, local = row["features"][1:3]
    if environment == "null":
        return .5
    if environment == "rare_context":
        return .11 if strong else .01
    if environment == "arm_only":
        return .8 if row["mr_id"] in {"V2-01", "V2-03"} else .2
    if environment == "context_linear":
        return .8 if strong else .2
    if environment == "opposite_context":
        return .2 if strong else .8
    if environment == "nonlinear_context":
        return .8 if strong != local else .2
    raise ValueError("UNKNOWN_TEACHING_ENVIRONMENT")


def update_check():
    feature = {"left": [1., 0.], "right": [0., 1.]}
    schema = {"schema_version": "hand-check-v1", "dimension": 2}
    learner = LinUCB(1, feature, schema, "hand-check-v1", evidence_kind=SYNTHETIC)
    action = SimpleNamespace(action_id="left", semantic_context_signature="left")
    learner.choose([action])
    learner.observe({"run_id": learner.run_id, "evidence_kind": SYNTHETIC, "action_id": "left",
                     "semantic_context_signature": "left", "prior_context_visit_count": 0,
                     "reward_eligible": True, "defect_reward": 1., "exploration_reward": 1.,
                     "joint_reward": 1., "eligible_anomaly_signatures": []})
    snapshot = learner.snapshot()
    if snapshot["A"] != [[2., 0.], [0., 1.]] or snapshot["b"] != [1., 0.] or             not isclose(snapshot["theta"][0], .5) or snapshot["model_update_count"] != 1:
        raise ValueError("TEACHING_RIDGE_UPDATE_MISMATCH")
    mu, u = learner.model.score_context(feature["left"])
    if not isclose(mu, .5) or not isclose(u, 1 / sqrt(2)):
        raise ValueError("TEACHING_UCB_MISMATCH")
    harness = RewardLogicHarness()
    events = [harness.consume("left", ["toy-sig"]), harness.consume("left", ["toy-sig"]),
              harness.consume("left", ["toy-unverified"], valid=False), harness.consume("left")]
    if [e["defect_reward"] for e in events] != [1., .2, None, 0.] or not isclose(
            events[-1]["exploration_reward"], 1 / sqrt(3)):
        raise ValueError("TEACHING_REWARD_GATE_MISMATCH")
    return {"A": snapshot["A"], "b": snapshot["b"], "theta": snapshot["theta"],
            "left_mean": mu, "left_uncertainty": u, "reward_logic_fixtures": events}


def sensitivity():
    rows = pool()
    ts = runpy.run_path(str(PROJECT.parent / "scripts/52_ts_state.py"))
    traces = []
    grouped = defaultdict(list)
    environments = ("null", "rare_context", "arm_only", "context_linear", "opposite_context", "nonlinear_context")
    for environment in environments:
        for seed in range(3101, 3111):
            # A common draw for the same action/seed permits paired comparisons across environments.
            outcomes = {r["action_id"]: float(
                int(digest(f'sensitivity-v1/{seed}/{r["action_id"]}'.encode())[:16], 16) / 2**64
                < probability(r, environment)) for r in rows}
            for policy in POLICIES:
                result = run(policy, rows, outcomes, budget=24, seed=seed, scenario=environment, ts=ts)
                trace = result["trace"]
                selected = {a["action_id"] for a in trace}
                summary = {"environment": environment, "seed": seed, "policy": policy,
                           "outcomes_sha256": digest(canonical(outcomes)), "actual_teaching_positives": result["simulated_score"],
                           "expected_teaching_positives_of_selected_actions": sum(
                               probability(r, environment) for r in rows
                               if r["action_id"] in selected),
                           "contexts": result["distinct_contexts"], "mrs": result["distinct_mrs"],
                           "trace_sha256": digest(canonical(trace)),
                           "model_updates": result["final_state"].get("model_update_count")}
                traces.append(summary)
                grouped[environment, policy].append(summary)
    means = [{"environment": e, "policy": p, "mean_positives": mean(x["actual_teaching_positives"] for x in g),
              "mean_expected_positives": mean(x["expected_teaching_positives_of_selected_actions"] for x in g)}
             for (e, p), g in grouped.items()]
    return {"origin": "DETERMINISTIC_SYNTHETIC_ONLY", "available": sum(r["simulation_available"] for r in rows),
            "budget": 24, "rows": traces, "means": means, "hand_update": update_check(),
            "real_rewards": 0, "llm_calls": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("stage", choices=("diagnostics", "impact", "sensitivity"))
    args = parser.parse_args()
    fn = {"diagnostics": compare_diagnostics, "impact": impact_axes, "sensitivity": sensitivity}[args.stage]
    save(args.output, fn())
