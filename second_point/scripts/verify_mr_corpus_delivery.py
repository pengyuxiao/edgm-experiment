"""Verify 00 on three pinned seeds and classify every sealed fixed receipt."""
import argparse
from collections import Counter
from functools import partial
import gzip
import inspect
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from edgm_second.environment import EDGM
from edgm_second.mr_v3.integration import adapter, discover_positions, prepare
from edgm_second.mr_v3.quality import judge
from edgm_second.source_edit import digest

from prepare_legal_corpus import prepare as diversify
from validate_mr_fixed_corpus import (
    BASE, RUNTIME, archive_inputs, encode, load_toolchains, observe_cases, plan_cases, replay, require, seed,
)

ARCHIVE = BASE / "mr_fixed_corpus_acceptance.json.gz"
SEED_RULES = {"pair_0003": "V2-16", "pair_0462": "V3-02", "pair_0913": "V2-09"}


def implementation_audit(work, width):
    """Check every control through the real dispatcher with relocated physical coordinates."""
    audits = []
    for prior, source, expected in archive_inputs():
        action = prior["action"]
        rid = action["rule_id"]
        p0, p1 = (work / f"{rid}-relocated-{role}.c" for role in ("P0", "P1"))
        prefix = b"/* legal control moved down two lines */\n\n"
        p0.write_bytes(prefix + source)
        offset = len(prefix) + action["offset"]
        found = discover_positions(rid, p0, RUNTIME)
        require(offset in found["offsets"], f"RELOCATED_AST_IDENTITY_MISSING:{rid}")
        kwargs = {"target": width} if rid == "V2-05" else {}
        plan, data = prepare(rid, p0, RUNTIME, offset, p1, **kwargs)
        require(data == prefix + expected, f"RELOCATED_FIXED_PAIR_DRIFT:{rid}:{plan}")
        require(not p1.exists(), f"UNEXPECTED_PUBLISHED_VARIANT:{rid}")
        _, (_, _, implementation) = adapter(rid)
        if implementation is None:  # V2-01 uses the existing array-witness dispatch.
            from edgm_second.mr_v2.v2_01_subscript import array_witness
            implementation = array_witness
        if isinstance(implementation, partial):
            implementation = implementation.func
        module = Path(inspect.getsourcefile(implementation)).relative_to(EDGM)
        audits.append(dict(rule=rid, implementation=f"{module}:{inspect.getsourcelines(implementation)[1]}",
                           offset_before=action["offset"], relocated_offset=offset,
                           legal_sha256=digest(p0.read_bytes()), variant_sha256=digest(data),
                           status=plan["status"], standard_duty=plan["standard"]["diagnostic_obligation"]))
    return audits


def receipt_assessment(case, original, fresh, receipt):
    if original["category"] == "MATCH":
        category = "MATCH"
    elif case["plan"]["standard"]["diagnostic_obligation"] == "UNKNOWN":
        category = "STANDARD_DUTY_UNPROVED"
    elif not original["actual_errors"] and "-w" in receipt["command"]:
        category = "ERROR_FATAL_NOT_OBSERVED_SUPPRESSED_CAPTURE"
    else:
        category = "CATEGORY_REQUIRES_REVIEW"

    position = original["position_outcome"]
    if position == "POSITION_CONTRACT_DIFFERENCE":
        position = "EXACT_PROJECT_ANCHOR_DIFFERENCE"
    elif position == "UNKNOWN":
        if category == "STANDARD_DUTY_UNPROVED":
            position = "POSITION_NOT_MODELED_WITHOUT_DUTY"
        elif any(d["status"] == "UNKNOWN" and d["byte_offset"] is not None
                 for d in original["diagnostic_locations"]):
            position = "EXACT_REPORTED_POINT_NOT_ATTRIBUTED_TO_WITNESS"
        else:
            position = "POSITION_EVIDENCE_INSUFFICIENT"

    if original["content"] != fresh["content"]:
        content = "EVALUATOR_EXPLICIT_WORDING_OR_TYPE_EQUIVALENCE"
    elif fresh["content"] == "UNKNOWN":
        reasons = {review.get("reason") for review in fresh["content_reviews"]}
        if reasons & {"TARGET_IDENTITY_UNPROVED", "SOURCE_LOCATION_UNBOUND"}:
            content = "CONTENT_TARGET_NOT_BOUND"
        else:
            content = "WORDING_DOES_NOT_ESTABLISH_MODELED_CLAIM"
    else:
        content = fresh["content"]
    return dict(category=category, position=position, content=content)


