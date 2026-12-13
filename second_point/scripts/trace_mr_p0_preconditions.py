"""Trace each archived first refusal and one qualified control per rule on legal P0."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import gzip
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import traceback

from audit_mr_v3_native_applicability import (
    ADAPTERS, BASE, RELATION_SCOPE, RUNTIME, ROOT, ArrayProbe, ProfileSnapshot,
    K, adapter, ancestors, check_location, digest, load, local_proof, require, structure,
    verify_target_identity,
)


def traces(snapshot, wanted, runtime_hash, width):
    ast = snapshot.ast
    array = ArrayProbe(snapshot)
    counts, locations, relations = structure(snapshot)
    runtime_refusal = None
    try:
        snapshot.preprocessing = snapshot.verify_admission(runtime_hash)
    except (OSError, ValueError) as exc:
        runtime_refusal = str(exc)

    def fact(i):
        node = ast.nodes[i]
        result = ast.location(i)
        spelling = "P0.c" if node.kind == K.TRANSLATION_UNIT else node.spelling
        result.update(node=i, spelling=spelling, written=node.type.spelling,
                      canonical=node.type.get_canonical().spelling,
                      canonical_kind=node.type.get_canonical().kind.name)
        start, end = result["range"]
        result["source"] = ast.data[start:min(start + 180, end)].decode()
        for role, cursor in (("reference", node.referenced),
                             ("type_declaration", node.type.get_canonical().get_declaration())):
            if cursor is not None and not cursor.kind.is_invalid():
                binding = ast.binding(cursor)
                for key in ("file", "declaration_file"):
                    if binding[key] == snapshot.path:
                        binding[key] = "P0.c"
                    elif binding[key] and Path(binding[key]).is_relative_to(ROOT):
                        binding[key] = str(Path(binding[key]).relative_to(ROOT))
                result[role] = binding
                target = binding["canonical_node"]
                if target is not None:
                    result[f"{role}_location"] = ast.location(target)
                    owner = ast.parents[target]
                    result[f"{role}_parent"] = None if owner is None else ast.location(owner)
        return result

    def context(rid, site):
        if rid in {"V2-03", "V2-09"}:
            return {"argument_bindings": [
                {"index": edge["position"], "actual": fact(edge["source"]),
                 "parameter": None if edge["target"] is None else fact(edge["target"]),
                 "adjusted_formal_type": (edge["adjusted"] or {}).get("canonical")}
                for edge in snapshot.aggregates.queries.graph["edges"]
                if edge["kind"] == "ARGUMENT_TO_PARAMETER" and edge["call"] == site]}
        if rid == "V2-10":
            function = ast.nodes[ancestors(snapshot, site, K.FUNCTION_DECL)]
            return {"result_type": function.result_type.get_canonical().spelling}
        if rid == "V2-14":
            switch = ancestors(snapshot, site, K.SWITCH_STMT)
            return {"switch_control": fact(ast.children[switch][0]),
                    "earlier_cases": [ast.location(i) for i in ast.children[ast.parents[site]]
                                      if i < site and ast.nodes[i].kind == K.CASE_STMT]}
        if rid in {"V2-16", "V2-17", "V2-21"}:
            initializer = ast.variable_initializer(site)
            return {"initializer": None if initializer is None else fact(initializer)}
        if rid == "V2-12":
            member = ast.nodes[ast.peel(ast.children[site][0])]
            field = ast.index.get(member.referenced.canonical)
            return {"field_uses": len(snapshot.refs(field, {K.MEMBER_REF_EXPR}))}
        return {}

    for rid, expected in wanted.items():
        rule, (kind, _, propose) = adapter(rid)
        found = set()
        for site, count in relations[rid].items():
            offset = ast.nodes[site].location.offset
            stage, proof, position, failure = "AST_IDENTITY", None, "NOT_REACHED", None
            try:
                require(locations[kind, offset] == 1, "AST_POSITION_IDENTITY_UNPROVED")
                stage = "SOURCE_ADMISSION"
                if rid == "V2-01":
                    require(not ast.location(site)["macro"], "MAIN_FILE_PHYSICAL_RANGE_REQUIRED")
                    stage = "ARRAY_SEMANTICS_AND_EDIT_SAFETY"
                    array.eligible(site)
                else:
                    require(runtime_refusal is None, runtime_refusal)
                    snapshot.span(site)
                    stage = "RULE_PROPOSAL"
                    local = propose(snapshot, site, width) if rid == "V2-05" else propose(snapshot, site)
                    stage = "INDEPENDENT_LOCAL_PROOF"
                    proof = local_proof(snapshot, rule, local)
                    require(proof.status == "PROVED_LOCAL", f"LOCAL_PAIR_{proof.status}:{proof.variant.reason}")
                    stage, position = "LEGACY_EXACT_ANCHOR", "UNKNOWN"
                    check_location(local)
                    position = "MAPPED"
            except ValueError as exc:
                failure = str(exc)
                frames = [frame for frame in traceback.extract_tb(exc.__traceback__) if frame.name != "require"]
                frame = frames[-1]
                failure_source = f"{Path(frame.filename).relative_to(ROOT)}:{frame.lineno}"
            else:
                stage, failure_source = "QUALIFIED", None
            key = failure or "QUALIFIED"
            if key not in expected or key in found:
                continue
            found.add(key)
            children = sorted({*ast.children[site], *(ast.peel(i) for i in ast.children[site])})
            parent = ast.parents[site]
            bound_uses = []
            if rid == "V2-01":
                ids = [edge["source"] for edge in array.graph["edges"]
                       if edge["kind"] == "REFERENCES_DECLARATION"
                       and edge["binding"]["canonical_node"] == site]
                bound_uses = [fact(i) for i in ids[:2]]
            yield dict(rule=rid, stage=stage, first_guard=failure, guard_source=failure_source,
                       rule_node_count=counts[kind], relationships_at_site=count,
                       site=fact(site), parent=None if parent is None else fact(parent),
                       operands=[fact(i) for i in children], bound_uses=bound_uses,
                       context=context(rid, site),
                       local_proof=None if proof is None else asdict(proof),
                       exact_anchor=position)
        require(found == expected, f"TRACE_BUCKET_CHANGED:{rid}:{sorted(expected - found)}")


def compare_census(baseline, current):
    previous = {row["archive_member"]: row for row in baseline["sources"]}
    require(previous.keys() == {row["archive_member"] for row in current["sources"]}
            and len(previous) == len(current["sources"]) == 1000, "PAIRED_DENOMINATOR_CHANGED")
    comparisons, changes = defaultdict(Counter), []
    for row in current["sources"]:
        member = row["archive_member"]
        old = previous[member]
        require(row["sha256"] == old["sha256"] and row["group"] == old["group"],
                f"PAIRED_IDENTITY_CHANGED:{member}")
        require(row["parse"] == old["parse"] == "OK", f"PAIRED_PARSE_FAILED:{member}")
        tally = comparisons[row["group"]]
        tally["sources"] += 1
        for rid, value in row["rules"].items():
            before = old["rules"][rid]
            for key in ("nodes", "relationships", "sites", "qualified_offsets"):
                tally[f"{key}_changes"] += before[key] != value[key]
            if before != value:
                changes.append(dict(member=member, rule=rid, before=before, after=value))
    return dict(groups=comparisons, changed_source_rules=changes)


def main(output, census, baseline):
    paired = BASE / "paired_legal_corpus"
    archive = paired / "sources.tar.gz"
    replay = json.loads(gzip.decompress(census.read_bytes()))
    require(digest(archive.read_bytes()) == replay["source_archive_sha256"], "ARCHIVE_IDENTITY_CHANGED")
    manifest = {row["enriched"]: row["enriched_sha256"] for row in load(paired / "pairs.json")}
    rows = sorted((row for row in replay["sources"] if row["group"] == "enriched"),
                  key=lambda row: row["archive_member"])
    require(len(rows) == len(manifest) == 500, "P0_DENOMINATOR_CHANGED")
    totals = {rid: dict(relationships=0, sites=0, refusals=Counter(), qualified=0) for rid in ADAPTERS}
    selected, jobs = {}, defaultdict(lambda: defaultdict(set))
    for row in rows:
        member = row["archive_member"]
        require(row["sha256"] == manifest[member] and row["parse"] == "OK", "P0_RECORD_CHANGED")
        for rid, value in row["rules"].items():
            totals[rid]["refusals"].update(value["refusals"])
            totals[rid]["qualified"] += len(value["qualified_offsets"])
            for field in ("relationships", "sites"):
                totals[rid][field] += value[field]
            buckets = [*value["refusals"], *(["QUALIFIED"] if value["qualified_offsets"] else [])]
            for key in buckets:
                if (rid, key) not in selected:
                    selected[rid, key] = member
                    jobs[member][rid].add(key)
    runtime_hash = load(paired / "plan.json")["runtime_sha256"]
    target = BASE / "stage9c/target_profile.json"
    require(digest(target.read_bytes()) == load(BASE / "mr_v2_integration/frozen_plan.json")["target_profile_sha256"],
            "TARGET_PROFILE_CHANGED")
    model = load(target)
    width = {"profile": model["profile"], "bound_identity": model["identity"], "current_identity": model["identity"]}
    verify_target_identity(width, RUNTIME)
    samples = []
    with tarfile.open(archive) as tar, TemporaryDirectory(prefix="mr-p0-trace-") as scratch:
        path = Path(scratch) / "P0.c"
        for member, wanted in jobs.items():
            source = tar.extractfile(member).read()
            require(digest(source) == manifest[member], f"SOURCE_IDENTITY_CHANGED:{member}")
            path.write_bytes(source)
            snapshot = ProfileSnapshot(path)
            require(snapshot.aggregates.queries.graph["status"] == "OK" and snapshot.data == source,
                    f"LEGAL_AST_REQUIRED:{member}")
            for row in traces(snapshot, wanted, runtime_hash, width):
                samples.append(dict(member=member, sha256=manifest[member], parse="OK", **row))
    old = json.loads(gzip.decompress(baseline.read_bytes()))
    require(old["source_archive_sha256"] == replay["source_archive_sha256"], "BASELINE_ARCHIVE_CHANGED")
    result = dict(archive_sha256=replay["source_archive_sha256"], census_sha256=digest(census.read_bytes()),
                  baseline_sha256=digest(baseline.read_bytes()), paired_comparison=compare_census(old, replay),
                  census_sources=len(rows), reparsed_sources=len(jobs), relation_definitions=RELATION_SCOPE,
                  enriched_totals=totals, samples=sorted(samples, key=lambda row: (row["rule"], row["first_guard"] or "")))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
        file.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    baseline = BASE / "mr_applicability_closure/per_source.json.gz"
    parser.add_argument("--census", type=Path, default=baseline)
    args = parser.parse_args()
    main(args.output, args.census, baseline)
