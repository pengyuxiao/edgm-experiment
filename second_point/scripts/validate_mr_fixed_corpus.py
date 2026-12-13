"""Run the existing 27 fixed C11 controls alone and on one pinned CsmithEdge seed."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from edgm_second.environment import inspect_environment, load_config, run_process
from edgm_second.mr_v2.integration import FLAGS, verify_target_identity
from edgm_second.mr_v3.integration import adapter, prepare, verify
from edgm_second.mr_v3.quality import archived_claims, extract_claims, judge, prepare_quality
from edgm_second.source_edit import digest
from mr_v2.test_mr_v3_strict_review import historical_plans
from audit_mr_v3_native_applicability import ProfileSnapshot, structure
from prepare_legal_corpus import admission, admission_flags, prepare as diversify
from mr_v2.legal_fragment import seed_prefix_facts, stage_relation_control
from validate_mr_v3 import BASE, RUNTIME, encode, load

PAIR = "pair_0001"
RULES = {f"V2-{n:02}" for n in range(1, 25)} | {f"V3-{n:02}" for n in range(1, 4)}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def archive_inputs():
    path = BASE / "mr_v3_validation/results.json"
    fixed = load(path)["fixed_pairs"]["frozen"]["cases"]
    controls = [*historical_plans(), *((case["plan"], case["P0"].encode(), case["P1"].encode())
                                     for case in fixed.values())]
    require(len(controls) == len(RULES) and {p["action"]["rule_id"] for p, _, _ in controls} == RULES,
            "FIXED_RULE_DENOMINATOR_CHANGED")
    for plan, p0, p1 in controls:
        require(digest(p0) == plan["action"]["source_sha256"] and digest(p1) == plan["variant_sha256"],
                f"FROZEN_CONTROL_IDENTITY_CHANGED:{plan['action']['rule_id']}")
    return sorted(controls, key=lambda item: item[0]["action"]["rule_id"])


def load_toolchains():
    env = inspect_environment(load_config())
    require(env["ready"], "REQUIRED_TOOLCHAIN_NOT_READY")
    frozen = load(BASE / "mr_v2_integration/frozen_plan.json")
    drivers = {}
    for name, driver in env["compilers"].items():
        sha = digest(Path(driver["path"]).read_bytes())
        require(sha == frozen["drivers"][name]["sha256"], f"FROZEN_DRIVER_CHANGED:{name}")
        drivers[name] = {"path": driver["path"], "version": driver["expected_version"],
                         "version_text": driver["version"], "sha256": sha}
    model_path = BASE / "stage9c/target_profile.json"
    require(digest(model_path.read_bytes()) == frozen["target_profile_sha256"], "TARGET_PROFILE_CHANGED")
    model = load(model_path)
    width = dict(profile=model["profile"], current_identity=model["identity"], bound_identity=model["identity"])
    verify_target_identity(width, RUNTIME)
    return env, drivers, width


def seed(work, env, pair_id=PAIR):
    paired = BASE / "paired_legal_corpus"
    stored = load(paired / "plan.json")
    pair, = [item for item in load(paired / "pairs.json") if item["id"] == pair_id]
    runtime_hash = digest((RUNTIME / "csmith.h").read_bytes())
    expected_archive = load(BASE / "mr_corpus_engineering.json")["archive_sha256"]
    require(runtime_hash == stored["runtime_sha256"], "FROZEN_RUNTIME_CHANGED")
    archive = paired / "sources.tar.gz"
    require(digest(archive.read_bytes()) == expected_archive, "FROZEN_SOURCE_ARCHIVE_CHANGED")
    with tarfile.open(archive) as tar:
        original = tar.extractfile(pair["original"]).read()
    require(digest(original) == pair["original_sha256"], "ARCHIVED_CSMITH_INPUT_CHANGED")
    generator = Path(stored["generator"])
    require(digest(generator.read_bytes()) == stored["generator_sha256"], "FROZEN_GENERATOR_CHANGED")
    command = [generator, "--seed", str(pair["csmith_seed"]), *stored["flags"]]
    generation = run_process(command, 90)
    regenerated = generation.pop("stdout").encode()
    require(generation["status"] == "ok" and regenerated == original, "ARCHIVED_CSMITH_REGENERATION_MISMATCH")
    source, enriched = (work / name for name in ("S.c", "diversified.c"))
    source.write_bytes(original)
    growth = diversify(source, enriched, pair["expansion_seed"], strict=True, environment=env)
    require(growth["status"] == "ACCEPTED" and growth["sha256"] == pair["enriched_sha256"],
            "ARCHIVED_LEGAL_DIVERSIFICATION_MISMATCH")
    del growth["environment"]
    return enriched, {"pair": pair, "archive_sha256": expected_archive,
                      "generator_sha256": stored["generator_sha256"], "runtime_sha256": runtime_hash,
                      "generation": generation, "diversification": growth}


def plan_cases(work, parent, parent_record, width, *, rules=RULES, arms=("standalone", "augmented")):
    base = parent.read_bytes()
    base_facts = seed_prefix_facts(parent, RUNTIME, len(base))
    _, _, before = structure(ProfileSnapshot(parent))
    cases = {}
    for original, control, expected in archive_inputs():
        action = original["action"]
        rid = action["rule_id"]
        if rid not in rules:
            continue
        for arm in arms:
            key = f"{rid}-{arm}"
            p0, p1 = (work / f"{key}-{name}.c" for name in ("P0", "P1"))
            relation = None
            if arm == "augmented":
                relation = stage_relation_control(parent, p0, control, RUNTIME, prefix_facts=base_facts)
            else:
                p0.write_bytes(control)
            start = relation["fragment_start"] if relation else 0
            if relation:
                relation["rule"] = rid
                relation["rule_role"] = adapter(rid)[1][1]
                relation["site_offset"] = start + action["offset"]
                snapshot = ProfileSnapshot(p0)
                _, _, after = structure(snapshot)
                relations = after[rid]
                matching = [count for i, count in relations.items()
                            if snapshot.ast.nodes[i].location.offset == relation["site_offset"]]
                require(len(matching) == 1, f"TARGET_RELATION_NOT_OBSERVED:{key}")
                relation["related_sites_before"] = len(before[rid])
                relation["related_sites_after"] = len(relations)
                relation["relations_at_control_site"] = matching[0]
            kwargs = {"target": width} if rid == "V2-05" else {}
            if relation:
                kwargs.update(runtime_header_sha256=parent_record["runtime_sha256"])
            current, variant = prepare(rid, p0, RUNTIME, start + action["offset"], p1, **kwargs)
            require(variant is not None, f"FIXED_SITE_REFUSED:{key}:{current}")
            require(variant == p0.read_bytes()[:start] + expected, f"FIXED_PAIR_CHANGED:{key}")
            require(current["standard"]["diagnostic_obligation"] == original["standard"]["diagnostic_obligation"],
                    f"STANDARD_DUTY_CHANGED:{key}")
            require(verify(current, RUNTIME, variant, target=kwargs.get("target")), f"ORACLE_REPLAY_FAILED:{key}")
            if relation:
                # The actual MR proof on the staged source must bind the expected relationship
                # and produce the frozen semantic outcome without touching the seed prefix.
                require(all(edit["start"] >= start for edit in current["edits"]), f"SEED_PREFIX_EDITED:{key}")
                relation["local_rule_status"] = current["status"]
                relation["bindings"] = current["bindings"]
            p1.write_bytes(variant)
            cases[key] = dict(rule=rid, arm=arm, augmentation=relation,
                              P0=p0.read_text(), P1=variant.decode(), plan=current,
                              policy=prepare_quality(current, p0.read_bytes(), variant))
    return cases


def verify_frozen_sources(sealed, path, case):
    require(path.read_bytes() == sealed, "PRECOMPILER_ORACLE_CHANGED")
    plan = case["plan"]
    p0, p1 = (Path(plan["action"]["source"]), Path(plan["variant"]))
    require(digest(p0.read_bytes()) == plan["action"]["source_sha256"]
            and digest(p1.read_bytes()) == plan["variant_sha256"], "PRECOMPILER_SOURCE_CHANGED")
    return p0, p1


def summarize(cases, rows):
    summary = {}
    for arm in ("standalone", "augmented"):
        selected = [row for row in rows if cases[row["case"]]["arm"] == arm]
        evaluated = [row["evaluation"] for row in selected if "evaluation" in row]
        summary[arm] = dict(controls=len(selected),
                            strict_legal_controls=sum(row["P0"]["status"] == "ok" for row in selected),
                            P1_observations=len(evaluated),
                            **{key: dict(Counter(r[key] for r in evaluated)) for key in
                               ("category", "position_outcome", "content", "standard_outcome")})
    return summary


def execute(work):
    env, drivers, width = load_toolchains()
    parent, origin = seed(work, env)
    cases = plan_cases(work, parent, origin, width)
    return observe_cases(work, cases, origin, env, drivers)


def observe_cases(work, cases, origin, env, drivers):
    frozen = dict(drivers=drivers, cases=cases, P1_flags=[*FLAGS, "-I", str(RUNTIME)],
                  P0_flags=admission_flags(RUNTIME, True), origin=origin, content_reader="current")
    sealed = encode(frozen)
    path = work / "precompiler.json"
    path.write_bytes(sealed)
    rows = []
    for key, case in sorted(load(path)["cases"].items()):
        p0, p1 = verify_frozen_sources(sealed, path, case)
        controls = admission(p0, env, strict=True)
        for compiler, driver in drivers.items():
            row = dict(case=key, compiler=compiler, P0=controls[compiler])
            if row["P0"]["status"] == "ok":
                verify_frozen_sources(sealed, path, case)
                receipt = run_process([driver["path"], *frozen["P1_flags"], p1], 20)
                row.update(P1=receipt, evaluation=judge(case["plan"], case["policy"], p1.read_bytes(),
                                                       receipt, compiler, driver["version"]))
            rows.append(row)
    return dict(frozen=frozen, precompiler_sha256=digest(sealed), receipts=rows,
                summary=summarize(cases, rows), independent_accuracy=None, confirmed_new_defects=0)


def replay(saved, *, rules=RULES, arms=("standalone", "augmented")):
    frozen = saved["frozen"]
    require(digest(encode(frozen)) == saved["precompiler_sha256"], "PRECOMPILER_ORACLE_CHANGED")
    cases = frozen["cases"]
    require(set(cases) == {f"{rule}-{arm}" for rule in rules for arm in arms},
            "FIXED_RULE_DENOMINATOR_CHANGED")
    keys = [(row["case"], row["compiler"]) for row in saved["receipts"]]
    require(len(keys) == len(set(keys)) and set(keys) == {(case, name) for case in cases for name in frozen["drivers"]},
            "MISSING_OR_DUPLICATE_COMPILER_RECEIPT")
    for row in saved["receipts"]:
        case = cases[row["case"]]
        plan = case["plan"]
        driver = frozen["drivers"][row["compiler"]]
        p0, p1 = case["P0"].encode(), case["P1"].encode()
        require(digest(p0) == plan["action"]["source_sha256"] and digest(p1) == plan["variant_sha256"],
                "PRECOMPILER_SOURCE_CHANGED")
        require(row["P0"]["command"] == [driver["path"], *frozen["P0_flags"], plan["action"]["source"]],
                "UNBOUND_CONTROL_RECEIPT")
        if "P1" not in row:
            require(row["P0"]["status"] != "ok", "MISSING_VARIANT_RECEIPT")
            continue
        require(row["P0"]["status"] == "ok"
                and row["P1"]["command"] == [driver["path"], *frozen["P1_flags"], plan["variant"]],
                "UNBOUND_VARIANT_RECEIPT")
        reader = {"current": extract_claims, "archived": archived_claims}[frozen.get("content_reader", "archived")]
        actual = judge(plan, case["policy"], p1, row["P1"], row["compiler"], driver["version"], claim_reader=reader)
        require(actual == row["evaluation"], "DIAGNOSTIC_REPLAY_DRIFT")
    require(summarize(cases, saved["receipts"]) == saved["summary"], "SUMMARY_REPLAY_DRIFT")
    return saved["summary"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path)
    action.add_argument("--replay", type=Path)
    args = cli.parse_args()
    if args.replay:
        print(json.dumps(replay(json.loads(gzip.decompress(args.replay.read_bytes()))), indent=2))
    else:
        require(not args.output.exists(), "OUTPUT_ALREADY_EXISTS")
        with TemporaryDirectory(prefix="edgm-fixed-corpus-") as directory:
            results = execute(Path(directory))
        replay(json.loads(encode(results)))
        with args.output.open("xb") as stream:
            stream.write(gzip.compress(encode(results), mtime=0))
        print(json.dumps(results["summary"], indent=2))
