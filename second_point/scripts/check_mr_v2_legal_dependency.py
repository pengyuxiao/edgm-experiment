"""Counterfactual legal-source checks for seed-bound declarations in V2-07/08."""
import argparse
from collections import Counter
from pathlib import Path
import re

from audit_mr_v2_native_eligibility import RUNTIME
from validate_mr_v2_method import load, save

from edgm_second.aggregate_analysis import K
from edgm_second.ast_extract import main_file_nodes, parse_translation_unit
from edgm_second.environment import PROJECT
from edgm_second.mr_v2.native import require
from edgm_second.source_edit import digest

BASE = PROJECT / "evidence"
SPELLINGS = {"INT": "int", "UINT": "unsigned int", "LONG": "long"}


def main_nodes(path, data):
    tu = parse_translation_unit(path, RUNTIME, source_bytes=data)
    require(not any(d.severity >= 3 for d in tu.diagnostics), "LEGAL_DEPENDENCY_AST_INVALID")
    return tu, list(main_file_nodes(tu, path))


def declared_inputs(nodes):
    original_refs = Counter(n.referenced.canonical.get_usr() for n, _ in nodes
                            if n.kind == K.DECL_REF_EXPR and n.referenced is not None)
    available = {}
    for n, parent in nodes:
        if (n.kind != K.VAR_DECL or parent is None or parent.kind != K.TRANSLATION_UNIT
                or n.storage_class.name != "STATIC" or n != n.canonical
                or not re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*", n.spelling, re.ASCII)
                or not original_refs[n.get_usr()]):
            continue
        t = n.type.get_canonical()
        qualifiers = (t.is_const_qualified(), t.is_volatile_qualified())
        key = (t.kind.name, *qualifiers)
        if t.kind.name in SPELLINGS and 1 <= t.get_size() <= 16 and key not in available:
            available[key] = {"name": n.spelling, "canonical_usr": n.get_usr(),
                              "offset": n.location.offset, "kind": t.kind.name,
                              "size": t.get_size(), "const": qualifiers[0], "volatile": qualifiers[1],
                              "original_reference_count": original_refs[n.get_usr()],
                              "scope": "FILE", "linkage": n.linkage.name}
    return available


def probes(path, original, target, tag):
    name = target["name"]
    spelling = SPELLINGS[target["kind"]]
    helper = f"edgm_dependency_check_{tag}"
    require(not re.search(rb"\b" + helper.encode() + rb"\w*\b", original), "PROBE_NAME_COLLISION")

    def assertion(operand):
        return (f'\n\nenum {{ {helper} = sizeof({operand}) }};\n'
                f'_Static_assert({helper}, "nonzero object size");\n')

    def generic(operand, parameter):
        return (f'\n\nstatic int {helper}({parameter}) {{\n'
                f'    return _Generic(({spelling}){operand}, {spelling}: 1);\n}}\n')

    definitions = (
        ("V2-07", "SEED_BOUND", assertion(name)),
        ("V2-07", "DETACHED_EQUAL_TYPE", assertion(spelling)),
        ("V2-08", "SEED_BOUND", generic(name, "void")),
        ("V2-08", "DETACHED_EQUAL_TYPE", generic("0", "void")),
        ("V2-08", "SHADOWED_SAME_SPELLING", generic(name, f"{spelling} {name}")),
    )
    results = []
    for mr, mode, suffix in definitions:
        data = original + suffix.encode("ascii")
        tu, nodes = main_nodes(path, data)
        appended = [n for n, _ in nodes if n.location.offset >= len(original)]
        references = [n for n in appended if n.kind == K.DECL_REF_EXPR and n.referenced is not None]
        original_edges = [n for n in references if n.referenced.canonical.get_usr() == target["canonical_usr"]
                          and n.referenced.canonical.location.offset == target["offset"]]
        require(len(original_edges) == int(mode == "SEED_BOUND"), "LEGAL_PROBE_UNEXPECTED_SEED_EDGE")
        selected_parameter = [n for n in references if n.referenced.kind == K.PARM_DECL
                              and n.spelling == name and n.referenced.location.offset >= len(original)]
        require(len(selected_parameter) == int(mode == "SHADOWED_SAME_SPELLING"),
                "LEGAL_PROBE_SHADOWING_UNPROVED")
        if mr == "V2-07":
            enum, = [n for n in appended if n.kind == K.ENUM_CONSTANT_DECL]
            assertion_ref, = [n for n in references if n.referenced.canonical == enum.canonical]
            require(enum.enum_value == target["size"] and assertion_ref.spelling == helper,
                    "LEGAL_PROBE_ENUM_VALUE_CHANGED")
            outcome = {"size_value": enum.enum_value, "assertion_ref": assertion_ref.location.offset,
                       "assertion_ref_usr": assertion_ref.referenced.get_usr()}
        else:
            expression, = [n for n in appended if n.kind == K.GENERIC_SELECTION_EXPR]
            control, association = list(expression.get_children())
            require(control.kind == K.CSTYLE_CAST_EXPR and control.type.get_canonical().kind.name == target["kind"]
                    and association.kind == K.INTEGER_LITERAL and expression.type.kind.name == "INT",
                    "LEGAL_PROBE_GENERIC_CONVERSION_CHANGED")
            outcome = {"control_type": control.type.get_canonical().kind.name,
                       "result_type": expression.type.kind.name}
        results.append({"mr": mr, "mode": mode, "legal_source_sha256": digest(data), "suffix": suffix,
                        "new_original_edges": [n.location.offset for n in original_edges],
                        "shadow_parameter_edges": [n.location.offset for n in selected_parameter],
                        "static_result": outcome})
    return results


def check():
    frozen = load(BASE / "mr_v2_finalization/plan.json")
    rows = []
    for case in frozen["cases"]:
        path = Path(case["source"])
        data = path.read_bytes()
        require(digest(data) == case["source_sha256"], "LEGAL_PROBE_SOURCE_DRIFT")
        tu, nodes = main_nodes(path, data)
        available = declared_inputs(nodes)
        for index, (_, target) in enumerate(sorted(available.items())):
            rows.append({"seed": case["seed_id"], "original_sha256": case["source_sha256"], "target": target,
                         "probes": probes(path, data, target, f'{case["source_sha256"][:12]}_{index}')})
    counts = Counter(f'{p["mr"]}/{p["mode"]}' for row in rows for p in row["probes"])
    return {"schema": "mr-v2-legal-binding-counterfactual-v1", "sources": len(frozen["cases"]),
            "selection": "first file scope static referenced declaration per canonical kind and cv pair",
            "selected_declarations": len(rows), "counts": dict(counts), "rows": rows, "compiler_calls": 0,
            "tool_role": "libclang legal AST only", "true_negative_observations": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check())
