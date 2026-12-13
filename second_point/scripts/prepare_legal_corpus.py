"""Reuse EIDETIC diversification with isolated C11 admission and AST profiling."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from clang.cindex import CursorKind as K, Diagnostic

from edgm_second.ast_extract import main_file_nodes, parse_translation_unit
from edgm_second.environment import EDGM, inspect_environment, load_config, run_process
from edgm_second.legal_source_preservation import IMPLEMENTATION, validate_diversification
from edgm_second.legal_c11_enrichment import IMPLEMENTATION as C11_IMPLEMENTATION, append_c11_relations
from edgm_second.source_edit import digest

DIVERSIFIER = EDGM / "scripts/00_mutate_diversify_syntax.py"
FEATURES = {getattr(K, kind): name for kind, name in (
    ("UNION_DECL", "union"), ("TYPEDEF_DECL", "typedef"), ("GOTO_STMT", "goto"),
    ("LABEL_STMT", "label"), ("ENUM_DECL", "enum"), ("ENUM_CONSTANT_DECL", "enumerator"),
    ("SWITCH_STMT", "switch"), ("CASE_STMT", "case"), ("DEFAULT_STMT", "default"),
    ("WHILE_STMT", "while"), ("DO_STMT", "do_while"), ("BREAK_STMT", "break"),
    ("CONTINUE_STMT", "continue"),
    ("STATIC_ASSERT", "static_assert"), ("GENERIC_SELECTION_EXPR", "generic_selection"),
    ("COMPOUND_LITERAL_EXPR", "compound_literal"), ("ALIGNED_ATTR", "alignment_attribute"),
)}


FORCED_GROWTH = {"typedef": 7, "enum": 2, "switch": 1, "case": 2, "default": 1,
                 "while": 2, "do_while": 4, "break": 3, "continue": 2}


def profile(path, runtime, *, bind_headers=False):
    path = path.resolve()
    original = path.read_bytes()
    tu = parse_translation_unit(path, runtime, source_bytes=original)
    errors = [str(item) for item in tu.diagnostics if item.severity >= Diagnostic.Error]
    counts = Counter()
    if not errors:
        for node, _ in main_file_nodes(tu, path):
            if node.kind in FEATURES:
                counts[FEATURES[node.kind]] += 1
            if (node.kind == K.TYPEDEF_DECL
                    and node.underlying_typedef_type.get_canonical().kind.name == "CONSTANTARRAY"):
                counts["constant_array_typedef"] += 1
            if node.kind == K.GOTO_STMT and node.referenced is not None and node.referenced.kind == K.LABEL_STMT:
                counts["bound_goto"] += 1
            if (node.kind == K.DECL_REF_EXPR and node.referenced is not None
                    and node.referenced.kind == K.ENUM_CONSTANT_DECL):
                counts["enumerator_reference"] += 1
    result = {"source": str(path), "sha256": digest(original), "ast_ok": not errors,
              "ast_errors": errors, "counts": dict(counts)}
    if bind_headers:
        headers = [Path(item.include.name).resolve() for item in tu.get_includes()]
        result["header_read_set"] = {str(header): digest(header.read_bytes()) for header in headers}
    return result


def admission_flags(runtime, strict):
    flags = ["-std=c11", "-fsyntax-only", "-I", str(runtime)]
    if strict:
        flags.append("-pedantic-errors")
    return flags


def admission(path, environment, strict):
    flags = admission_flags(environment["runtime"]["path"], strict)
    return {name: run_process([driver["path"], *flags, path], 30)
            for name, driver in environment["compilers"].items()}


def prepare(source, output, seed, *, strict=False, environment=None, mode="force-all"):
    """Publish only after dual acceptance, parsed AST, and a real byte change."""
    if mode not in {"force-all", "c11-relations"}:
        raise ValueError("Unknown enrichment mode")
    strict = strict or mode == "c11-relations"
    source, output = source.resolve(), output.resolve()
    if output.exists() or output == source:
        raise FileExistsError(output)
    original = source.read_bytes()
    if environment is None:
        environment = inspect_environment(load_config())
    if not environment["ready"]:
        raise ValueError("Configured C11 toolchain unavailable")
    runtime = Path(environment["runtime"]["path"])
    record = {"origin": "enriched", "seed": seed, "mode": mode, "strict": strict,
              "implementation_sha256": digest((IMPLEMENTATION if mode == "force-all" else C11_IMPLEMENTATION).read_bytes()),
              "input": profile(source, runtime, bind_headers=True), "environment": environment,
              "control_admission": admission(source, environment, strict)}
    if mode == "force-all":
        record["diversifier_sha256"] = digest(DIVERSIFIER.read_bytes())
    if (not record["input"]["ast_ok"] or
            not all(row["status"] == "ok" for row in record["control_admission"].values())):
        return {**record, "status": "INPUT_REJECTED"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(prefix=".edgm-corpus-", suffix=".c", dir=output.parent) as temporary:
        candidate = Path(temporary.name)
        if mode == "force-all":
            record["diversification"] = run_process(
                [sys.executable, DIVERSIFIER, source, candidate, "--seed", str(seed), "--force-all"], 30)
            if record["diversification"]["status"] != "ok" or not candidate.is_file():
                return {**record, "status": "DIVERSIFIER_FAILED"}
        else:
            try:
                record["preservation"] = append_c11_relations(source, candidate, runtime, seed)
            except ValueError as exc:
                return {**record, "status": "PRESERVATION_UNPROVED", "reason": str(exc)}
        data = candidate.read_bytes()
        if data == original or not data:
            return {**record, "status": "NO_CHANGE"}
        record["candidate"] = profile(candidate, runtime, bind_headers=True)
        record["candidate_admission"] = admission(candidate, environment, strict)
        if (not record["candidate"]["ast_ok"]
                or not all(row["status"] == "ok" for row in record["candidate_admission"].values())):
            return {**record, "status": "OUTPUT_REJECTED"}
        if record["candidate"]["header_read_set"] != record["input"]["header_read_set"]:
            return {**record, "status": "INCLUDE_CONTEXT_CHANGED"}
        if mode == "force-all":
            before = record["input"]["counts"]
            after = record["candidate"]["counts"]
            missing = [feature for feature, minimum in FORCED_GROWTH.items()
                       if after.get(feature, 0) - before.get(feature, 0) < minimum]
            if missing:
                return {**record, "status": "PARTIAL_STRUCTURE", "missing_growth": missing}
            try:
                record["preservation"] = validate_diversification(
                    source, candidate, runtime, seed, record["implementation_sha256"])
            except ValueError as exc:
                return {**record, "status": "PRESERVATION_UNPROVED", "reason": str(exc)}
        if source.read_bytes() != original or candidate.read_bytes() != data:
            return {**record, "status": "SOURCE_CHANGED"}
        with output.open("xb") as stream:
            stream.write(data)
    return {**record, "status": "ACCEPTED", "output": str(output), "sha256": digest(data)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("profile", help="Read-only main-file structure counts")
    inspect.add_argument("source", type=Path, nargs="+")
    enrich = commands.add_parser("prepare", help="Diversify and validate one authorized legal source")
    enrich.add_argument("source", type=Path)
    enrich.add_argument("output", type=Path)
    enrich.add_argument("--seed", required=True, type=int)
    enrich.add_argument("--strict", action="store_true", help="Also require -pedantic-errors")
    enrich.add_argument("--mode", choices=["force-all", "c11-relations"], default="force-all")
    args = parser.parse_args()
    if args.command == "profile":
        rows = [profile(path, load_config()["runtime"]) for path in args.source]
        print(json.dumps(rows, indent=2))
        return 0 if all(row["ast_ok"] for row in rows) else 1
    result = prepare(args.source, args.output, args.seed, strict=args.strict, mode=args.mode)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ACCEPTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
