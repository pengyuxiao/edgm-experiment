"""Admit legal relation controls and recheck the affected rule on frozen paired sources."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from edgm_second.environment import inspect_environment, load_config
from edgm_second.mr_v2.integration import verify_target_identity
from edgm_second.source_edit import digest

from audit_mr_v3_native_applicability import ADAPTERS, BASE, RUNTIME, scan
from build_paired_legal_corpus import dump_gzip, load
from prepare_legal_corpus import admission

CONTROLS = BASE.parent / "legal_relation_controls"
PAIRED = BASE / "paired_legal_corpus"
# Expected counts follow the written, legal source and the bounded rule contracts.
INDEPENDENT = {
    "unsigned_switch.c": ("V2-14", 2, {}),
    "switch_boundaries.c": ("V2-14", 0, {"SUPPORTED_PROMOTED_SWITCH_TYPE_REQUIRED": 1,
                                        "PLAIN_DECIMAL_INT_REQUIRED": 2}),
    "enum_assert.c": ("V2-07", 1, {}),
    "enum_case.c": ("V2-15", 1, {}),
    "enum_initializer.c": ("V2-17", 1, {}),
    "enum_array_bound.c": ("V2-18", 1, {}),
    "enum_shared_bound.c": ("V2-18", 0, {"ENUM_HAS_OTHER_USES": 2}),
    "typedef_redeclaration.c": ("V3-03", 1, {}),
}


def frozen_controls():
    archive = BASE / "mr_v2_integration/frozen_plan.json"
    for case in load(archive)["cases"]:
        plan = case["oracle"]
        path = Path(plan["action"]["source"])
        yield plan, path.read_bytes()
    for case in load(BASE / "mr_v2_foundation/fixed_regression.json")["cases"]:
        yield case["oracle"], case["P0"].encode()
    original = load(BASE / "mr_v3_validation/results.json")["fixed_pairs"]["frozen"]["cases"]
    for case in original.values():
        yield case["plan"], case["P0"].encode()


def check_controls(scratch, scanner, env):
    control_rows = []
    for plan, data in frozen_controls():
        action = plan["action"]
        rule = action["rule_id"]
        if digest(data) != action["source_sha256"]:
            raise ValueError(f"FROZEN_CONTROL_CHANGED:{rule}")
        path = scratch / f"{rule}.c"
        path.write_bytes(data)
        row = scanner({"id": rule, "source": str(path), "sha256": digest(data),
                       "group": "frozen_positive"}, rule_ids=(rule,))
        stats = row["rules"][rule]
        # V2-10 has a legal shape, but compare_facts cannot prove diagnostic obligation.
        if rule == "V2-10":
            if not stats["sites"] or stats["qualified_offsets"]:
                raise ValueError(f"FROZEN_EXPECTED_ABSTENTION:{stats}")
        elif action["offset"] not in stats["qualified_offsets"]:
            raise ValueError(f"FROZEN_WITNESS_NOT_RECOVERED:{rule}:{stats}")
        control_rows.append(row)
    if {row["id"] for row in control_rows} != set(ADAPTERS) or len(control_rows) != len(ADAPTERS):
        raise ValueError("FROZEN_CONTROL_DENOMINATOR")
    for name, (rule, count, rejected) in INDEPENDENT.items():
        path = CONTROLS / name
        data = path.read_bytes()
        row = scanner({"id": name, "source": str(path), "sha256": digest(data),
                       "group": "standard_relation_control"}, rule_ids=(rule,))
        stats = row["rules"][rule]
        if len(stats["qualified_offsets"]) != count or stats["refusals"] != rejected:
            raise ValueError(f"INDEPENDENT_EXPECTATION_MISMATCH:{name}:{stats}")
        process = admission(path, env, strict=True)
        if (path.read_bytes() != data or set(process) != {"gcc", "clang"}
                or any(r["status"] != "ok" or r["returncode"] != 0 for r in process.values())):
            raise ValueError(f"LEGAL_CONTROL_REJECTED:{name}:{process}")
        row["admission"] = process
        control_rows.append(row)
    return control_rows


def affected_archive(scratch, scanner, workers):
    with gzip.open(PAIRED / "per_source.json.gz", "rt", encoding="utf-8") as stream:
        frozen = json.load(stream)
    previous = {r["archive_member"]: r for r in frozen["sources"]}
    path = PAIRED / "sources.tar.gz"
    if len(previous) != 1000 or digest(path.read_bytes()) != frozen["source_archive_sha256"]:
        raise ValueError("PAIRED_SOURCE_IDENTITY")
    jobs = []
    with tarfile.open(path) as archive:
        for pair in load(PAIRED / "pairs.json"):
            for side in ("original", "enriched"):
                member = pair[side]
                data = archive.extractfile(member).read()
                old = previous[member]
                if digest(data) != old["sha256"] or old["sha256"] != pair[f"{side}_sha256"]:
                    raise ValueError(f"PAIRED_SOURCE_CHANGED:{member}")
                # Original sides had zero switch-case relations. The relation extractor is unchanged.
                if side == "original":
                    if old["rules"]["V2-14"]["sites"]:
                        raise ValueError(f"UNEXPECTED_ORIGINAL_SWITCH_RELATION:{member}")
                    continue
                dest = scratch / member
                dest.parent.mkdir(exist_ok=True)
                dest.write_bytes(data)
                jobs.append({"id": old["id"], "source": str(dest), "member": member,
                             "sha256": old["sha256"], "group": "frozen_enriched"})
    if len(jobs) != 500:
        raise ValueError("SWITCH_ARCHIVE_DENOMINATOR")
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        worker = partial(scanner, rule_ids=("V2-14",))
        for i, row in enumerate(pool.map(worker, jobs), 1):
            member = row["member"]
            old = previous[member]["rules"]["V2-14"]
            new = row["rules"]["V2-14"]
            if (any(old[k] != new[k] for k in ("nodes", "relationships", "sites"))
                    or new["sites"] != len(new["qualified_offsets"]) + sum(new["refusals"].values())):
                raise ValueError(f"SWITCH_COMPARABILITY_FAILED:{member}")
            rows.append({"id": row["id"], "member": member, "sha256": row["sha256"], "before": old, "after": new})
            if i % 100 == 0:
                print(f"Frozen enriched archive, V2-14 {i}/500", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    model_path = BASE / "stage9c/target_profile.json"
    if digest(model_path.read_bytes()) != load(BASE / "mr_v2_integration/frozen_plan.json")["target_profile_sha256"]:
        raise ValueError("WIDTH_PROFILE_CHANGED")
    model = load(model_path)
    width = {"profile": model["profile"], "bound_identity": model["identity"],
             "current_identity": model["identity"]}
    verify_target_identity(width, RUNTIME)
    runtime_hash = digest((RUNTIME / "csmith.h").read_bytes())
    if runtime_hash != load(PAIRED / "plan.json")["runtime_sha256"]:
        raise ValueError("RUNTIME_IDENTITY_CHANGED")
    scanner = partial(scan, runtime_hash=runtime_hash, width=width)
    env = inspect_environment(load_config())
    if not env["ready"]:
        raise ValueError("REQUIRED_TOOLCHAIN_UNAVAILABLE")
    with TemporaryDirectory(prefix="edgm-legal-relations-") as working:
        scratch = Path(working)
        controls = check_controls(scratch, scanner, env)
        pairs = affected_archive(scratch, scanner, args.workers)
    dump_gzip(args.output, {"controls": controls, "v2_14_archive": pairs, "environment": env,
                           "archive_sha256": digest((PAIRED / "sources.tar.gz").read_bytes())})


if __name__ == "__main__":
    main()
