"""Census read-only source witnesses on archived legal inputs; never render an edit."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import partial
import gzip
import json
from pathlib import Path
import re

from edgm_second.aggregate_analysis import AggregateQueries, K
from edgm_second.c11_type_queries import array_bounds, kind as semantic_type_kind
from edgm_second.environment import PROJECT, probe_libclang
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.mr05_edit_validation import QualifiedSource, tokens
from edgm_second.mr05_v2_semantics import MR05StaticAnalysis
from edgm_second.mr_v2.base import compare_facts
from edgm_second.mr_v2.fixed_shapes import ancestors
from edgm_second.mr_v2.integration import verify_target_identity
from edgm_second.mr_v2.native import offset_after, require
from edgm_second.mr_v2.registry import ALL_RULES, ALL_SOURCE_RULES
from edgm_second.mr_v3.integration import RULES, adapter
from edgm_second.mr_v3.source_analysis import PhysicalSnapshot, source_policy
from edgm_second.native_array_analysis import operator
from edgm_second.source_edit import digest

ROOT = PROJECT.parent
BASE = PROJECT / "evidence"
RUNTIME = ROOT / "src/csmithedge/csmith/runtime"
V2 = {rid: (rule, ALL_SOURCE_RULES[rid]) for rid, rule in ALL_RULES.items()}
ADAPTERS = {**V2, **{rid: (module.RULE, module.SOURCE) for rid, module in RULES.items()}}
RELATION_SCOPE = {
    "V2-01": "canonical array VarDecl → identity-bound declaration references",
    "V2-02": "explicit unary indirection",
    "V2-03": "direct main-file record argument → record parameter",
    "V2-04": "whole-record assignment operands",
    "V2-05": "bit-field → owning record",
    "V2-06": "sizeof operand → member declaration",
    "V2-07": "static assertion → expression operand",
    "V2-08": "_Generic → controlling expression",
    "V2-09": "direct call → main-file declaration with a prototype (before arity and variadic checks)",
    "V2-10": "record return operand → enclosing record return type",
    "V2-11": "array declaration → earlier canonical declaration",
    "V2-12": "address-of operand → member declaration",
    "V2-13": "goto → bound label; VM scope checked separately",
    "V2-14": "pairs of case labels in the same switch",
    "V2-15": "case operand → enumerator declaration",
    "V2-16": "array declaration → record element type",
    "V2-17": "file static initializer → enumerator declaration",
    "V2-18": "array bound use → enumerator declaration",
    "V2-19": "_Generic → individual association nodes (before compatibility checks)",
    "V2-20": "compound literal → record type",
    "V2-21": "local fixed array → existing initializer",
    "V2-22": "canonical object redeclaration pair with a written thread specifier",
    "V2-23": "parameter → restrict-qualified canonical pointer type",
    "V2-24": "object declaration → canonical atomic type",
    "V3-01": "goto → bound label",
    "V3-02": "variable declaration → alignment attribute",
    "V3-03": "typedef declaration → canonical redeclaration chain",
}


def load(path):
    return json.loads(path.read_bytes())


class ProfileSnapshot(PhysicalSnapshot):
    """Keep the same AST and inherited semantic queries even for sources refused at entry."""

    def __init__(self, path):
        self.aggregates = AggregateQueries(path, RUNTIME)
        self.ast = self.aggregates.ast
        self.expressions = ExpressionQueries(self.aggregates)
        self.data, self.path = self.ast.data, str(self.ast.path)
        self.runtime = RUNTIME


class ArraySemantics(MR05StaticAnalysis):
    def __init__(self, queries):
        self.queries = queries


class ArrayProbe(QualifiedSource):
    """Share the profiled snapshot; call the same checks without constructing P1."""

    def __init__(self, snapshot):
        self.static = ArraySemantics(snapshot.aggregates.queries)
        self.ast, self.data, self.path = snapshot.ast, snapshot.data, snapshot.path
        self.graph = self.static.queries.graph
        self.includes = [n.location.offset for n in self.ast.nodes if n.kind == K.INCLUSION_DIRECTIVE]
        self.line_directives = bool(re.search(rb"(?m)^\s*#\s*(?:line\b|[0-9])", self.data))

    def eligible(self, site):
        axis = 0
        proof = self.static.mode_a(site, axis=axis)
        require(proof["status"] == "PROVED_LOCAL", proof["reason"])
        bounds = [dimension["value"] for dimension in array_bounds(proof["before"])]
        dimensions, initialized = self.declarator(site, bounds)
        start, end = dimensions[axis][0], dimensions[axis + 1][1]
        changes = [{"start": start, "end": end, "before": self.data[start:end].decode(),
                    "after": f"[{bounds[0] * bounds[1]}]"}]
        changes.extend(self.initializer_edits(site, bounds, axis, initialized))
        check_edits(self.data, changes)
        for path in proof["paths"]:
            terminal = path[-1]
            use = terminal["node_id"]
            left, right = (self.ast.extent(i) for i in self.ast.children[use])
            brackets = [p for text, p, _ in tokens(self.ast.nodes[use], self.path)
                        if text == "[" and left[1] <= p < right[0]]
            require(len(brackets) == 1, "SUBSCRIPT_TOKEN_UNPROVED")
            a, b = terminal["site"]["range"]
            require(not any(e["start"] < b and a < e["end"] for e in changes), "USE_OVERLAPS_EDIT")
            require(terminal["hypothetical"]["status"] == "INVALID", "UNPROVED_CONSTRAINT")


def check_edits(data, edits):
    cursor = 0
    for row in sorted(edits, key=lambda e: (e["start"], e["end"])):
        a, b = row["start"], row["end"]
        require(cursor <= a < b <= len(data) and data[a:b] == row["before"].encode(),
                "EDIT_OR_OVERLAP_MISMATCH")
        cursor = b


def local_proof(snapshot, rule, local):
    check_edits(snapshot.data, local.edits)
    return compare_facts(rule, local.before, local.after, control_records=local.before_records,
                         variant_records=local.after_records)


def check_location(local):
    a, b = (offset_after(local.edits, boundary) for boundary in local.expression)
    require(local.anchors and all(a <= offset_after(local.edits, offset) < b for _, offset in local.anchors),
            "EMPTY_OR_OUTSIDE_ANCHOR")


def check_local(snapshot, rule, local):
    proof = local_proof(snapshot, rule, local)
    if proof.status != "PROVED_LOCAL":
        raise ValueError(f"LOCAL_PAIR_{proof.status}:{proof.variant.reason}")
    check_location(local)


def structure(snapshot):
    """One count per observed relationship, distinct from raw AST counts."""
    ast = snapshot.ast
    relations = {rule: Counter() for rule in ADAPTERS}
    node_counts = Counter(node.kind for node in ast.nodes)
    locations = Counter((node.kind, node.location.offset) for node in ast.nodes)
    switch_cases, aliases = defaultdict(list), defaultdict(list)
    edges = snapshot.aggregates.queries.graph["edges"]
    referenced = Counter()
    for edge in edges:
        if edge["kind"] == "REFERENCES_DECLARATION":
            referenced[edge["binding"]["canonical_node"]] += 1
        if edge["kind"] == "ARGUMENT_TO_PARAMETER" and edge["resolution"] == "direct" and edge["parameter"] is not None:
            if semantic_type_kind(edge["before"]) == semantic_type_kind(edge["adjusted"]) == "RECORD":
                relations["V2-03"][edge["call"]] += 1

    def type_kind(node):
        return node.type.get_canonical().kind.name

    def reference(i, kind):
        node = ast.nodes[ast.peel(i)]
        return node.referenced is not None and node.referenced.kind == kind

    for i, node in enumerate(ast.nodes):
        k, children = node.kind, ast.children[i]
        if k == K.UNARY_OPERATOR:
            op = operator(node, "Unary")
            if op == "*":
                relations["V2-02"][i] += 1
            elif op == "&" and len(children) == 1 and reference(children[0], K.FIELD_DECL):
                relations["V2-12"][i] += 1
        elif k == K.BINARY_OPERATOR and len(children) == 2 and all(type_kind(ast.nodes[c]) == "RECORD" for c in children):
            if operator(node, "Binary") == "=":
                relations["V2-04"][i] += 1
        elif k == K.FIELD_DECL and node.is_bitfield():
            relations["V2-05"][i] += 1
        elif k == K.CXX_UNARY_EXPR:
            operand = snapshot.expressions.sizeof_expression(i)
            if operand is not None and reference(operand, K.FIELD_DECL):
                relations["V2-06"][i] += 1
        elif k == K.STATIC_ASSERT and children:
            relations["V2-07"][i] += 1
        elif k == K.GENERIC_SELECTION_EXPR and children:
            relations["V2-08"][i] += 1
            relations["V2-19"][i] += len(children) - 1
        elif k == K.CALL_EXPR and children:
            resolution, callee = ast.call_target(i, children[0])
            visible_type = ast.nodes[ast.peel(children[0])].type.get_canonical()
            if (resolution == "direct" and ast.index.get(callee.canonical) is not None
                    and visible_type.kind.name == "FUNCTIONPROTO"):
                relations["V2-09"][i] += 1
        elif k == K.RETURN_STMT and len(children) == 1 and type_kind(ast.nodes[children[0]]) == "RECORD":
            function = ancestors(snapshot, i, K.FUNCTION_DECL)
            if function is not None and ast.nodes[function].result_type.get_canonical().kind.name == "RECORD":
                relations["V2-10"][i] += 1
        elif k == K.GOTO_STMT and node.referenced and ast.index.get(node.referenced) is not None:
            relations["V2-13"][i] += 1
            relations["V3-01"][i] += 1
        elif k == K.CASE_STMT:
            parent = ancestors(snapshot, i, K.SWITCH_STMT)
            if parent is not None:
                switch_cases[parent].append(i)
                if children and reference(children[0], K.ENUM_CONSTANT_DECL):
                    relations["V2-15"][i] += 1
        elif k == K.COMPOUND_LITERAL_EXPR and type_kind(node) == "RECORD":
            relations["V2-20"][i] += 1
        elif k == K.PARM_DECL and type_kind(node) == "POINTER" and node.type.get_canonical().is_restrict_qualified():
            relations["V2-23"][i] += 1
        elif k == K.TYPEDEF_DECL:
            canonical = ast.index.get(node.canonical)
            if canonical is not None:
                aliases[canonical].append(i)
        elif k == K.VAR_DECL:
            typ = node.type.get_canonical()
            canonical = ast.index.get(node.canonical)
            if typ.kind.name.endswith("ARRAY"):
                if canonical == i:
                    relations["V2-01"][i] += referenced[i]
                elif canonical is not None:
                    relations["V2-11"][i] += 1
                if typ.element_type.get_canonical().kind.name == "RECORD":
                    relations["V2-16"][i] += 1
                if any(reference(child, K.ENUM_CONSTANT_DECL) for child in children):
                    relations["V2-18"][i] += 1
                if typ.kind.name == "CONSTANTARRAY" and ast.parents[i] != 0 and snapshot.children(i, K.INIT_LIST_EXPR):
                    relations["V2-21"][i] += 1
            if typ.kind.name == "ATOMIC":
                relations["V2-24"][i] += 1
            if node.storage_class.name == "STATIC" and ast.parents[i] == 0:
                initializer = ast.variable_initializer(i)
                if initializer is not None and reference(initializer, K.ENUM_CONSTANT_DECL):
                    relations["V2-17"][i] += 1
            if canonical is not None and canonical != i:
                if any(re.search(rb"\b_Thread_local\b", ast.data[slice(*ast.extent(member))])
                       for member in (i, canonical)):
                    relations["V2-22"][i] += 1
            if snapshot.children(i, K.ALIGNED_ATTR):
                relations["V3-02"][i] += 1
    for cases in switch_cases.values():
        for count, site in enumerate(cases[1:], 1):
            relations["V2-14"][site] += count
    for group in aliases.values():
        for count, site in enumerate(group[1:], 1):
            relations["V3-03"][site] += count
    return node_counts, locations, {rule: +counts for rule, counts in relations.items()}


def scan(seed, *, runtime_hash, width, profile=None, rule_ids=ADAPTERS):
    path = ROOT / seed["source"]
    if digest(path.read_bytes()) != seed["sha256"]:
        raise ValueError(f"SOURCE_IDENTITY_CHANGED:{seed['id']}")
    try:
        snapshot = ProfileSnapshot(path)
    except (OSError, ValueError) as exc:
        return {**seed, "parse": "FAILED", "parse_reason": str(exc)}
    if snapshot.aggregates.queries.graph["status"] != "OK":
        return {**seed, "parse": "FAILED", "parse_reason": snapshot.ast.diagnostics}
    if digest(snapshot.data) != seed["sha256"]:
        raise ValueError(f"AST_IDENTITY_CHANGED:{seed['id']}")
    counts, locations, relations = structure(snapshot)
    is_standalone, _ = source_policy(snapshot.data)
    runtime_gate = None
    try:
        snapshot.preprocessing = snapshot.verify_admission(runtime_hash)
    except (OSError, ValueError) as exc:
        runtime_gate = str(exc)
    results = {}
    array = ArrayProbe(snapshot)
    for rid in rule_ids:
        rule, (kind, _, propose) = adapter(rid)
        refused, qualified = Counter(), []
        sites = relations[rid]
        for site in sites:
            node = snapshot.ast.nodes[site]
            offset = node.location.offset
            try:
                require(locations[kind, offset] == 1, "AST_POSITION_IDENTITY_UNPROVED")
                if rid == "V2-01":
                    require(not snapshot.ast.location(site)["macro"], "MAIN_FILE_PHYSICAL_RANGE_REQUIRED")
                    array.eligible(site)
                else:
                    require(runtime_gate is None, runtime_gate)
                    snapshot.span(site)
                    local = propose(snapshot, site, width) if rid == "V2-05" else propose(snapshot, site)
                    check_local(snapshot, rule, local)
            except ValueError as exc:
                refused[str(exc)] += 1
            else:
                qualified.append(offset)
        results[rid] = {"nodes": counts[kind], "relationships": sum(sites.values()), "sites": len(sites),
                        "qualified_offsets": sorted(qualified), "refusals": refused}
    result = {**seed, "parse": "OK", "standalone": is_standalone, "runtime_gate": runtime_gate, "rules": results}
    if profile is not None:
        result["structure"] = profile(snapshot)
    return result


def inputs():
    partition = BASE / "stage7b/seed_pool_partition.json"
    archive = BASE / "c11_corpus_and_independent_evaluation/corpus_observations.json"
    plan = BASE / "c11_corpus_and_independent_evaluation/corpus_plan.json"
    evidence = load(archive)
    require(evidence["plan_sha256"] == digest(plan.read_bytes()), "CORPUS_PLAN_IDENTITY_CHANGED")
    runtime_hash = load(plan)["runtime_sha256"]
    require(digest((RUNTIME / "csmith.h").read_bytes()) == runtime_hash, "RUNTIME_CHANGED")
    rows = [{"id": row["seed_id"], "group": "engineering",
             "source": str(Path(row["source"]).relative_to(ROOT)), "sha256": row["sha256"]}
            for row in load(partition)["groups"]["engineering"]]
    require(len(rows) == 100 and all(row["accepted"] for row in evidence["standard_controls"]), "ARCHIVE_DENOMINATOR_CHANGED")
    # Sample each generated configuration without using AST measurements or prior results.
    groups = defaultdict(list)
    for seed in evidence["generated"]:
        if seed["accepted"]:
            groups[seed["group"]].append(seed)
    require(len(groups) == 4 and all(len(group) == 48 for group in groups.values()), "ARCHIVE_DENOMINATOR_CHANGED")
    for name, group in sorted(groups.items()):
        rows.extend({"id": str(row["seed"]), "group": name, "source": row["source"], "sha256": row["sha256"]}
                    for row in sorted(group, key=lambda x: x["sha256"])[:8])
    rows.extend({k: record[k] for k in ("id", "group", "source", "sha256")} for record in evidence["standard_controls"])
    require(len({row["sha256"] for row in rows}) == len(rows) == 140, "DUPLICATE_LEGAL_SOURCE")
    width_path = BASE / "stage9c/target_profile.json"
    foundation = load(BASE / "mr_v2_integration/frozen_plan.json")
    require(digest(width_path.read_bytes()) == foundation["target_profile_sha256"], "TARGET_PROFILE_CHANGED")
    fixed = load(width_path)
    width = {"profile": fixed["profile"], "bound_identity": fixed["identity"], "current_identity": fixed["identity"]}
    verify_target_identity(width, RUNTIME)
    return rows, runtime_hash, width, {str(p.relative_to(ROOT)): digest(p.read_bytes())
                                       for p in (partition, archive, plan, width_path)}


def summarize(rows, groups):
    parsed = [row for row in rows if row["group"] in groups and row["parse"] == "OK"]
    summary = {}
    for rule in ADAPTERS:
        values = [row["rules"][rule] for row in parsed]
        counts = Counter()
        for row in values:
            counts.update(row["refusals"])
        summary[rule] = {"parsed_seeds": len(values), "ast_nodes": sum(r["nodes"] for r in values),
                         "relationships": sum(r["relationships"] for r in values),
                         "relation_sites": sum(r["sites"] for r in values),
                         "seeds_with_relation": sum(bool(r["sites"]) for r in values),
                         "eligible_sites": sum(len(r["qualified_offsets"]) for r in values),
                         "eligible_seeds": sum(bool(r["qualified_offsets"]) for r in values),
                         "no_related_structure_seeds": sum(not r["sites"] for r in values), "refusals": counts}
    return summary


def check_comparability(rows, summary, baseline, runtime_hash, provenance):
    require(baseline["runtime_sha256"] == runtime_hash and baseline["sources"] == provenance
            and baseline["relationship_definitions"] == RELATION_SCOPE, "COMPARISON_PROTOCOL_CHANGED")
    previous = {row["source"]: row for row in baseline["per_source"] if row["group"] != "standard_controls"}
    require(len(rows) == len(previous) == 132, "COMPARISON_DENOMINATOR_CHANGED")
    for current in rows:
        old = previous[current["source"]]
        require(all(old[key] == current[key] for key in ("id", "group", "sha256", "parse")),
                "COMPARISON_SOURCE_CHANGED")
        require(current["parse"] == "OK", "COMPARISON_PARSE_FAILED")
        for rule, stats in current["rules"].items():
            prior = old["rules"][rule]
            require(all(prior[key] == stats[key] for key in ("nodes", "relationships", "sites")),
                    "COMPARISON_RELATION_COUNT_CHANGED")
            require(len(stats["qualified_offsets"]) + sum(stats["refusals"].values()) == stats["sites"],
                    "COMPARISON_SITE_ACCOUNTING_CHANGED")
    require(all(stats["parsed_seeds"] == 132 for stats in summary["generated_native"].values()),
            "COMPARISON_NATIVE_DENOMINATOR_CHANGED")


def main(output, workers):
    from mr_v3_audit_scope import CONDITIONS

    seeds, runtime_hash, width, provenance = inputs()
    seeds = [seed for seed in seeds if seed["group"] != "standard_controls"]
    worker = partial(scan, runtime_hash=runtime_hash, width=width)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(worker, seeds))
    cohorts = {r["group"] for r in rows}
    summary = {key: summarize(rows, {key}) for key in sorted(cohorts)}
    summary["generated_native"] = summarize(rows, cohorts)
    baseline_path = BASE / "mr_v3_native_applicability/applicability.json.gz"
    with gzip.open(baseline_path, "rt", encoding="utf-8") as stream:
        baseline = json.load(stream)
    check_comparability(rows, summary, baseline, runtime_hash, provenance)
    payload = {"sources": provenance, "runtime_sha256": runtime_hash, "libclang": probe_libclang(),
               "archive_selection": "Same 100 engineering and 32 archived native sources as the frozen audit; standard controls excluded",
               "new_programs": 0, "new_compiler_process_calls": 0, "relationship_definitions": RELATION_SCOPE,
               "summary": summary, "per_source": rows}
    output.mkdir(parents=True, exist_ok=True)
    with (output / "applicability.json.gz").open("xb") as stream:
        data = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
        stream.write(gzip.compress(data, mtime=0))
    columns = ("rule", "cohort", "parsed_seeds", "ast_nodes", "relationships", "relation_sites", "seeds_with_relation",
               "eligible_sites", "eligible_seeds", "site_rate", "seed_rate", "no_related_structure_seeds",
               "refusals", "relation_definition", "standard_requirement", "edit_safety", "oracle_precondition",
               "implementation_limits")
    with (output / "applicability.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for key, rules in summary.items():
            for rule, stats in rules.items():
                _, standard, safety, oracle, limits = CONDITIONS[rule]
                row = {"rule": rule, "cohort": key, **stats, "relation_definition": RELATION_SCOPE[rule],
                       "standard_requirement": standard,
                       "edit_safety": safety, "oracle_precondition": oracle, "implementation_limits": limits}
                row["refusals"] = json.dumps(stats["refusals"], sort_keys=True)
                for rate, a, b in (("site_rate", "eligible_sites", "relation_sites"), ("seed_rate", "eligible_seeds", "parsed_seeds")):
                    row[rate] = stats[a] / stats[b] if stats[b] else ""
                writer.writerow(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    main(args.output, args.workers)
