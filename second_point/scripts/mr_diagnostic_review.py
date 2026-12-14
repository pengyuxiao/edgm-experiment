"""Build and score a blind workbook from the 114 already recorded observations."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import shlex

from mr_v2_manual_labeling import (
    AXES, COORDINATE, EVIDENCE, automated_value, axis_score, digest, edit_display, evidence_ref,
    instructions, json_bytes, load, load_labels, location, score_labels, style, write_workbook,
)

FROZEN = EVIDENCE / "mr_fixed_corpus_acceptance.json.gz"
DELIVERY = EVIDENCE / "mr_corpus_delivery.json.gz"
OUTPUT = EVIDENCE / "mr_independent_diagnostic_review"
BOOK = "MR_DIAGNOSTIC_BLIND_REVIEW.xlsx"
MAPPING = "scoring_mapping.json"
SCHEMA = "mr-unified-blind-review-v1"
COUNT = 114


def read_archive(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def chunked_fields(title, value, *, label_lines=False):
    """Keep full text across cells without Excel's cell-length/row-height clipping."""
    lines = value.splitlines(keepends=True)
    if not lines:
        yield title, ""
        return
    for i, line in enumerate(lines, 1):
        text = f"{i:>4} │ {line}" if label_lines else line
        for start in range(0, len(text), 2400):
            yield f"{title} · {i}" + (f"（续 {start // 2400}）" if start else ""), text[start:start + 2400]


def coordinates(receipt, recorded, p1, path):
    raw = [f"{row}:{column} {severity}" for row, column, severity in COORDINATE.findall(receipt["stderr"])]
    physical = []
    for loc in recorded:
        if type(loc.get("byte_offset")) is int and loc.get("file") == path:
            physical.append(f"{loc['file']}  报告 {loc['line']}:{loc['column']} "
                            f"({loc.get('coordinate_kind')})；"
                            f"物理 1 基行:字节列 {location(p1, loc['byte_offset'])}，"
                            f"字节偏移 {loc['byte_offset']}")
    return ("原始行列\n" + "\n".join(raw or ["无可见坐标"]) + "\n已保存的物理位置\n"
            + "\n".join(physical or ["无可用物理位置"]))


def automated(evaluation):
    category, position, content = (evaluation[k] for k in ("category", "position_outcome", "content"))
    # A proved distinct point is a negative result under the project coordinate contract only.
    dimensions = {"category": category, "exact_position":
                  "MISMATCH" if position == "POSITION_CONTRACT_DIFFERENCE" else position, "content": content}
    fields = evaluation["modeled_field_results"]
    complete = (category in {"MATCH", "MISMATCH"} and dimensions["exact_position"] in {"MATCH", "MISMATCH"}
                and content in {"CORRECT", "INCORRECT"} and fields
                and all(row and set(row.values()) <= {"CORRECT", "INCORRECT"} for row in fields))
    return {"dimensions": dimensions, "coverage": "COMPLETE" if complete else "PARTIAL",
            "modeled_field_results": fields}


