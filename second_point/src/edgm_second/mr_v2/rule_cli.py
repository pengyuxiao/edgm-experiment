"""Shared command-line I/O for independently runnable C11 rule modules."""
import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..environment import PROJECT

RUNTIME = PROJECT.parent / "src/csmithedge/csmith/runtime"
EVIDENCE = PROJECT / "evidence/mr_v2_integration"
SPECIFICATION = PROJECT / "docs/MR_V2_SPECIFICATION_MATRIX.csv"


def specification(rule_id):
    with SPECIFICATION.open(encoding="utf-8-sig", newline="") as stream:
        return next(row for row in csv.DictReader(stream) if row["id"] == rule_id)


def print_record(value):
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2))


def load_json(path):
    return json.loads(Path(path).read_bytes())


def frozen_fixture(rule_id):
    """Check one archived pair and grade its two existing receipts offline."""
    from ..source_edit import digest
    from .integration import canonical, evaluate_observation

    frozen = load_json(EVIDENCE / "frozen_plan.json")
    oracle = next(row["oracle"] for row in frozen["cases"]
                  if row["oracle"]["action"]["rule_id"] == rule_id)
    width = None
    if rule_id == "V2-05":
        target_path = PROJECT / "evidence/stage9c/target_profile.json"
        target_bytes = target_path.read_bytes()
        if digest(target_bytes) != frozen["target_profile_sha256"]:
            raise ValueError("FROZEN_WIDTH_MODEL_CHANGED")
        model = json.loads(target_bytes)
        width = {"profile": model["profile"], "bound_identity": model["identity"],
                 "current_identity": model["identity"]}
    variant = Path(oracle["variant"]).read_bytes()
    cases = [row for row in load_json(EVIDENCE / "observations.json") if row["mr"] == rule_id]
    results = {}
    controls = set()
    for row in cases:
        if row["role"] == "control":
            process = row["process"]
            if (process["returncode"] != 0 or process["status"] != "ok"
                    or digest(Path(process["command"][-1]).read_bytes()) != oracle["action"]["source_sha256"]):
                raise ValueError("FROZEN_LEGAL_CONTROL_NOT_ACCEPTED")
            controls.add(row["compiler"])
            continue
        result = evaluate_observation(oracle, RUNTIME, variant, row["process"], row["compiler"],
                                      frozen["drivers"][row["compiler"]], target=width)
        if result["strict_status"] != row["comparison"]["status"]:
            raise ValueError("HISTORICAL_COMPARISON_CHANGED")
        results[row["compiler"]] = result["status"]
    if len(cases) != 4 or set(results) != {"gcc", "clang"} or controls != set(results):
        raise ValueError("FROZEN_FIXTURE_OBSERVATION_COUNT_CHANGED")
    return {"rule": rule_id, "fixture": "FROZEN_PAIRED_SOURCE_AND_RECEIPTS",
            "oracle_sha256": digest(canonical(oracle)), "control_sha256": oracle["action"]["source_sha256"],
            "variant_sha256": oracle["variant_sha256"], "automatic": results, "new_compiler_calls": 0}


def run_rule(rule, source_rule):
    spec = specification(rule.rule_id)
    args_parser = argparse.ArgumentParser(description=f'{rule.rule_id} {spec["name"]} — N1570 {rule.clause}')
    mode = args_parser.add_mutually_exclusive_group()
    mode.add_argument("--fixture", action="store_true", help="check archived paired fixture and receipts")
    mode.add_argument("--source", type=Path, help="one legal C source to analyze")
    args_parser.add_argument("--offset", type=int, help=f"exact physical byte offset for {source_rule[1]}")
    args_parser.add_argument("--output", type=Path, help="new path for the variant; refuses existing files")
    args_parser.add_argument("--runtime", type=Path, default=RUNTIME)
    args_parser.add_argument("--runtime-header-sha256")
    args_parser.add_argument("--target-model", type=Path, help="bound target model JSON for V2-05")
    args = args_parser.parse_args()
    if args.source:
        from .integration import prepare_rule

        if args.offset is None or args.offset < 0 or args.output is None:
            args_parser.error("--source requires a nonnegative --offset and an --output")
        if args.output.exists() or args.output.is_symlink():
            args_parser.error("--output already exists")
        target = load_json(args.target_model) if args.target_model else None
        plan, variant = prepare_rule(rule, source_rule, args.source, args.runtime, args.offset, args.output,
                                     target=target, runtime_header_sha256=args.runtime_header_sha256)
        if variant is not None:
            with Path(plan["variant"]).open("xb") as stream:
                stream.write(variant)
        print_record(plan)
        return 0 if variant is not None else 1
    if args.offset is not None or args.output is not None or args.target_model or args.runtime_header_sha256:
        args_parser.error("source planning options require --source")
    print_record(frozen_fixture(rule.rule_id) if args.fixture else spec)
    return 0


def run_spec(rule_id, legal_source, expected_kinds):
    """A specification-only module can verify its own legal AST fixture."""
    from ..ast_extract import main_file_nodes, parse_translation_unit

    spec = specification(rule_id)
    parser = argparse.ArgumentParser(description=f'{rule_id} {spec["name"]} — {spec["status"]}')
    parser.add_argument("--fixture", action="store_true", help="check the fixed legal AST only")
    args = parser.parse_args()
    if not args.fixture:
        print_record({**spec, "legal_fixture": legal_source})
        return 0
    with TemporaryDirectory(prefix="mr-v2-legal-fixture-") as directory:
        path = Path(directory) / "legal.c"
        source = legal_source.encode("ascii")
        tu = parse_translation_unit(path, RUNTIME, source_bytes=source)
        if any(d.severity >= 3 for d in tu.diagnostics):
            raise ValueError("LEGAL_AST_FIXTURE_REJECTED")
        kinds = [node.kind.name for node, _ in main_file_nodes(tu, path)]
        counts = {kind: kinds.count(kind) for kind, _ in expected_kinds}
        if counts != dict(expected_kinds):
            raise ValueError(f"LEGAL_AST_ROLES_CHANGED:{counts}")
    print_record({"rule": rule_id, "implementation": spec["status"], "fixture": "LEGAL_AST_ONLY",
                  "expected_roles": counts, "new_compiler_calls": 0})
    return 0
