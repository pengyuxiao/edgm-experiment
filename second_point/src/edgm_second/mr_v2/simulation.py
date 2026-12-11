"""An isolated contextual-bandit benchmark using no compiler feedback."""
from collections import Counter
from math import sqrt
import random
from types import SimpleNamespace

from ..linucb import LinUCB, SharedLinearModel, SYNTHETIC
from ..source_edit import digest
from .advisory import SCHEMA as ADVISORY_SCHEMA, accept, request
from .decision_context import SCHEMA as CONTEXT_SCHEMA
from .integration import canonical

SCHEMA = "mr-v2-simulated-bandit-v1"
RULES = tuple(f"V2-{i:02d}" for i in range(1, 9))
POLICIES = ("random", "beta-ts", "linucb", "advisory-linucb")


def pool():
    rows = []
    for s in range(8):
        for arm, rule in enumerate(RULES):
            for local in (0, 1):
                position = 100 + 2 * arm + local
                strong = (s + arm + local) % 2
                data = {"seed_id": f"SIM-{s:02d}", "mr_id": rule, "position_id": position}
                facts = {"dependency": {"scope": "SIMULATED", "cross_node": bool(strong)},
                         "position_role": "synthetic-alternative" if local else "synthetic-first"}
                row = {**data, "schema": CONTEXT_SCHEMA, "facts": facts,
                       "context_sha256": digest(canonical({"action": data, "facts": facts})),
                       "action_id": digest(canonical(data)),
                       "semantic_context_signature": f"{rule}/{strong}/{local}",
                       "features": [1., float(strong), float(local)] + [float(j == arm) for j in range(8)],
                       "simulation_available": (s, arm, local) not in {(0, 0, 0), (6, 5, 1)},
                       "eligible_for_training": False}
                rows.append(row)
    return rows


def hidden_outcomes(rows, scenario, seed):
    if scenario not in {"context_linked", "context_neutral", "reversed_prior", "interaction_only"}:
        raise ValueError("UNKNOWN_SIMULATION_SCENARIO")
    result = {}
    for row in rows:
        key = f"{scenario}/{seed}/{row['action_id']}".encode()
        draw = int(digest(key)[:16], 16) / 2**64
        probability = .80 if row["features"][1] else .20
        if scenario == "context_neutral":
            probability = .50
        elif scenario == "reversed_prior":
            probability = .20 if row["features"][1] else .80
        elif scenario == "interaction_only":
            probability = .80 if row["features"][1] != row["features"][2] else .20
        result[row["action_id"]] = float(draw < probability)
    return result


def advisory_prior(rows):
    model = SharedLinearModel(len(rows[0]["features"]))
    receipts = []
    for row in rows:
        req = request(row, model="deterministic-structure-heuristic-v1", mode="SIMULATED")
        # Independent handcrafted input signal, not the hidden outcome or a model invocation.
        estimate = .60 if row["facts"]["dependency"]["cross_node"] else .40
        raw = canonical({"schema": ADVISORY_SCHEMA, "model": req["model"], "identity": req["identity"],
                         "fact_refs": ["dependency"], "explanation": "Simulated structural signal",
                         "prior": estimate})
        accepted = accept(req, row, raw)
        model.update(row["features"], accepted["bound"]["prior"])
        receipts.append(accepted["response_sha256"])
    return model.coefficients(), digest(canonical(receipts))


def run(policy, rows, outcomes, *, budget, seed, scenario, ts):
    """Use the same frozen actions, budget and hidden outcome table for each arm."""
    if policy not in POLICIES:
        raise ValueError("UNKNOWN_SIMULATION_POLICY")
    if not all(r.get("seed_id", "").startswith("SIM-") and r.get("eligible_for_training") is False
               and r.get("facts", {}).get("dependency", {}).get("scope") == "SIMULATED" for r in rows):
        raise ValueError("SIMULATED_ACTIONS_REQUIRED")
    if set(outcomes) != {r["action_id"] for r in rows} or any(v not in (0.0, 1.0) for v in outcomes.values()):
        raise ValueError("INVALID_SIMULATED_OUTCOME_TABLE")
    eligible = [r for r in rows if r["simulation_available"] is True]
    if len({r["action_id"] for r in eligible}) != len(eligible) or not 0 < budget <= len(eligible):
        raise ValueError("INVALID_SIMULATION_POOL")
    available = {r["action_id"]: r for r in eligible}
    rng = random.Random(seed)
    run_id = f"{SCHEMA}/{scenario}/{policy}/{seed}"
    learner = None
    prior_hash = None
    if policy.startswith("linucb") or policy == "advisory-linucb":
        prior, prior_hash = advisory_prior(eligible) if policy == "advisory-linucb" else (None, None)
        features = {r["action_id"]: r["features"] for r in eligible}
        learner = LinUCB(seed, features, {"schema_version": SCHEMA, "dimension": len(eligible[0]["features"])},
                         run_id, evidence_kind=SYNTHETIC, theta_prior=prior)
    elif policy == "beta-ts":
        arms = sorted({r["mr_id"] for r in eligible})
        arm_state = ts["new_beta_state"](arms)
    initial = learner.snapshot() if learner else None
    trace, visits = [], Counter()
    for _ in range(budget):
        if learner:
            choice = learner.choose([SimpleNamespace(**r) for r in available.values()])
            row = available.pop(choice.action_id)
        elif policy == "beta-ts":
            available_arms = {r["mr_id"] for r in available.values()}
            filtered = {**arm_state, "arms": {k: v for k, v in arm_state["arms"].items() if k in available_arms}}
            arm, = ts["beta_topk"](filtered, 1, rng)
            row = rng.choice([r for r in available.values() if r["mr_id"] == arm])
            available.pop(row["action_id"])
        else:
            row = available.pop(rng.choice(list(available)))
        action = row["action_id"]
        value = outcomes[action]
        signature = row["semantic_context_signature"]
        n = visits[signature]
        e = 1 / sqrt(1 + n)
        feedback = {"evidence_kind": SYNTHETIC, "run_id": run_id, "action_id": action,
                    "semantic_context_signature": signature, "prior_context_visit_count": n,
                    "reward_eligible": True, "defect_reward": value, "exploration_reward": e,
                    "joint_reward": .8 * value + .2 * e, "eligible_anomaly_signatures": []}
        if learner:
            learner.observe(feedback)
        elif policy == "beta-ts":
            ts["beta_update"](arm_state, [row["mr_id"]], value)
        visits[signature] += 1
        trace.append({"action_id": action, "seed_id": row["seed_id"], "mr_id": row["mr_id"],
                      "position_id": row["position_id"], "feedback": feedback,
                      "decision": learner.last_decision["selected"] if learner else None})
    return {"run_id": run_id, "evidence_kind": SYNTHETIC, "policy": policy, "scenario": scenario,
            "seed": seed, "budget": budget, "simulated_score": sum(t["feedback"]["defect_reward"] for t in trace),
            "distinct_contexts": len(visits), "distinct_mrs": len({t["mr_id"] for t in trace}),
            "advisory_receipts_sha256": prior_hash, "trace": trace,
            "initial_model": initial, "final_state": learner.snapshot() if learner else
            {"rng_state": rng.getstate(), "arm_state": arm_state if policy == "beta-ts" else None}}