def collect():
    delivery = read_archive(DELIVERY)
    require(digest(FROZEN.read_bytes()) == delivery["archived_receipt_classification"]["archive_sha256"],
            "FROZEN_DIAGNOSTIC_ARCHIVE_CHANGED")
    integrated = delivery["integrated"]
    frozen = read_archive(FROZEN)
    reviewed = {(item["case"], item["compiler"]): item
                for item in delivery["archived_receipt_classification"]["rows"]}
    require(len(reviewed) == len(frozen["receipts"]) == 108 and len(integrated["receipts"]) == 6,
            "RECEIPT_DENOMINATOR_CHANGED")
    result = []
    for path, data, prefix in ((FROZEN, frozen, ""), (DELIVERY, integrated, "/integrated")):
        seal = data["frozen"]
        require(digest(json_bytes(seal)) == data["precompiler_sha256"], "PREOBSERVATION_SEAL_CHANGED")
        for i, row in enumerate(data["receipts"]):
            key, compiler = row["case"], row["compiler"]
            case = seal["cases"][key]
            plan, p0, p1 = case["plan"], case["P0"].encode(), case["P1"].encode()
            legal, receipt = row["P0"], row["P1"]
            archived = row["evaluation"]
            if path == FROZEN:
                summary = reviewed.pop((key, compiler))
                # Preserve per-fact and per-diagnostic status from the saved current-reader assessment.
                claims = summary["claims"]
                fields = [{name: entry.get("claims", {}).get(name, {}).get("status", "UNRESOLVED")
                           for name in case["policy"]["content"]["facts"]} for entry in claims]
                current = {**summary["current"], "modeled_field_results": fields}
            else:
                current = archived
            require(digest(p0) == plan["action"]["source_sha256"] and digest(p1) == plan["variant_sha256"],
                    "FROZEN_SOURCE_CHANGED")
            require(legal["command"][-1] == plan["action"]["source"] and receipt["command"][-1] == plan["variant"],
                    "RECEIPT_NOT_BOUND_TO_SOURCE")
            version = seal["drivers"][compiler]["version"]
            clause = plan["standard"].get("constraint") or plan["standard"]["related_rules"]
            fields = [
                ("编译器版本", f"{compiler} {version}"),
                ("C11 阅读条款", f"{clause}；另见 §5.1.1.3"),
                ("P0 命令", shlex.join(legal["command"])),
                ("P1 命令", shlex.join(receipt["command"])),
                ("退出码", f"P0 {legal['returncode']} / P1 {receipt['returncode']}"),
                ("精确诊断坐标（保留原列单位）",
                 coordinates(receipt, archived["diagnostic_locations"], p1, plan["variant"])),
                ("修改范围（1 基字节列、右端不含）", edit_display(plan, p0, p1)),
            ]
            for label, text, show_lines in (
                ("P1 stderr 原文", receipt["stderr"], False), ("P1 stdout 原文", receipt["stdout"], False),
                ("P0 stderr 原文", legal["stderr"], False), ("P0 stdout 原文", legal["stdout"], False),
                ("P0 源码", case["P0"], True), ("P1 源码", case["P1"], True),
            ):
                fields.extend(chunked_fields(label, text, label_lines=show_lines))
            mapping = {
                "case": key, "mr_id": case["rule"], "compiler": compiler,
                "source_hashes": {"P0": digest(p0), "P1": digest(p1)},
                "plan": evidence_ref(path, f"{prefix}/frozen/cases/{key}/plan"),
                "receipt": evidence_ref(path, f"{prefix}/receipts/{i}"),
                "automated": automated(current),
            }
            result.append((fields, mapping))
    require(not reviewed and len(result) == COUNT, "UNMATCHED_REVIEW_RECEIPT")
    random.Random(20261214).shuffle(result)
    return result


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def review_instructions(sheet):
    instructions(sheet)
    sheet["A1"] = "114 条诊断独立盲审"
    sheet["B1"] = "每行是一条固定回执。相同规则的不同配置和载体分开判定，汇总时可能相关。"
    sheet.cell(11, 1, "位置依据")
    sheet.cell(11, 2, "请分别判断定位与违规节点是否精确关联，并在依据中记录其他合理的精确归因点。"
                       "自动结果中的项目合同差异与人工语义归因可不同。")
    sheet.cell(12, 1, "评分口径")
    sheet.cell(12, 2, "错误为正类。留空为未审核。类别、位置、内容分别评分；弃权、未表达和不适用单列。")
    for r in (11, 12):
        style(sheet.cell(r, 1), heading=True)
        style(sheet.cell(r, 2))
        sheet.row_dimensions[r].height = 35