def classify_archive():
    saved = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
    replay(saved)  # Independently check the historical reader before comparing.
    rows = []
    for row in saved["receipts"]:
        case = saved["frozen"]["cases"][row["case"]]
        driver = saved["frozen"]["drivers"][row["compiler"]]
        expected = row["evaluation"]
        current = judge(case["plan"], case["policy"], case["P1"].encode(), row["P1"], row["compiler"], driver["version"])
        assessments = receipt_assessment(case, expected, current, row["P1"])
        for k in ("category", "position_outcome", "standard_outcome", "diagnostic_locations"):
            require(current[k] == expected[k], f"SEALED_NONCONTENT_DRIFT:{row['case']}:{k}")
        rows.append(dict(case=row["case"], rule=case["rule"], compiler=row["compiler"],
                         archived={k: expected[k] for k in ("category", "position_outcome", "content", "standard_outcome")},
                         current={k: current[k] for k in ("category", "position_outcome", "content", "standard_outcome")},
                         assessment=assessments, actual_errors=expected["actual_errors"],
                         exact_diagnostic_locations=expected["diagnostic_locations"],
                         exact_expected_points=case["policy"]["positions"]["diagnostic_expectation"],
                         claims=current["content_reviews"]))
    return {"archive_sha256": digest(ARCHIVE.read_bytes()), "rows": rows,
            "assessment": {key: Counter(row["assessment"][key] for row in rows)
                           for key in ("category", "position", "content")},
            "content": {key: Counter(row[key]["content"] for row in rows) for key in ("archived", "current")}}


def execute(work):
    env, drivers, width = load_toolchains()
    protocol = {"seeds": SEED_RULES, "driver_hashes": {k: v["sha256"] for k, v in drivers.items()},
                "selection": "archive members sorted by manifest order at positions 1, 249, 499 (zero-based)",
                "maximum_P1_invocations": 6, "archive_sha256": digest(ARCHIVE.read_bytes())}
    (work / "protocol.json").write_bytes(encode(protocol))
    fixed_audit = implementation_audit(work, width)
    cases, origins = {}, {}
    for pair, rule in SEED_RULES.items():
        folder = work / pair
        folder.mkdir()
        enriched, origin = seed(folder, env, pair)
        repeated = diversify(folder / "S.c", folder / "repeat.c", origin["pair"]["expansion_seed"],
                             strict=True, environment=env)
        require(repeated["status"] == "ACCEPTED" and enriched.read_bytes() == (folder / "repeat.c").read_bytes(),
                f"NONREPRODUCIBLE_00_OUTPUT:{pair}:{repeated.get('reason')}")
        del repeated["environment"]
        origin["second_00_execution"] = repeated
        origins[pair] = origin
        cases.update(plan_cases(folder, enriched, origin, width, rules={rule}, arms=("augmented",)))
    require((work / "protocol.json").read_bytes() == encode(protocol), "FROZEN_DELIVERY_PROTOCOL_CHANGED")
    integrated = observe_cases(work, cases, origins, env, drivers)
    replay(json.loads(encode(integrated)), rules=set(SEED_RULES.values()), arms=("augmented",))
    return dict(protocol=protocol, relocated_formal_controls=fixed_audit, integrated=integrated,
                archived_receipt_classification=classify_archive())


def replay_delivery(path):
    result = json.loads(gzip.decompress(path.read_bytes()))
    require(json.loads(encode(classify_archive())) == result["archived_receipt_classification"],
            "ARCHIVED_CLASSIFICATION_DRIFT")
    replay(result["integrated"], rules=set(SEED_RULES.values()), arms=("augmented",))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output", type=Path)
    action.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.replay:
        result = replay_delivery(args.replay)
    else:
        require(not args.output.exists(), "OUTPUT_ALREADY_EXISTS")
        with TemporaryDirectory(prefix="edgm-corpus-delivery-") as folder:
            result = execute(Path(folder))
        with args.output.open("xb") as stream:
            stream.write(gzip.compress(encode(result), mtime=0))
    print(json.dumps({"new_fixed": result["integrated"]["summary"],
                      "archive_classification": result["archived_receipt_classification"]["assessment"],
                      "content": result["archived_receipt_classification"]["content"]}, indent=2))
