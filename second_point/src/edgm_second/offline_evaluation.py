"""Reproducible offline comparisons on frozen controls and synthetic rewards."""
import argparse
import json
import os
from pathlib import Path
import random
import statistics
import tempfile

from .environment import PROJECT, load_config
from .legal_semantic_features import (FIELDS, LegalFeatureContract, LegalFeatureMock,
                                      features_vector, project)
from .llm_provider import ChatProvider, FeatureCache, config_from_env
from .offline_bandit import OfflineLinUCB, reward_components

# Reference annotations come from inspection of these frozen source files,
# independently of model/provider output. They are not human defect labels.
CONTROLS = {
    "enum_array_bound.c": ["enum_array_bound"],
    "enum_assert.c": ["enum_static_assert"],
    "enum_case.c": ["enum_case"],
    "enum_initializer.c": ["enum_initializer"],
    "enum_shared_bound.c": ["enum_array_bound"],
    "switch_boundaries.c": [],
    "typedef_redeclaration.c": ["same_scope_compatible_typedef"],
    "unsigned_switch.c": ["nested_switch"],
}


def evaluate_features(provider, cache_dir, runtime):
    cache = FeatureCache(cache_dir, provider)
    rows, vectors = [], {}
    for name, reference in CONTROLS.items():
        payload = project(PROJECT / "legal_relation_controls" / name, runtime)
        receipt = cache.obtain(payload)
        repeat = cache.obtain(payload, repeat_id=1)
        cached = cache.obtain(payload)
        vector = features_vector(receipt["output"]) if receipt["status"] == "VALID" else None
        expected = [float(field in reference) for field in FIELDS]
        if vector is not None:
            vectors[name] = vector
        rows.append(dict(file=name, payload=payload, source_reference=reference,
                         model_evidence_kind=provider.kind, valid=vector is not None,
                         matched_fields=sum(a == b for a, b in zip(vector, expected)) if vector is not None else None,
                         cache_replay=cached == receipt,
                         independent_repeat_equal=(repeat["output"] == receipt["output"])
                         if repeat["status"] == receipt["status"] == "VALID" else None,
                         cache_key=receipt["cache_key"], status=receipt["status"]))
    return dict(rows=rows, requests=cache.requests, hits=cache.hits), vectors


POLICIES = ("Random", "LinUCB", "Mock semantic features", "LinUCB + Mock semantic features")


def simulate(vectors, seed, rounds=300):
    """Common synthetic counterfactual table, with the selected reward revealed online to each learner."""
    world = random.Random(seed)
    random_policy = random.Random(seed + 10000)
    models = {
        POLICIES[1]: OfflineLinUCB(2, alpha=.65, seed=seed),
        POLICIES[2]: OfflineLinUCB(1 + len(FIELDS), alpha=.65, seed=seed),
        POLICIES[3]: OfflineLinUCB(2 + len(FIELDS), alpha=.65, seed=seed),
    }
    obtained = {name: [] for name in POLICIES}
    diagnostic_counts = dict.fromkeys(POLICIES, 0)
    for t in range(rounds):
        raw, semantic, fused, outcomes = {}, {}, {}, {}
        for action, values in vectors.items():
            scalar = world.random()
            # Only the simulator knows this artificial probability.
            prob = .08 + .45 * scalar + .33 * (values[0] + values[-1])
            truth = world.random() < prob
            counters = dict(prior_visits=world.randrange(7), agreeing=world.randrange(1, 4), observations=3)
            result = reward_components("CONFIRMED_DEFECT" if truth else "MATCH",
                                       parse_ok=True, defect_id=f"sim:{seed}:{t}:{action}", **counters)
            raw[action], semantic[action], fused[action] = [1, scalar], [1, *values], [1, scalar, *values]
            outcomes[action] = result
        chosen = random_policy.choice(list(vectors))
        obtained["Random"].append(outcomes[chosen]["reward"])
        diagnostic_counts["Random"] += outcomes[chosen]["D"]
        for name, contexts in zip(POLICIES[1:], (raw, semantic, fused)):
            selected = models[name].choose(contexts)
            result = outcomes[selected]
            models[name].update(contexts[selected], result["reward"])
            obtained[name].append(result["reward"])
            diagnostic_counts[name] += result["D"]
    return {name: dict(mean_reward=statistics.mean(values),
                       first_50=statistics.mean(values[:50]),
                       last_50=statistics.mean(values[-50:]),
                       synthetic_positive_actions=int(diagnostic_counts[name]))
            for name, values in obtained.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--provider", choices=("mock", "api"), default="mock")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("choose a new output path")
    if args.provider == "api":
        configuration = config_from_env()
        configuration["explicit_output_contract"] = True
        provider = ChatProvider(configuration, os.environ.get("LLM_API_KEY", ""),
                                contract=LegalFeatureContract())
    else:
        provider = LegalFeatureMock()
    with tempfile.TemporaryDirectory(prefix="edgm-feature-cache-") as temp:
        features, vectors = evaluate_features(provider, args.cache_dir or Path(temp),
                                              load_config()["runtime"])
    result = dict(features=features, provider=provider.identity(), semantic_fields=FIELDS,
                  evidence_kind="OFFLINE_FROZEN_LEGAL_CONTROLS",
                  independent_real_accuracy=None, real_discovery_gain=None)
    if args.provider == "mock":
        if set(vectors) != set(CONTROLS):
            raise ValueError("synthetic comparison requires all fixed feature vectors")
        seeds = list(range(100, 110))
        runs = {seed: simulate(vectors, seed) for seed in seeds}
        result["synthetic"] = dict(evidence_kind="SYNTHETIC_REWARDS", seeds=seeds, rounds=300,
                                   runs=runs, means={name: {
            metric: statistics.mean(run[name][metric] for run in runs.values())
            for metric in next(iter(runs.values()))[name]} for name in POLICIES})
        result["reward_fixtures"] = {
            status: reward_components(status, parse_ok=ok, prior_visits=3,
                                      agreeing=2, observations=3, defect_id="synthetic",
                                      seen_defects=seen)
            for status, ok, seen in (("MATCH", True, ()), ("UNKNOWN", True, ()),
                                      ("MISMATCH", True, ()), ("CONFIRMED_DEFECT", True, ()))
        }
        result["reward_fixtures"]["REPEATED_CONFIRMED_DEFECT"] = reward_components(
            "CONFIRMED_DEFECT", parse_ok=True, prior_visits=3, agreeing=2,
            observations=3, defect_id="synthetic", seen_defects={"synthetic"})
        result["reward_fixtures"]["PARSE_FAILURE"] = reward_components(
            "CONFIRMED_DEFECT", parse_ok=False, prior_visits=3, agreeing=2, observations=3)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
