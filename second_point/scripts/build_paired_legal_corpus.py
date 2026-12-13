"""Build 500 legal CsmithEdge/diversified pairs then audit them without rendering P1."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip
import json
from pathlib import Path
import re
import tarfile
from tempfile import TemporaryDirectory

from edgm_second.environment import EDGM, inspect_environment, load_config, run_process
from edgm_second.mr_v2.integration import verify_target_identity
from edgm_second.source_edit import digest
from edgm_second.native_array_analysis import type_fact
from edgm_second.stage7b_seeds import FLAGS, GENERATOR, normalized_hash

from audit_mr_v3_native_applicability import K, RELATION_SCOPE, scan, summarize
from prepare_legal_corpus import DIVERSIFIER, IMPLEMENTATION, prepare

EVIDENCE = EDGM / "second_point/evidence"
TARGET = 500
LIMIT = 2500
BATCH = 12
DOMAIN = "edgm-second-legal-pairs-2026-12-v1"


def load(path):
    return json.loads(path.read_bytes())


def write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, sort_keys=True)
        stream.write("\n")


def dump_gzip(path, data):
    with path.open("xb") as file:
        with gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0) as stream:
            stream.write(json.dumps(data, ensure_ascii=False, sort_keys=True).encode() + b"\n")


def freeze():
    partition = load(EVIDENCE / "stage7b/seed_pool_partition.json")
    previous = load(EVIDENCE / "c11_corpus_and_independent_evaluation/corpus_plan.json")
    historical_inputs = {int(row["seed_id"].rsplit("_", 1)[1])
                         for group in partition["groups"].values() for row in group}
    historical_inputs.update(previous["seeds"])
    historical_sources = {row["sha256"] for group in partition["groups"].values() for row in group}
    for path in (EDGM / "data/seeds/raw").glob("*.c"):
        data = path.read_bytes()
        match = re.search(rb"(?m)^ \* Seed:\s+(\d+)", data)
        if match:
            historical_inputs.add(int(match[1]))
        historical_sources.add(digest(data))
    environment = inspect_environment(load_config())
    if not environment["ready"]:
        raise ValueError("Required toolchain unavailable")
    jobs, used = [], set(historical_inputs)
    for index in range(1, LIMIT + 1):
        material = f"{DOMAIN}/{index}".encode()
        bits = bytes.fromhex(digest(material))
        seed = int.from_bytes(bits[:4], "big")
        if not seed or seed in used:
            continue
        used.add(seed)
        jobs.append((index, seed, int.from_bytes(bits[4:8], "big")))
    return {"target_pairs": TARGET, "selection": "first qualifying unique pairs in frozen index order",
            "generator": str(GENERATOR), "generator_sha256": digest(GENERATOR.read_bytes()),
            "flags": FLAGS, "diversifier_sha256": digest(DIVERSIFIER.read_bytes()),
            "implementation_sha256": digest(IMPLEMENTATION.read_bytes()), "strict_c11": True,
            "driver_sha256": {n: digest(Path(t["path"]).read_bytes())
                              for n, t in environment["compilers"].items()},
            "runtime_sha256": digest(Path(environment["runtime"]["header"]).read_bytes()),
            "historical_inputs": len(historical_inputs), "jobs": jobs, "environment": environment
            }, historical_sources


def build_one(job, *, scratch, plan):
    index, seed, expansion_seed = job
    folder = scratch / f"pair_{index:04d}"
    folder.mkdir()
    original, enriched = folder / "S.c", folder / "P0.c"
    command = [plan["generator"], "--seed", str(seed), *plan["flags"]]
    generation = run_process(command, 90)
    data = generation.pop("stdout").encode()
    row = {"id": folder.name, "csmith_seed": seed, "expansion_seed": expansion_seed,
           "generation": generation, "status": "GENERATION_FAILED"}
    if generation["status"] != "ok" or not data:
        return row
    original.write_bytes(data)
    row.update(original_sha256=digest(data), original_normalized_sha256=normalized_hash(data))
    receipt = prepare(original, enriched, expansion_seed, strict=plan["strict_c11"],
                      environment=plan["environment"])
    receipt.pop("environment")
    row.update(preparation=receipt, status=receipt["status"])
    if enriched.is_file():
        row.update(enriched_sha256=receipt["sha256"],
                   enriched_normalized_sha256=normalized_hash(enriched.read_bytes()))
    return row


def build(output, scratch, workers):
    plan, historical = freeze()
    write(output / "plan.json", plan)
    originals, enriched, pairs, attempts = set(), set(), [], []
    job = partial(build_one, scratch=scratch, plan=plan)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for start in range(0, len(plan["jobs"]), BATCH):
            for row in pool.map(job, plan["jobs"][start:start + BATCH]):
                if row["status"] == "ACCEPTED":
                    a, b = row["original_normalized_sha256"], row["enriched_normalized_sha256"]
                    if a in originals or b in enriched or historical.intersection(
                            (row["original_sha256"], row["enriched_sha256"])):
                        row["status"] = "DUPLICATE"
                    elif len(pairs) < TARGET:
                        originals.add(a)
                        enriched.add(b)
                        pairs.append({k: v for k, v in row.items() if k.endswith("sha256")
                                      or k in {"id", "csmith_seed", "expansion_seed"}})
                    else:
                        row["status"] = "QUALIFIED_OUTSIDE_TARGET"
                attempts.append(row)
            print(f"Admission: {len(pairs)}/{TARGET} pairs after {len(attempts)} attempts", flush=True)
            if len(pairs) == TARGET:
                break
    dump_gzip(output / "admission.json.gz", attempts)
    with (output / "sources.tar.gz").open("xb") as file:
        with gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0) as stream:
            with tarfile.open(fileobj=stream, mode="w") as archive:
                for row in pairs:
                    for prefix, name in (("original", "S.c"), ("enriched", "P0.c")):
                        rel = f"{row['id']}/{name}"
                        path = scratch / rel
                        if digest(path.read_bytes()) != row[f"{prefix}_sha256"]:
                            raise ValueError(f"Source changed: {rel}")
                        entry = archive.gettarinfo(path, rel)
                        entry.mtime = entry.uid = entry.gid = 0
                        entry.uname = entry.gname = ""
                        with path.open("rb") as content:
                            archive.addfile(entry, content)
                        row[prefix] = rel
    write(output / "pairs.json", pairs)
    if len(pairs) != TARGET:
        raise ValueError(f"Only {len(pairs)} qualified pairs within the frozen attempts")
    audit(output, scratch, plan, pairs, workers)


def profile(snapshot):
    ast = snapshot.ast
    nodes = Counter(n.kind.name for n in ast.nodes)
    relations, types = Counter(), Counter()
    for i, node in enumerate(ast.nodes):
        if node.kind in {K.VAR_DECL, K.PARM_DECL, K.FIELD_DECL, K.TYPEDEF_DECL, K.FUNCTION_DECL}:
            typ = node.underlying_typedef_type if node.kind == K.TYPEDEF_DECL else node.type
            for level in type_fact(typ)["levels"]:
                types[f"{node.kind.name}:{level['kind']}"] += 1
            if node.kind == K.FUNCTION_DECL and node.is_definition():
                types["FUNCTION_DEFINITION"] += 1
        if node.kind in {K.DECL_REF_EXPR, K.TYPE_REF, K.MEMBER_REF_EXPR, K.GOTO_STMT}:
            target = node.referenced
            if target is not None:
                origin = "main" if ast.index.get(target.canonical) is not None else "external"
                relations[f"{node.kind.name}:{target.kind.name}:{origin}"] += 1
        if node.kind in {K.STRUCT_DECL, K.UNION_DECL, K.ENUM_DECL} and node.is_definition():
            types[f"DEFINITION:{node.kind.name}"] += 1
        if node.kind == K.CASE_STMT:
            relations["CASE_CONSTANT_OPERAND"] += bool(ast.children[i])
        if node.kind == K.ENUM_CONSTANT_DECL and ast.children[i]:
            relations["ENUM_EXPLICIT_CONSTANT_INITIALIZER"] += 1
    graph = Counter(edge["kind"] for edge in snapshot.aggregates.queries.graph["edges"])
    return {"nodes": dict(nodes), "type_layers": dict(types),
            "cursor_bindings": dict(relations), "graph_relationships": dict(graph)}


def describe(rows):
    rows = list(rows)
    totals, presence = {}, {}
    for field in ("nodes", "type_layers", "cursor_bindings", "graph_relationships"):
        totals[field], presence[field] = Counter(), Counter()
        for row in rows:
            counts = row["structure"][field]
            totals[field].update(counts)
            presence[field].update(k for k, n in counts.items() if n)
    return {"totals": totals, "files_with": presence}


def audit(output, scratch, plan, pairs, workers, *, source_archive=None):
    target_path = EVIDENCE / "stage9c/target_profile.json"
    frozen = load(EVIDENCE / "mr_v2_integration/frozen_plan.json")
    if digest(target_path.read_bytes()) != frozen["target_profile_sha256"]:
        raise ValueError("Frozen target profile changed")
    model = load(target_path)
    width = {"profile": model["profile"], "bound_identity": model["identity"],
             "current_identity": model["identity"]}
    runtime = Path(plan["environment"]["runtime"]["path"])
    verify_target_identity(width, runtime)
    if digest((runtime / "csmith.h").read_bytes()) != plan["runtime_sha256"]:
        raise ValueError("Runtime changed")
    worker = partial(scan, runtime_hash=plan["runtime_sha256"], width=width, profile=profile)
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for side in ("original", "enriched"):
            jobs = [{"source": str(scratch / r[side]), "archive_member": r[side], "id": r["id"],
                     "group": side, "sha256": r[f"{side}_sha256"]} for r in pairs]
            for i, row in enumerate(pool.map(worker, jobs), 1):
                if row["parse"] != "OK":
                    raise ValueError(f"Paired source failed AST analysis: {row}")
                row["source"] = row["archive_member"]
                for stats in row["rules"].values():
                    if stats["sites"] != len(stats["qualified_offsets"]) + sum(stats["refusals"].values()):
                        raise ValueError("Incomplete rule site accounting")
                rows.append(row)
                if i % 50 == 0:
                    print(f"Read-only audit: {side} {i}/{len(pairs)}", flush=True)
    dump_gzip(output / "per_source.json.gz", {
        "relationship_definitions": RELATION_SCOPE, "sources": rows,
        "source_archive_sha256": digest((source_archive or output / "sources.tar.gz").read_bytes())})
    write(output / "comparison.json", {side: {
        "structure": describe(r for r in rows if r["group"] == side),
        "rules": summarize(rows, {side})} for side in ("original", "enriched")})


def replay_archive(folder, output, scratch, workers):
    """Audit the exact frozen pairs without regenerating or recompiling inputs."""
    source = folder / "sources.tar.gz"
    with gzip.open(folder / "per_source.json.gz", "rt", encoding="utf-8") as stream:
        frozen = json.load(stream)
    if digest(source.read_bytes()) != frozen["source_archive_sha256"]:
        raise ValueError("Frozen source archive changed")
    pairs = load(folder / "pairs.json")
    expected = {row["archive_member"]: row for row in frozen["sources"]}
    if (len(pairs) != TARGET or len({row["id"] for row in pairs}) != TARGET
            or len(expected) != 2 * TARGET):
        raise ValueError("Frozen pair denominator changed")
    with tarfile.open(source) as archive:
        for pair in pairs:
            name = pair["id"]
            if not re.fullmatch(r"pair_[0-9]{4}", name):
                raise ValueError("Invalid pair identifier")
            directory = scratch / name
            directory.mkdir()
            for side, filename in (("original", "S.c"), ("enriched", "P0.c")):
                member = f"{name}/{filename}"
                previous = expected[member]
                data = archive.extractfile(member).read()
                if (pair[side] != member or previous["group"] != side or previous["id"] != name
                        or digest(data) != pair[f"{side}_sha256"]
                        or previous["sha256"] != pair[f"{side}_sha256"]):
                    raise ValueError(f"Frozen pair identity changed: {member}")
                (directory / filename).write_bytes(data)
    audit(output, scratch, load(folder / "plan.json"), pairs, workers, source_archive=source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--replay-archive", type=Path, help="Read immutable pairs from an existing evidence directory")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    with TemporaryDirectory(prefix="edgm-paired-corpus-") as directory:
        if args.replay_archive is None:
            build(args.output.resolve(), Path(directory), args.workers)
        else:
            replay_archive(args.replay_archive.resolve(), args.output.resolve(), Path(directory), args.workers)


if __name__ == "__main__":
    main()