def semantic_groups(samples):
    """Collapse byte-identical control fragments across carriers and compilers."""
    frozen_ref, delivery_ref = (evidence_ref(path) for path in (FROZEN, DELIVERY))
    trusted = {ref["path"]: (ref["sha256"], read_archive(path))
               for ref, path in ((frozen_ref, FROZEN), (delivery_ref, DELIVERY))}
    groups = defaultdict(list)
    exact_pairs, receipt_keys = set(), set()
    for sample_id, row in samples.items():
        plan, receipt = row["plan"], row["receipt"]
        path = receipt["path"]
        require(path in trusted and plan["path"] == path
                and plan["sha256"] == receipt["sha256"] == trusted[path][0],
                "UNTRUSTED_REVIEW_ARCHIVE")
        archive = trusted[path][1]
        prefix = ""
        if path == delivery_ref["path"]:
            archive, prefix = archive["integrated"], "/integrated"
        case_key = row["case"]
        pointer = receipt["json_pointer"]
        head = f"{prefix}/receipts/"
        suffix = pointer.removeprefix(head)
        require(pointer.startswith(head) and suffix.isascii() and suffix.isdecimal()
                and int(suffix) < len(archive["receipts"]) and (path, pointer) not in receipt_keys,
                "UNBOUND_OR_DUPLICATE_RECEIPT_POINTER")
        receipt_keys.add((path, pointer))
        captured = archive["receipts"][int(suffix)]
        require(captured["case"] == case_key and captured["compiler"] == row["compiler"]
                and plan["json_pointer"] == f"{prefix}/frozen/cases/{case_key}/plan",
                "UNBOUND_REVIEW_CASE")
        case = archive["frozen"]["cases"][case_key]
        p0, p1 = case["P0"].encode(), case["P1"].encode()
        pair = digest(p0), digest(p1)
        require(tuple(row["source_hashes"][k] for k in ("P0", "P1")) == pair and row["mr_id"] == case["rule"],
                "REVIEW_CASE_SOURCE_CHANGED")
        exact_pairs.add(pair)
        evidence = case["augmentation"]
        split = evidence["fragment_start"] if evidence else 0
        require(type(split) is int and 0 <= split < min(len(p0), len(p1)) and p0[:split] == p1[:split],
                "UNPROVED_CARRIER_PREFIX")
        left, right = digest(p0[split:]), digest(p1[split:])
        if evidence:
            require(left == evidence["fragment_sha256"], "REVIEW_FRAGMENT_CHANGED")
        groups[(case["rule"], left, right)].append(sample_id)
    return groups, len(exact_pairs)


def case_statistics(groups, labels, samples):
    axes = {}
    for axis, index in AXES.items():
        evidence = []
        for members in groups.values():
            rows = [(labels[site][index], automated_value(samples[site]["automated"], axis),
                     samples[site]["automated"]["dimensions"][axis]) for site in members]
            evidence.append(axis_score(rows))
        covered = [item for item in evidence if item["scored_both_determinate"]]
        eligible = [item for item in evidence if item["human_determinate"]]
        axes[axis] = {
            "cases_with_determinate_human_labels": len(eligible),
            "cases_with_determinate_comparisons": len(covered),
            "macro_accuracy": (sum(item["accuracy"]["value"] for item in covered) / len(covered) if covered else None),
            "macro_abstention_rate": (sum(item["abstention_rate"]["value"] for item in eligible) / len(eligible)
                                      if eligible else None),
        }
    return axes


def score_study(workbook, mapping):
    document = load(mapping)
    samples = document["samples"]
    require(document["schema"] == SCHEMA and len(samples) == COUNT, "REVIEW_PROTOCOL_CHANGED")
    labels = load_labels(workbook, samples)
    groups, carriers = semantic_groups(samples)
    result = score_labels(labels, samples, SCHEMA)
    result["denominators"] = {
        "diagnostic_observations": len(labels), "distinct_full_source_pairs": carriers,
        "semantic_fixture_cases": len(groups),
        "case_sizes": dict(Counter(len(ids) for ids in groups.values())),
        "grouping": "MR identity + exact P0/P1 fragment hashes; verified carrier prefix removed",
        "statistical_independence_demonstrated": False,
    }
    result["case_axes"] = case_statistics(groups, labels, samples)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    build = sub.add_parser("build")
    build.add_argument("--output-dir", type=Path, default=OUTPUT)
    evaluate = sub.add_parser("score")
    evaluate.add_argument("workbook", type=Path)
    evaluate.add_argument("--mapping", type=Path, default=OUTPUT / MAPPING)
    args = parser.parse_args()
    if args.operation == "build":
        print(write_workbook(args.output_dir, collect(), workbook_name=BOOK, mapping_name=MAPPING,
                             schema=SCHEMA, instruction_writer=review_instructions))
    else:
        print(json_bytes(score_study(args.workbook, args.mapping)).decode(), end="")


if __name__ == "__main__":
    main()
