"""Freeze and build a legal-program-only corpus and profile its main-file AST."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
from itertools import combinations
import json
from pathlib import Path
from statistics import mean, median

from reassess_experiment_design import E, PROJECT, RUNTIME, toolchain
from clang import cindex
from edgm_second.ast_extract import main_file_nodes, parse_translation_unit
from edgm_second.c11_type_queries import qualifiers
from edgm_second.environment import probe_libclang, run_process
from edgm_second.native_array_analysis import type_fact
from edgm_second.source_edit import digest

ROOT = PROJECT.parent
OUT = E / "c11_corpus_and_independent_evaluation"
N = 48
ADMISSION = {"gcc15": "15.1.0", "clang22": "22.1.0"}
FLAGS = ["-std=c11", "-pedantic-errors", "-w", "-fsyntax-only"]
K = cindex.CursorKind
DECLARATIONS = {K.VAR_DECL, K.PARM_DECL, K.FIELD_DECL, K.TYPEDEF_DECL}
TRACKED_KINDS = {K.STRUCT_DECL, K.UNION_DECL, K.ENUM_DECL, K.COMPOUND_STMT, K.GOTO_STMT,
                 K.SWITCH_STMT, K.CASE_STMT, K.GENERIC_SELECTION_EXPR, K.STATIC_ASSERT}
STANDARD = {
    "generic": ["6.5.1.1", "6.7.10"],
    "atomic": ["6.7.2.4", "7.17.2.1", "7.17.7"],
    "vla": ["6.5.3.4", "6.7.6.2"],
    "alignment_thread": ["6.2.4", "6.7.1", "6.7.5"],
    "complex": ["6.2.5", "6.3.1.7"],
    "flexible": ["6.7.2.1"],
    "anonymous_designated": ["6.7.2.1", "6.7.9"],
    "compound": ["6.5.2.5", "6.7.9"],
}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def checked(path, sha):
    data = Path(path).read_bytes()
    if digest(data) != sha:
        raise ValueError(f"Identity mismatch: {path}")
    return data


def freeze():
    manifest = E / "stage7b/seed_generation_manifest.json"
    partition = E / "stage7b/seed_pool_partition.json"
    generation = read(manifest)
    historical = [r for group in read(partition)["groups"].values() for r in group]
    prior_profile = E / "experiment_design_reassessment/corpus.json"
    earlier = read(prior_profile)
    followup_profile = E / "c11_followup/corpus.json"
    forbidden = {int(row["seed_id"].rsplit("_", 1)[1]) for row in historical}
    forbidden.update(earlier["seeds"])
    forbidden.update(r["seed"] for r in read(followup_profile)["rows"])
    seeds = [
        int.from_bytes(hashlib.sha256(f"c11-legal-2026-12-11-v1/{i}".encode()).digest()[:4], "big")
        for i in range(N)
    ]
    if len(set(seeds)) != N or set(seeds) & forbidden or 0 in seeds:
        raise ValueError("The preregistered seed sequence overlaps historical inputs.")
    generator = generation["generator"]
    checked(generator, generation["generator_sha256"])
    tools = toolchain()
    for name, version in ADMISSION.items():
        t = tools[name]
        if t["status"] != "ok" or version not in t["version"]["stdout"].splitlines()[0]:
            raise ValueError(f"Required admission compiler unavailable: {name}")
    arms = {"default": [], "restricted": generation["flags"],
            "size": earlier["flags"]["size"], "types": earlier["flags"]["types"]}
    controls = {}
    for name, clauses in STANDARD.items():
        path = PROJECT / "c11_standard_controls" / f"{name}.c"
        controls[name] = {"source": str(path.relative_to(ROOT)), "sha256": digest(path.read_bytes()),
                          "n1570": clauses, "expect": "accepted in both C11 admission drivers"}
    OUT.mkdir(exist_ok=True)
    preflight = OUT / "corpus_preflight_plan.json"
    save(OUT / "corpus_plan.json", {
        "seeds": seeds, "sample_size_per_arm": N, "arms": arms, "controls": controls,
        "sampling": "First 32 SHA-256 bits in big endian; indices 0 through 47; paired seeds across arms.",
        "admission_settings": {"compilers": ADMISSION, "flags": FLAGS, "runtime": str(RUNTIME)},
        "generator": generator, "generator_sha256": generation["generator_sha256"],
        "libclang": probe_libclang(), "tools": tools,
        "runtime_sha256": digest((RUNTIME / "csmith.h").read_bytes()),
        "input_manifests": {str(p.relative_to(ROOT)): digest(p.read_bytes())
                            for p in [partition, manifest, prior_profile, followup_profile]},
        "analysis": {
            "timeout_seconds_generator": 90, "timeout_seconds_admission": 30, "workers": 4,
            "profile": "Existing main_file_nodes and type_fact, with a single-pass corpus counter; libclang error-free AST required.",
            "admission": "Require both exits 0, AST OK and source hash distinct from previous archives and current batch.",
            "denominators": "All preregistered outcomes retained; coverage on admitted distinct sources; comparisons paired on admitted seeds.",
            "metrics": "Size distribution, per-seed node/type/relationship counts, feature prevalence, within-arm presence Jaccard, paired occurrence gains/losses.",
            "feature_scope": "Profile counters except block_depth_max; presence is a structural proxy, not independent mechanisms.",
            "scope": "Generated original programs and positive standard controls only. Syntax and constraints; no linking, execution or diagnostic mutation.",
        },
        "protocol_amendment": {
            "original_plan_sha256": digest(preflight.read_bytes()) if preflight.exists() else None,
            "reason": "Large default units made full relationship graph construction too costly during preflight.",
            "scope": "Same seeds, arms, controls, and compiler checks. Count direct cursor bindings and types without building the full graph.",
        },
    })


def profile(path):
    tu = parse_translation_unit(path, RUNTIME)
    diagnostics = [{"severity": d.severity, "text": str(d)} for d in tu.diagnostics]
    counts = Counter()
    if any(d["severity"] >= cindex.Diagnostic.Error for d in diagnostics):
        return "AST_ERROR", counts, diagnostics
    depths = {}
    for node, parent in main_file_nodes(tu, path):
        kind = node.kind
        if kind == K.FUNCTION_DECL:
            counts["functions:" + ("definition" if node.is_definition() else "declaration_only")] += 1
        if kind in TRACKED_KINDS:
            counts[kind.name] += 1
        if kind in DECLARATIONS:
            typ = node.underlying_typedef_type if kind == K.TYPEDEF_DECL else node.type
            fact = type_fact(typ)
            counts["declaration:" + kind.name] += 1
            for layer in fact["levels"]:
                counts["type_layer:" + layer["kind"]] += 1
                for qualifier in qualifiers(layer):
                    counts["qualifier:" + qualifier] += 1
            if fact["rank"]:
                counts[f'array_rank:{fact["rank"]}'] += 1
            if kind == K.FIELD_DECL and node.is_bitfield():
                counts["bitfield"] += 1
        if kind.is_expression():
            counts["expr:" + kind.name] += 1
            counts["expr_type:" + node.type.get_canonical().kind.name] += 1
        if kind in {K.CALL_EXPR, K.DECL_REF_EXPR, K.MEMBER_REF_EXPR, K.TYPE_REF}:
            target = node.referenced
            if target is not None:
                counts[f"reference:{kind.name}:{target.kind.name}"] += 1
            if kind == K.CALL_EXPR:
                if not target or target.kind != K.FUNCTION_DECL:
                    counts["call:unresolved_direct_target"] += 1
                else:
                    file = target.location.file
                    bound = Path(file.name).resolve() if file else None
                    origin = ("main" if bound == path else "runtime" if bound and bound.is_relative_to(RUNTIME)
                              else "external" if bound else "unknown")
                    counts["call:direct:" + origin] += 1
        depth = depths.get(parent.hash, 0) if parent is not None else 0
        if kind == K.COMPOUND_STMT:
            depth += 1
            counts["block_depth_max"] = max(counts["block_depth_max"], depth)
        if depth:
            depths[node.hash] = depth
    return "OK", counts, diagnostics


def shape(counts):
    return {k for k, value in counts.items() if value and k != "block_depth_max"}


def describe(values):
    return {"min": min(values), "median": median(values), "max": max(values)} if values else None


def summarize(rows, arms):
    result = {}
    for name in arms:
        planned = [row for row in rows if row["group"] == name]
        accepted = [r for r in planned if r["accepted"]]
        features = [shape(r["counts"]) for r in accepted]
        jaccard = [len(a & b) / len(a | b) for a, b in combinations(features, 2) if a or b]
        nodes = Counter()
        for row in accepted:
            nodes.update({k: v for k, v in row["counts"].items() if k != "block_depth_max"})
        dimensions = {
            "lines": [r["lines"] for r in accepted],
            "functions": [r["counts"].get("functions:definition", 0) for r in accepted],
            "declarations": [sum(v for k, v in r["counts"].items() if k.startswith("declaration:")) for r in accepted],
            "expressions": [sum(v for k, v in r["counts"].items() if k.startswith("expr:")) for r in accepted],
            "block_depth": [r["counts"].get("block_depth_max", 0) for r in accepted],
            "profile_features": list(map(len, features)),
        }
        result[name] = {"planned": len(planned), "accepted": len(accepted),
                        "admission_rejections": Counter(r["reason"] for r in planned if not r["accepted"]),
                        "distributions": {k: describe(v) for k, v in dimensions.items()},
                        "feature_union_size": len(set().union(*features)),
                        "distinct_profile_sets": len({frozenset(x) for x in features}),
                        "mean_within_arm_presence_jaccard": mean(jaccard) if jaccard else None,
                        "presence": Counter(k for f in features for k in f), "count_totals": nodes}
    return result


def paired(rows, arms):
    baseline = {r["seed"]: r["counts"] for r in rows if r["accepted"] and r["group"] == "restricted"}
    result = {}
    for arm in set(arms) - {"restricted"}:
        pairs = [(baseline[r["seed"]], r["counts"]) for r in rows
                 if r["accepted"] and r["group"] == arm and r["seed"] in baseline]
        result[arm] = {
            "pairs": len(pairs),
            "feature_gained_seed_counts": Counter(k for a, b in pairs for k in shape(b) - shape(a)),
            "feature_lost_seed_counts": Counter(k for a, b in pairs for k in shape(a) - shape(b)),
            "feature_count_delta": describe([len(shape(b)) - len(shape(a)) for a, b in pairs]),
        }
    return result


def validate(path, row, plan, prior, standard=False):
    data = path.read_bytes()
    sha = digest(data)
    status, counts, diagnostics = profile(path)
    admission = {name: run_process([plan["tools"][name]["path"], *FLAGS, "-I", RUNTIME, path], 30)
                 for name in ADMISSION}
    reason = ("HISTORICAL_SOURCE_HASH" if not standard and sha in prior else
              "AST_NOT_OK" if status != "OK" else
              "COMPILER_REJECTED_OR_FAILED" if any(r["returncode"] != 0 for r in admission.values())
              else None)
    return {**row, "source": str(path.relative_to(ROOT)), "sha256": sha, "bytes": len(data),
            "lines": len(data.splitlines()), "ast_status": status, "counts": counts,
            "ast_diagnostics": diagnostics, "admission": admission, "reason": reason, "accepted": reason is None}


def generate(job, *, plan, prior, corpus):
    arm, seed = job
    proc = run_process([plan["generator"], "--seed", str(seed), *plan["arms"][arm]], 90)
    data = proc.pop("stdout").encode()
    row = {"group": arm, "seed": seed, "generation": proc}
    if proc["returncode"] != 0 or not data:
        return {**row, "accepted": False, "reason": "GENERATOR_FAILED"}
    path = corpus / f"{arm}-{seed}.c"
    with path.open("xb") as stream:
        stream.write(data)
    return validate(path, row, plan, prior)


def build():
    plan_path = OUT / "corpus_plan.json"
    plan_hash = digest(plan_path.read_bytes())
    p = read(plan_path)
    for rel, sha in p["input_manifests"].items():
        checked(ROOT / rel, sha)
    checked(p["generator"], p["generator_sha256"])
    checked(RUNTIME / "csmith.h", p["runtime_sha256"])
    for tool in ADMISSION:
        checked(p["tools"][tool]["path"], p["tools"][tool]["sha256"])
    if probe_libclang() != p["libclang"]:
        raise ValueError("libclang identity changed after freeze")
    partition = read(E / "stage7b/seed_pool_partition.json")
    prior = {x["sha256"] for group in partition["groups"].values() for x in group}
    prior.update(r["sha256"] for r in read(E / "experiment_design_reassessment/corpus.json")["rows"])
    prior.update(r["sha256"] for r in read(E / "experiment_factor_comparison/corpus_comparison.json")["default_runs"])
    prior.update(r["fixture"]["sha256"] for r in read(E / "c11_followup/corpus.json")["rows"])
    corpus = OUT / "corpus"
    corpus.mkdir()

    with ProcessPoolExecutor(max_workers=4) as pool:
        worker = partial(generate, plan=p, prior=prior, corpus=corpus)
        rows = []
        for result in pool.map(worker, [(arm, seed) for seed in p["seeds"] for arm in p["arms"]]):
            rows.append(result)
            if len(rows) % 24 == 0:
                print(f"Profiled {len(rows)} of {N * len(p['arms'])} planned generated sources", flush=True)
    multiplicity = Counter(r.get("sha256") for r in rows if r["accepted"])
    for row in rows:
        if row["accepted"] and multiplicity[row["sha256"]] > 1:
            row.update(accepted=False, reason="CURRENT_BATCH_DUPLICATE_HASH")
    controls = []
    for name, item in p["controls"].items():
        path = ROOT / item["source"]
        checked(path, item["sha256"])
        controls.append(validate(path, {"group": "standard_controls", "id": name, "n1570": item["n1570"]},
                                 p, prior, standard=True))
    checked(plan_path, plan_hash)
    save(OUT / "corpus_observations.json", {"plan_sha256": plan_hash, "generated": rows, "standard_controls": controls})
    save(OUT / "corpus_summary.json", {
        "plan_sha256": plan_hash, "groups": summarize(rows + controls, [*p["arms"], "standard_controls"]),
        "paired_vs_restricted": paired(rows, p["arms"]),
        "generator_calls": len(rows), "compiler_calls": sum(len(r.get("admission", {})) for r in rows + controls),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["freeze", "build"])
    {"freeze": freeze, "build": build}[parser.parse_args().step]()
