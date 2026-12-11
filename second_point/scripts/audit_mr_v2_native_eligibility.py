"""Read-only engineering applicability census; no output programs or compiler runs."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
from types import SimpleNamespace

from edgm_second.aggregate_analysis import K
from edgm_second.c11_type_queries import kind
from edgm_second.environment import PROJECT
from edgm_second.expression_queries import ExpressionQueries
from edgm_second.mr05_edit_validation import QualifiedSource
from edgm_second.mr_v2.native import standalone_source
from edgm_second.native_array_analysis import operator
from edgm_second.source_edit import digest

ROOT = PROJECT.parent
PARTITION = PROJECT / "evidence/stage7b/seed_pool_partition.json"
RUNTIME = ROOT / "src/csmithedge/csmith/runtime"
RULES = tuple(f"V2-{i:02d}" for i in range(1, 9))
GATE = "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED"


def structural_sites(q):
    """Cheap structure counts on one AST. These are not qualification verdicts."""
    ast = q.ast
    expressions = ExpressionQueries(SimpleNamespace(ast=ast))
    sites = {rule: set() for rule in RULES}
    for i, node in enumerate(ast.nodes):
        k = node.kind
        if k == K.UNARY_OPERATOR and operator(node, "Unary") == "*":
            sites["V2-02"].add(i)
        elif k == K.BINARY_OPERATOR and operator(node, "Binary") == "=":
            if len(ast.children[i]) == 2 and all(
                    ast.nodes[child].type.get_canonical().kind.name == "RECORD" for child in ast.children[i]):
                sites["V2-04"].add(i)
        elif k == K.FIELD_DECL and node.is_bitfield():
            sites["V2-05"].add(i)
        elif k == K.CXX_UNARY_EXPR:
            operand = expressions.sizeof_expression(i)
            if operand is not None and ast.nodes[ast.peel(operand)].kind == K.MEMBER_REF_EXPR:
                sites["V2-06"].add(i)
        elif k == K.STATIC_ASSERT:
            sites["V2-07"].add(i)
        elif k == K.GENERIC_SELECTION_EXPR:
            sites["V2-08"].add(i)
    for e in q.graph["edges"]:
        if (e["kind"] == "ARGUMENT_TO_PARAMETER" and e["resolution"] == "direct"
                and e["parameter"] is not None and kind(e["before"]) == kind(e["adjusted"]) == "RECORD"):
            sites["V2-03"].add(e["call"])
    sites["V2-01"] = {i for i, d in q.graph["declarations"].items()
                      if d["identity"]["kind"] == "VAR_DECL" and d["type"]["rank"]}
    return sites


def scan(seed, *, output_path):
    q = QualifiedSource(seed["source"], RUNTIME)
    if q.graph["status"] != "OK" or digest(q.data) != seed["sha256"]:
        raise ValueError(f"Frozen AST/source mismatch: {seed['seed_id']}")
    gated = not standalone_source(q.data)
    if not gated:
        raise ValueError(f"New source needs explicit non-array admission evaluation: {seed['seed_id']}")
    structural = structural_sites(q)
    refused = Counter()
    qualified = []
    for i in sorted(structural["V2-01"]):
        try:
            witness, _ = q.witness(i, 0, output_path)
        except ValueError as exc:
            refused[str(exc)] += 1
        else:
            qualified.append({"offset": witness["declaration_offset"], "axis": 0,
                              "shape": [witness["proof"]["before"]["rank"],
                                        witness["proof"]["before"]["levels"][-1]["kind"]],
                              "variant_sha256": witness["p1_sha256"],
                              "target_count": len(witness["targets"])})
    return {"seed": seed["seed_id"], "source_sha256": seed["sha256"],
            "structure": {r: len(v) for r, v in structural.items()},
            "array_qualified": qualified, "array_refusals": refused,
            "standalone_gate": GATE}


def main(path):
    data = PARTITION.read_bytes()
    partition = json.loads(data)["groups"]
    if {k: len(v) for k, v in partition.items()} != {"engineering": 100, "preexperiment": 100, "formal_reserve": 300}:
        raise ValueError("Unexpected seed partition")
    seeds = partition["engineering"]
    if len({s["sha256"] for s in seeds}) != len(seeds):
        raise ValueError("Duplicate engineering sources")
    worker = partial(scan, output_path=path.parent / "unmaterialized-variant.c")
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(worker, seeds))
    result = {}
    refusals = Counter()
    for row in rows:
        refusals.update(row["array_refusals"])
    for rule in RULES:
        result[rule] = {
            "role_sites": sum(r["structure"][rule] for r in rows),
            "seeds_with_role": sum(bool(r["structure"][rule]) for r in rows),
            "qualified_positions": sum(len(r["array_qualified"]) for r in rows) if rule == "V2-01" else 0,
            "qualified_seeds": sum(bool(r["array_qualified"]) for r in rows) if rule == "V2-01" else 0,
            "refused_reasons": refusals if rule == "V2-01" else {GATE: 100},
            "refusal_unit": "array declarations at axis 0" if rule == "V2-01" else "sources rejected at entry",
        }
    with path.open("x", encoding="utf-8") as outfile:
        json.dump({"schema": "mr-v2-native-census-v1", "partition_sha256": digest(data),
                   "runtime_sha256": digest((RUNTIME / "csmith.h").read_bytes()),
                   "source_origin": "frozen_7b_engineering_unedited", "seeds": len(seeds),
                   "new_structure_augmented_sources": 0, "new_compiler_calls": 0,
                   "summary": result, "per_seed": rows}, outfile, ensure_ascii=False, indent=2, sort_keys=True)
        outfile.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output.resolve())
