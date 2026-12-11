"""Rebuild the pilot and native-source evidence without invoking a compiler."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from random import Random
from types import SimpleNamespace

from audit_mr_v2_native_eligibility import PARTITION, RUNTIME
from run_mr_v2_v207_pilot import ARCHIVE, DRIVERS, evaluate
from validate_mr_v2_method import load, save

from edgm_second.environment import PROJECT
from edgm_second.ast_extract import main_file_nodes, parse_translation_unit
from edgm_second.linucb import LinUCB, SYNTHETIC
from edgm_second.mr05_edit_validation import QualifiedSource
from edgm_second.mr_v2.array_use_impact import analyze
from edgm_second.mr_v2.frozen_features import FIELDS, SCHEMA
from edgm_second.mr_v2.legal_augmentation import augment_bound_assertion
from edgm_second.mr_v2.native import K, Snapshot, require
from edgm_second.mr_v2.v2_08_generic_match import decide as decide_generic
from edgm_second.source_edit import digest

BASE = PROJECT / "evidence"


def review_native(output):
    census = load(BASE / "mr_v2_native_eligibility/native_census.json")
    require(digest(PARTITION.read_bytes()) == census["partition_sha256"], "NATIVE_PARTITION_CHANGED")
    seeds = {row["seed_id"]: row for row in load(PARTITION)["groups"]["engineering"]}
    archive = BASE / "stage9a5"
    selection = {(row["seed"], row["offset"]): row for row in load(archive / "selection.json")["actions"]}
    actions = []
    for seed in census["per_seed"]:
        if not seed["array_qualified"]:
            continue
        seed_id = seed["seed"]
        q = QualifiedSource(seeds[seed_id]["source"], RUNTIME)
        require(digest(q.data) == seed["source_sha256"], "NATIVE_SOURCE_CHANGED")
        decls = {row["identity"]["declaration_offset"]: node for node, row in q.graph["declarations"].items()
                 if row["identity"]["node"] == row["identity"]["canonical_node"]
                 and row["identity"]["kind"] == "VAR_DECL"}
        for candidate in seed["array_qualified"]:
            offset = candidate["offset"]
            historic = selection.get((seed_id, offset))
            archived = archive / "actions" / historic["id"] if historic else None
            p1 = archived / "P1.c" if archived else output / "unmaterialized.c"
            witness, variant = q.witness(decls[offset], candidate["axis"], p1)
            require(digest(variant) == candidate["variant_sha256"]
                    and len(witness["targets"]) == candidate["target_count"], "NATIVE_WITNESS_CHANGED")
            if archived:
                sealed = load(archived / "barrier.json")
                require(load(archived / "Oracle.json", sealed["oracle_sha256"]) == witness
                        and p1.read_bytes() == variant, "HISTORIC_WITNESS_DRIFT")
            actions.append({"seed": seed_id, "offset": offset,
                            "historical_action": historic["id"] if historic else None,
                            **analyze(q, witness)})
    require(len(actions) == 225 and sum(bool(a["historical_action"]) for a in actions) == 24,
            "NATIVE_DENOMINATOR_CHANGED")
    samples = {}
    for name, pool in [("census", actions), ("historical", [a for a in actions if a["historical_action"]])]:
        counts = Counter((site["parent"]["role"], site["parent"]["status"])
                         for a in pool for site in a["sites"])
        samples[name] = {"declarations": len(pool), "seeds": len({a["seed"] for a in pool}),
                         "uses": sum(counts.values()),
                         "parent_roles": {f"{role}/{status}": n for (role, status), n in counts.items()},
                         "unknown_use_reasons": dict(Counter(site["parent"]["reason"] for a in pool
                            for site in a["sites"] if site["parent"]["status"] == "UNKNOWN")),
                         "all_immediate_consumers_classified": sum(
                             all(s["parent"]["status"] != "UNKNOWN" for s in a["sites"]) for a in pool)}
    save(output / "native_impact.json", {"schema": "mr-v2-v201-impact-v1", "summary": samples,
                                         "rows": actions})


def check_augmentation():
    plan = load(ARCHIVE / "plan.json")
    results = []
    for case in plan["cases"]:
        src = Path(case["source"])
        p0 = Path(case["p0"])
        reconstructed = augment_bound_assertion(src, RUNTIME, case["source_sha256"])
        require(reconstructed.data == p0.read_bytes(), "V207_CONTROL_RECONSTRUCTION_DRIFT")
        snaps = [Snapshot(path, RUNTIME, runtime_header_sha256=plan["runtime_header_sha256"])
                 for path in (src, p0)]
        fact = case["source_declaration"]
        references = []
        for index, snap in enumerate(snaps):
            i, = [i for i, n in enumerate(snap.ast.nodes)
                  if n.kind.name == "VAR_DECL" and n.location.offset == fact["offset"]]
            node = snap.ast.nodes[i]
            # A static object's USR includes the TU filename, which differs for P0.
            require(node.get_usr() and (index > 0 or node.get_usr() == fact["usr"])
                    and node.spelling == fact["name"] and node.type.get_size() == fact["size"]
                    and node.semantic_parent.kind.name == "TRANSLATION_UNIT"
                    and node.storage_class.name == "STATIC", "V207_DECLARATION_DRIFT")
            references.append([snap.ast.nodes[j].location.offset
                               for j in snap.refs(i, {K.DECL_REF_EXPR})])
        original, augmented = references
        require(original == fact["prior_reference_offsets"] and augmented[:len(original)] == original
                and len(augmented) == len(original) + 1 and augmented[-1] >= len(snaps[0].data),
                "V207_NEW_EDGE_OR_PREFIX_REFERENCE_DRIFT")
        results.append({"seed": case["seed_id"], "kind": fact["kind"], "size": fact["size"],
                        "usr": fact["usr"], "existing_references": len(original),
                        "new_reference_offset": augmented[-1], "declaration_offset": fact["offset"]})
    return results


def legal_generic_probe():
    """Check an unevaluated _Generic control bound to a seed object, using AST only."""
    results = []
    for case in load(ARCHIVE / "plan.json")["cases"]:
        path = Path(case["source"])
        original = path.read_bytes()
        ref = case["source_declaration"]
        require(digest(original) == case["source_sha256"], "GENERIC_PROBE_SOURCE_CHANGED")
        spelling = {"INT": "int", "UINT": "unsigned int", "LONG": "long"}[ref["kind"]]
        helper = f'edgm_generic_legal_{case["source_sha256"][:12]}'
        require(helper.encode() not in original, "GENERIC_PROBE_HELPER_COLLISION")
        suffix = (f'\n\nstatic int {helper}(void) {{\n'
                  f'    return _Generic(({spelling}){ref["name"]}, {spelling}: 1);\n}}\n')
        data = original + suffix.encode("ascii")
        tu = parse_translation_unit(path, RUNTIME, source_bytes=data)
        require(not any(d.severity >= 3 for d in tu.diagnostics), "GENERIC_PROBE_AST_REJECTED")
        nodes = [n for n, _ in main_file_nodes(tu, path) if n.location.offset >= len(original)]
        control, = [n for n in nodes if n.kind == K.GENERIC_SELECTION_EXPR]
        args = list(control.get_children())
        bound, = [n for n in nodes if n.kind == K.DECL_REF_EXPR]
        require(len(args) == 2 and args[0].kind == K.CSTYLE_CAST_EXPR
                and args[0].type.get_canonical().kind.name == ref["kind"]
                and args[0].extent.start.offset <= bound.location.offset < args[0].extent.end.offset
                and bound.referenced.canonical.location.offset == ref["offset"]
                and bound.referenced.canonical.get_usr() == ref["usr"],
                "GENERIC_PROBE_REFERENCE_UNPROVED")
        typ = {"levels": [{"kind": ref["kind"]}]}
        rule = decide_generic({"control": typ, "associations": [
            {"type": typ, "complete_non_vm": True}], "context_proven": True})
        require(rule.status == "ALLOWED", "GENERIC_PROBE_RULE_UNPROVED")
        results.append({"seed": case["seed_id"], "source_sha256": case["source_sha256"],
                        "legal_source_sha256": digest(data), "suffix": suffix,
                        "declaration": ref["usr"], "reference_offset": bound.location.offset,
                        "control_kind": ref["kind"], "local_rule": rule.status,
                        "edit_limit_from_source_review": "CAST_TYPE_OR_VALUE_OUTSIDE_SUBSET"})
    return results


def cold_start():
    rows = load(ARCHIVE / "native_review_and_features.json")["feature_rows"]
    vectors = {row["action_id"]: row["vector"] for row in rows}
    budget = 12
    records = []
    for seed in range(2101, 2111):
        rng = Random(seed)
        random_rows = rng.sample(rows, budget)
        model = LinUCB(seed, vectors, {"schema_version": SCHEMA, "dimension": len(FIELDS)},
                       f"offline-no-reward-{seed}", evidence_kind=SYNTHETIC)
        selected = []
        for _ in range(budget):
            choice = model.choose([SimpleNamespace(**row) for row in rows])
            selected.append(vars(choice))
            model.observe({"run_id": model.run_id, "evidence_kind": SYNTHETIC,
                           "action_id": choice.action_id,
                           "semantic_context_signature": choice.semantic_context_signature,
                           "prior_context_visit_count": 0, "reward_eligible": False})
        require(model.model.update_count == 0, "OFFLINE_UNEXPECTED_MODEL_UPDATE")
        for label, picked in (("uniform", random_rows), ("cold_start_linucb", selected)):
            records.append({"seed": seed, "policy": label, "actions": [r["action_id"] for r in picked],
                            "contexts": len({r["semantic_context_signature"] for r in picked}),
                            "sources": len({r["seed_id"] for r in picked})})
    return {"candidate_count": len(rows), "budget": budget, "accepted_feedback": 0, "model_updates": 0,
            "single_mr": "V2-01", "runs": records}


def review_pilot(output):
    plan = load(output / "frozen_pilot.json")
    rows = []
    blind = []
    for oracle in plan["oracle_rows"]:
        path = Path(oracle["variant"])
        path = output / path.name
        variant = path.read_bytes()
        require(digest(variant) == oracle["variant_sha256"], "PILOT_BYTES_CHANGED")
        for compiler in DRIVERS:
            stem = f"{path.stem}-{compiler}"
            receipt = load(output / f"{stem}-receipt.json")
            assessment = load(output / f"{stem}-assessment.json")
            require(assessment == evaluate(oracle, variant, receipt, compiler, plan["driver_set"][compiler]),
                    "PILOT_ASSESSMENT_REPLAY_DRIFT")
            rows.append({"action_id": oracle["action_id"], "compiler": compiler,
                         "returncode": receipt["returncode"], "diagnostic": assessment["standard_diagnostic"],
                         **assessment["project_dimensions"], "strict": assessment["comparison"]["status"],
                         "content": [c["status"] for c in assessment["content"]]})
            for d in assessment["observation"]["diagnostics"]:
                if d["severity"] in {"error", "fatal error"}:
                    blind.append({"id": stem + "-" + d["diagnostic_id"], "source_path": path.name,
                                  "source_sha256": oracle["variant_sha256"],
                                  "excerpt": "\n".join(variant.decode().splitlines()[-2:]),
                                  "raw_diagnostic": "\n".join(r["text"] for r in d["raw_lines"]),
                                  "compiler": f'{compiler} {plan["driver_set"][compiler]["version"]}',
                                  "arguments": " ".join(plan["flags"]), "clause": "6.6p6;6.7.10p2",
                                  "question": "诊断对断言表达式的语义陈述是否正确？请另记主定位角色。",
                                  "evidence": f"{stem}-receipt.json"})
    require(len(rows) == plan["maximum_calls"], "PILOT_OBSERVATION_COUNT_DRIFT")
    bindings = check_augmentation()
    generic_probes = legal_generic_probe()
    selection = cold_start()
    fields = ["id", "source_path", "source_sha256", "excerpt", "raw_diagnostic", "compiler",
              "arguments", "clause", "question", "evidence", "label", "rationale", "reviewer",
              "disagreement", "notes"]
    with (output / "blind_review.csv").open("x", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        writer.writerows(blind)
    save(output / "summary.json", {"rows": rows, "pilot_compiler_calls": len(rows),
                                    "seed_bound": bindings,
                                    "generic_legal_ast_only": generic_probes,
                                    "offline_selection": selection, "human_labels": 0,
                                    "confirmed_defects": 0, "learning_feedback_events": 0})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("stage", choices=("native", "pilot"))
    args = parser.parse_args()
    {"native": review_native, "pilot": review_pilot}[args.stage](args.output.resolve())
