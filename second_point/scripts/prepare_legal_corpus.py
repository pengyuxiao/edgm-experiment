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
from edgm_second.mr_v3.source_analysis import source_policy
from edgm_second.native_array_analysis import ArrayAnalysis
from edgm_second.source_edit import digest

DIVERSIFIER = EDGM / "scripts/00_mutate_diversify_syntax.py"
IMPLEMENTATION = EDGM / "src/edgm/mutators/diversify_syntax.py"
FEATURES = {getattr(K, kind): name for kind, name in (
    ("UNION_DECL", "union"), ("TYPEDEF_DECL", "typedef"), ("GOTO_STMT", "goto"),
    ("LABEL_STMT", "label"), ("ENUM_DECL", "enum"), ("ENUM_CONSTANT_DECL", "enumerator"),
    ("SWITCH_STMT", "switch"), ("CASE_STMT", "case"), ("DEFAULT_STMT", "default"),
    ("WHILE_STMT", "while"), ("DO_STMT", "do_while"), ("BREAK_STMT", "break"),
    ("CONTINUE_STMT", "continue"),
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


def seed_prefix_facts(path, runtime, limit, *, fragment_start=None):
    """Bind the preserved prefix to source-level AST and declaration identities."""
    ast = ArrayAnalysis(path, runtime)
    if any(d["severity"] >= Diagnostic.Error for d in ast.diagnostics):
        raise ValueError(f"LEGAL_AST_REQUIRED:{path.name}:{ast.diagnostics}")
    bindings = []
    for node in ast.nodes[1:]:
        if node.location.offset >= limit:
            if fragment_start is not None and node.location.offset >= fragment_start and node.referenced is not None:
                canonical = node.referenced.canonical.location
                if canonical.file and canonical.file.name == str(ast.path) and canonical.offset < limit:
                    raise ValueError("RELATION_CONTROL_BINDS_TO_SEED_PREFIX")
            continue
        target = node.referenced
        identity = ast.binding(target) if target is not None else None
        declaration = None if identity is None else (
            identity["kind"], identity["declaration_offset"], identity["offset"],
            identity["file"] if identity["file"] != str(ast.path) else "<main-file>",
            identity["declaration_file"] if identity["declaration_file"] != str(ast.path) else "<main-file>",
        )
        bindings.append((node.kind.name, node.location.offset, node.extent.end.offset,
                         node.spelling, node.type.get_canonical().spelling, declaration))
    return bindings


def stage_relation_control(source, output, fragment, runtime, *, prefix_facts=None):
    """Append one fixed, directive-free legal control to a private C11 P0 staging file."""
    original = source.read_bytes()
    if not source_policy(fragment)[0]:
        raise ValueError("RELATION_CONTROL_MUST_BE_DIRECTIVE_FREE")
    if prefix_facts is None:
        prefix_facts = seed_prefix_facts(source, runtime, len(original))
    separator = b"\n\n"
    data = original + separator + fragment
    with output.open("xb") as stream:
        stream.write(data)
    try:
        replayed = seed_prefix_facts(output, runtime, len(original), fragment_start=len(original) + len(separator))
        if source.read_bytes() != original or output.read_bytes() != data or replayed != prefix_facts:
            raise ValueError("LEGAL_SEED_PREFIX_OR_BINDINGS_CHANGED")
    except Exception:
        # This function owns the newly created staging file.
        output.unlink()
        raise
    return {"kind": "fixed_legal_relation_control", "base_sha256": digest(original),
            "fragment_sha256": digest(fragment), "P0_sha256": digest(data),
            "fragment_start": len(original) + len(separator), "prefix_facts_checked": len(replayed),
            "legality": "AST_VALID_ADMISSION_PENDING"}


def prepare(source, output, seed, *, strict=False, environment=None):
    """Publish only after dual acceptance, parsed AST, and a real byte change."""
    source, output = source.resolve(), output.resolve()
    if output.exists() or output == source:
        raise FileExistsError(output)
    original = source.read_bytes()
    if environment is None:
        environment = inspect_environment(load_config())
    if not environment["ready"]:
        raise ValueError("Configured C11 toolchain unavailable")
    runtime = Path(environment["runtime"]["path"])
    record = {"origin": "enriched", "seed": seed, "mode": "force-all", "strict": strict,
              "diversifier_sha256": digest(DIVERSIFIER.read_bytes()),
              "implementation_sha256": digest(IMPLEMENTATION.read_bytes()),
              "input": profile(source, runtime, bind_headers=True), "environment": environment,
              "control_admission": admission(source, environment, strict)}
    if (not record["input"]["ast_ok"] or
            not all(row["status"] == "ok" for row in record["control_admission"].values())):
        return {**record, "status": "INPUT_REJECTED"}
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(prefix=".edgm-corpus-", suffix=".c", dir=output.parent) as temporary:
        candidate = Path(temporary.name)
        record["diversification"] = run_process(
            [sys.executable, DIVERSIFIER, source, candidate, "--seed", str(seed), "--force-all"], 30)
        if record["diversification"]["status"] != "ok" or not candidate.is_file():
            return {**record, "status": "DIVERSIFIER_FAILED"}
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
        before = record["input"]["counts"]
        after = record["candidate"]["counts"]
        missing = [feature for feature, minimum in FORCED_GROWTH.items()
                   if after.get(feature, 0) - before.get(feature, 0) < minimum]
        if missing:
            return {**record, "status": "PARTIAL_STRUCTURE", "missing_growth": missing}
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
    args = parser.parse_args()
    if args.command == "profile":
        rows = [profile(path, load_config()["runtime"]) for path in args.source]
        print(json.dumps(rows, indent=2))
        return 0 if all(row["ast_ok"] for row in rows) else 1
    result = prepare(args.source, args.output, args.seed, strict=args.strict)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ACCEPTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
