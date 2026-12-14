"""Build the MR V2 blind-review workbook and score labels offline (openpyxl required)."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import shlex

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
OUTPUT = EVIDENCE / "mr_v2_manual_labeling"
WORKBOOK = OUTPUT / "MR_V2_MANUAL_LABELING.xlsx"
MAPPING = OUTPUT / "sample_mapping.json"
STANDARD = "https://www.sigbus.info/n1570"
SCHEMA = "mr-v2-blind-review-v1"
LABELS = ("P0 是否合法", "P1 是否合法", "P1 是否有强制诊断义务",
          "诊断类别是否正确", "诊断位置是否准确", "诊断内容是否正确", "是否存在诊断缺陷",
          "判断依据", "无法判断的原因", "审核员（可选）")
HEADERS = ("样本编号", "编译器版本", "阅读样本", *LABELS)
AXES = {"category": 3, "exact_position": 4, "content": 5}
YES_NO = ("是", "否", "无法判断")
QUALITY = ("正确", "错误", "无法判断", "不适用")
OPTIONS = {0: YES_NO, 1: YES_NO, 2: YES_NO, 3: QUALITY, 4: QUALITY,
           5: (*QUALITY, "未表达"), 6: YES_NO}
COORDINATE = re.compile(r"^.+?:(\d+):(\d+):\s*(fatal error|error|warning|note):", re.M)


def digest(data):
    return sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def load(path):
    return json.loads(path.read_bytes())


def evidence_ref(path, pointer=""):
    return {"path": path.relative_to(ROOT.parent).as_posix(), "sha256": digest(path.read_bytes()),
            "json_pointer": pointer}


def location(data, offset):
    if not 0 <= offset <= len(data):
        raise ValueError("编辑范围超出源码")
    newline = b"\n"
    return f"{data.count(newline, 0, offset) + 1}:{offset - data.rfind(newline, 0, offset)}"


def numbered(data):
    return "\n".join(f"{i:>3} │ {line}" for i, line in enumerate(data.decode().splitlines(), 1))


def edit_display(plan, p0, p1):
    parts, descriptions = [], []
    cursor = shift = 0
    for edit in sorted(plan["edits"], key=lambda row: (row["start"], row["end"])):
        start, end = edit["start"], edit["end"]
        previous, replacement = (edit[field].encode() for field in ("before", "after"))
        if not cursor <= start <= end <= len(p0) or p0[start:end] != previous:
            raise ValueError("冻结编辑与 P0 不一致")
        parts.extend((p0[cursor:start], replacement))
        start_p1 = start + shift
        end_p1 = start_p1 + len(replacement)
        descriptions.append(
            f"P0 [{location(p0, start)}, {location(p0, end)})  →  "
            f"P1 [{location(p1, start_p1)}, {location(p1, end_p1)})\n"
            f"  {json.dumps(edit['before'], ensure_ascii=False)} → {json.dumps(edit['after'], ensure_ascii=False)}")
        shift += len(replacement) - len(previous)
        cursor = end
    if b"".join([*parts, p0[cursor:]]) != p1:
        raise ValueError("无法由冻结编辑恢复 P1")
    return "\n".join(descriptions)


def collect():
    foundation_path = EVIDENCE / "mr_v2_foundation/fixed_regression.json"
    integration = EVIDENCE / "mr_v2_integration"
    plan_path = integration / "frozen_plan.json"
    observation_path = integration / "observations.json"
    reference_path = EVIDENCE / "mr_v2_independent_evaluation/results.json"
    external = load(reference_path)["project_regression"]
    for file, expected in external["source_artifact_hashes"].items():
        if digest((ROOT.parent / file).read_bytes()) != expected:
            raise ValueError(f"历史证据哈希不符：{file}")
    reference = {(row["rule"], row["compiler"]): (i, row)
                 for i, row in enumerate(external["rows"])}
    samples = []

    def append(plan, p0, p1, compiler, driver, legal, variant, receipt_ref, legal_ref, plan_ref):
        action = plan["action"]
        rule = action["rule_id"]
        for data, sha in ((p0, action["source_sha256"]), (p1, plan["variant_sha256"])):
            if digest(data) != sha:
                raise ValueError(f"源码与冻结身份不一致：{rule}")
        for process, path in ((legal, action["source"]), (variant, plan["variant"])):
            if process["command"][-1] != path:
                raise ValueError(f"回执与源码身份不一致：{rule}")
        index, automated = reference.pop((rule, compiler))
        standard = plan["standard"]
        clause = standard.get("constraint") or standard["related_rules"]
        label = f"{compiler.upper() if compiler == 'gcc' else 'Clang'} {driver['version']}"
        coords = "\n".join(f"{a}:{b}  {severity}" for a, b, severity in COORDINATE.findall(variant["stderr"]))
        fields = [
            ("编译器版本", label), ("C11 阅读条款", f"{clause}；另见 §5.1.1.3"),
            ("P0 完整源码", p0.decode()), ("P1 完整源码", p1.decode()),
            ("修改范围与片段（1 基字节列，右端不含）", edit_display(plan, p0, p1)),
            ("P0 完整命令", shlex.join(legal["command"])), ("P1 完整命令", shlex.join(variant["command"])),
            ("退出码", f"P0 {legal['returncode']} / P1 {variant['returncode']}"),
            ("P1 诊断行列（编译器原坐标）", coords or "无可见坐标"),
            ("P1 stderr 原文", variant["stderr"]), ("P1 stdout 原文", variant["stdout"]),
            ("P0 stderr 原文", legal["stderr"]), ("P0 stdout 原文", legal["stdout"]),
            ("P0 带行号视图", numbered(p0)), ("P1 带行号视图", numbered(p1)),
        ]
        mapping = {"mr_id": rule, "compiler": compiler, "version": driver["version"],
                   "action_id": plan["action_id"], "p0_sha256": digest(p0), "p1_sha256": digest(p1),
                   "plan": plan_ref, "p0_receipt": legal_ref, "p1_receipt": receipt_ref,
                   "automated_reference": evidence_ref(reference_path, f"/project_regression/rows/{index}"),
                   "automated": {"dimensions": automated["dimensions"], "coverage": automated["scope"],
                                 "modeled_field_results": automated["modeled_field_results"]}}
        samples.append((fields, mapping))

    foundation = load(foundation_path)
    for i, case in enumerate(foundation["cases"]):
        for compiler, entry in sorted(case["observations"].items()):
            path = f"/cases/{i}/observations/{compiler}"
            append(case["oracle"], case["P0"].encode(), case["P1"].encode(), compiler,
                   foundation["drivers"][compiler], entry["legal"], entry["variant"],
                   evidence_ref(foundation_path, path + "/variant"),
                   evidence_ref(foundation_path, path + "/legal"),
                   evidence_ref(foundation_path, f"/cases/{i}/oracle"))

    plan_set = load(plan_path)
    observations = load(observation_path)
    observations_by_key = {(r["mr"], r["compiler"], r["role"]): (i, r)
                           for i, r in enumerate(observations)}
    if len(observations_by_key) != len(observations):
        raise ValueError("历史回执身份重复")
    for i, case in enumerate(plan_set["cases"]):
        plan = case["oracle"]
        rule = plan["action"]["rule_id"]
        # Archive paths in the plans use the original checkout prefix.
        p0_path = Path(plan["action"]["source"])
        if "second_point" not in p0_path.parts:
            raise ValueError("无法定位 P0 存档")
        p0_path = ROOT.joinpath(*p0_path.parts[p0_path.parts.index("second_point") + 1:])
        p0 = p0_path.read_bytes()
        p1 = (integration / f"{rule}.c").read_bytes()
        for compiler, driver in sorted(plan_set["drivers"].items()):
            control_index, control = observations_by_key[rule, compiler, "control"]
            variant_index, variant = observations_by_key[rule, compiler, "variant"]
            append(plan, p0, p1, compiler, driver, control["process"], variant["process"],
                   evidence_ref(observation_path, f"/{variant_index}/process"),
                   evidence_ref(observation_path, f"/{control_index}/process"),
                   evidence_ref(plan_path, f"/cases/{i}/oracle"))
    if reference or len(samples) != 48:
        raise ValueError("样本与独立评价的 48 份历史回执未完全对齐")
    random.Random(20261213).shuffle(samples)
    return samples


def style(cell, *, code=False, heading=False):
    cell.alignment = Alignment(vertical="top", wrap_text=True)
    cell.font = Font(name="Consolas" if code else "Calibri", size=11,
                     bold=heading, color="FFFFFF" if heading else "253746")
    if heading:
        cell.fill = PatternFill("solid", fgColor="23405A")


def case_sheet(workbook, sample_id, fields):
    sheet = workbook.create_sheet(sample_id)
    sheet.column_dimensions["A"].width = 37
    sheet.column_dimensions["B"].width = 121
    sheet.sheet_view.showGridLines = False
    sheet["A1"] = "返回标注表"
    sheet["A1"].hyperlink = "#'标注'!A1"
    sheet["A1"].style = "Hyperlink"
    sheet["B1"] = sample_id
    style(sheet["B1"], heading=True)
    sheet.freeze_panes = "B2"
    for row, (field, value) in enumerate(fields, 2):
        key_cell, value_cell = sheet.cell(row, 1, field), sheet.cell(row, 2, value)
        value_cell.data_type = "s"
        style(key_cell, heading=True)
        style(value_cell, code=row >= 4)
        lines = sum(max(1, (len(line) + 105) // 106) for line in value.splitlines())
        sheet.row_dimensions[row].height = max(25, min(400, lines * 14 + 11))


def instructions(sheet):
    rows = (
        ("MR V2 诊断独立标注", "每行是一份 P1 回执。两款编译器的记录分别判定。"),
        ("填写顺序", "打开「标注」表，点击「打开样本」。先看完整 P0/P1、修改位置和标准条款，再比对原始诊断。"),
        ("合法性及强制诊断", "分别判断 P0 和 P1 是否满足语言要求。强制诊断针对 P1 翻译单元。C11 §5.1.1.3 的最低义务没有指定 error/fatal、措辞或唯一坐标。"),
        ("类别、位置与内容", "类别评价诊断所指的约束类型。位置按准确文件、行、列评价，不采用 ±1；若有多个合理归因，请在依据中列明。内容只评价消息明示的语义事实。"),
        ("无诊断或无法判断", "无可评价消息时，类别、位置或内容可选「不适用」。有消息但未明示相关内容，可选「未表达」。信息不足选「无法判断」并说明原因；暂不审核的字段留空。"),
        ("诊断缺陷", "按独立证据填写。单独的严重性、定位或项目合同差异不直接确认为缺陷。请说明依据。"),
        ("坐标", "修改位置使用 1 基字节列、右端不含。诊断位置来自编译器原文。比较前可用上下文核对列的口径。"),
        ("保护盲审", "请仅填写「标注」表中的浅黄色单元格。盲审结束前不要查看单独的映射或自动结果。"),
        ("保存", "另存一份 .xlsx 后交给离线评分脚本。审核员可选。空白和弃权不会进入轴的准确率分母。"),
        ("标准原文", STANDARD),
    )
    sheet.column_dimensions["A"].width = 26
    sheet.column_dimensions["B"].width = 102
    sheet.sheet_view.showGridLines = False
    for i, row in enumerate(rows, 1):
        sheet.append(row)
        style(sheet.cell(i, 1), heading=True)
        style(sheet.cell(i, 2))
        sheet.row_dimensions[i].height = 35
    sheet["B10"].hyperlink = STANDARD
    sheet["B10"].style = "Hyperlink"


def build(output):
    return write_workbook(output, collect())


def write_workbook(output, samples, *, workbook_name=WORKBOOK.name, mapping_name=MAPPING.name,
                   schema=SCHEMA, instruction_writer=instructions):
    workbook_path, mapping_path = output / workbook_name, output / mapping_name
    if workbook_path.exists() or mapping_path.exists():
        raise FileExistsError("输出已存在，请提供新目录以保护已有标注")
    workbook = Workbook()
    workbook.active.title = "说明"
    instruction_writer(workbook.active)
    label_sheet = workbook.create_sheet("标注")
    label_sheet.append(HEADERS)
    label_sheet.freeze_panes = "D2"
    label_sheet.sheet_view.showGridLines = False
    mapping = {}
    for n, (fields, row_mapping) in enumerate(samples, 1):
        sample_id = f"S{n:03}"
        metadata = [sample_id, fields[0][1], "打开样本"]
        label_sheet.append(metadata)
        sheet_row = n + 1
        link = label_sheet.cell(sheet_row, 3)
        link.hyperlink = f"#'{sample_id}'!A1"
        link.style = "Hyperlink"
        for col in range(4, len(HEADERS) + 1):
            cell = label_sheet.cell(sheet_row, col)
            cell.fill = PatternFill("solid", fgColor="FFF2CA")
            style(cell)
        label_sheet.row_dimensions[sheet_row].height = 28
        case_sheet(workbook, sample_id, fields)
        mapping[sample_id] = {**row_mapping, "metadata": metadata, "case_payload_sha256": digest(json_bytes(fields))}
    for col in range(1, len(HEADERS) + 1):
        style(label_sheet.cell(1, col), heading=True)
        label_sheet.column_dimensions[get_column_letter(col)].width = 54 if col in (11, 12) else 23
    label_sheet.row_dimensions[1].height = 31
    label_sheet.auto_filter.ref = f"A1:M{len(samples) + 1}"
    for field_index, choices in OPTIONS.items():
        column = get_column_letter(4 + field_index)
        validation = DataValidation(type="list", formula1='"' + ",".join(choices) + '"',
                                    allow_blank=True, showErrorMessage=True, errorStyle="stop")
        validation.errorTitle = "请使用列表中的标注"
        validation.error = "请选择下拉列表中的值，尚未审核可留空。"
        label_sheet.add_data_validation(validation)
        validation.add(f"{column}2:{column}{len(samples) + 1}")
    output.mkdir(parents=True, exist_ok=True)
    workbook.save(workbook_path)
    with mapping_path.open("xb") as stream:
        stream.write(json_bytes({"schema": schema, "samples": mapping}))
    return workbook_path


def load_labels(workbook_path, manifest):
    workbook = load_workbook(workbook_path, data_only=False, read_only=True)
    try:
        sheet = workbook["标注"]
        values = iter(sheet.values)
        if tuple(next(values)) != HEADERS:
            raise ValueError("标注表列定义不符")
        labels = {}
        for cells in values:
            if all(cell is None for cell in cells):
                continue
            sample_id = cells[0]
            if sample_id not in manifest or sample_id in labels or list(cells[:3]) != manifest[sample_id]["metadata"]:
                raise ValueError(f"样本编号或固定元数据无效：{sample_id}")
            case = workbook[sample_id]
            fields = [[field, value or ""] for field, value in case.iter_rows(min_row=2, max_col=2, values_only=True)]
            if digest(json_bytes(fields)) != manifest[sample_id]["case_payload_sha256"]:
                raise ValueError(f"样本页出现修改：{sample_id}")
            row = [str(value).strip() if value is not None else "" for value in cells[3:]]
            for index, choices in OPTIONS.items():
                if row[index] and row[index] not in choices:
                    raise ValueError(f"{sample_id} 的「{LABELS[index]}」含无效值：{row[index]!r}")
            labels[sample_id] = row
        if labels.keys() != manifest.keys():
            raise ValueError("工作簿样本有缺失")
        return labels
    finally:
        workbook.close()


def automated_value(row, axis):
    if axis == "content":
        status = row["dimensions"]["content"]
        if status == "INCORRECT":
            return "错误"
        fields = row["modeled_field_results"]
        if status == "CORRECT" and fields and all(facts and set(facts.values()) == {"CORRECT"} for facts in fields):
            return "正确"
        return None
    return {"MATCH": "正确", "MISMATCH": "错误"}.get(row["dimensions"][axis])


def fraction(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def axis_score(rows):
    counts, abstentions = Counter(), Counter()
    for human, automatic, reason in rows:
        if human not in {"正确", "错误"}:
            counts[{"": "unlabeled", "无法判断": "human_unknown", "未表达": "human_not_expressed",
                    "不适用": "human_not_applicable"}[human]] += 1
        elif automatic is None:
            counts["auto_abstain"] += 1
            counts["auto_abstain_on_error" if human == "错误" else "auto_abstain_on_correct"] += 1
            abstentions[reason] += 1
        else:
            counts[{("错误", "错误"): "tp", ("正确", "正确"): "tn", ("正确", "错误"): "fp",
                    ("错误", "正确"): "fn"}[human, automatic]] += 1
    tp, tn, fp, fn = (counts[k] for k in ("tp", "tn", "fp", "fn"))
    paired = tp + tn + fp + fn
    eligible = paired + counts["auto_abstain"]
    return {"counts": {key: counts[key] for key in (
                "tp", "tn", "fp", "fn", "unlabeled", "human_unknown", "human_not_applicable",
                "human_not_expressed", "auto_abstain", "auto_abstain_on_error", "auto_abstain_on_correct")},
            "human_determinate": eligible, "scored_both_determinate": paired,
            "accuracy": fraction(tp + tn, paired), "precision": fraction(tp, tp + fp),
            "recall": fraction(tp, tp + fn), "f1": fraction(2 * tp, 2 * tp + fp + fn),
            "false_positive_rate": fraction(fp, fp + tn),
            "false_negative_rate": fraction(fn, fn + tp),
            "abstention_rate": fraction(counts["auto_abstain"], eligible),
            "effective_coverage": fraction(paired, eligible),
            "error_detection_including_abstentions": fraction(tp, tp + fn + counts["auto_abstain_on_error"]),
            "auto_abstention_reasons": dict(abstentions)}


def score(workbook_path, mapping_path, *, schema=SCHEMA, sample_count=48):
    mapping = load(mapping_path)
    if mapping["schema"] != schema or len(mapping["samples"]) != sample_count:
        raise ValueError("映射协议或样本数不符")
    samples = mapping["samples"]
    labels = load_labels(workbook_path, samples)
    return score_labels(labels, samples, schema)


def score_labels(labels, samples, schema):
    axes = {axis: [] for axis in AXES}
    all_human = all_paired = all_agree = 0
    for sample_id, label_row in labels.items():
        automated = samples[sample_id]["automated"]
        pairs = []
        for axis, index in AXES.items():
            human = label_row[index]
            machine = automated_value(automated, axis)
            reason = automated["dimensions"][axis]
            if axis == "content" and reason == "CORRECT" and machine is None:
                reason = "PARTIAL_CONTENT_ONLY"
            axes[axis].append((human, machine, reason))
            pairs.append((human, machine))
        if all(human in {"正确", "错误"} for human, _ in pairs):
            all_human += 1
            if automated["coverage"] == "COMPLETE" and all(machine is not None for _, machine in pairs):
                all_paired += 1
                all_agree += all(human == machine for human, machine in pairs)
    return {"schema": schema, "sample_count": len(labels), "axes": {axis: axis_score(rows) for axis, rows in axes.items()},
            "joint": {"all_three_human_determinate": all_human, "complete_comparisons": all_paired,
                      "effective_coverage": fraction(all_paired, all_human),
                      "accuracy_all_three_agree": fraction(all_agree, all_paired)},
            "auxiliary_human_labels": {LABELS[i]: dict(Counter(row[i] or "未标注" for row in labels.values()))
                                      for i in (0, 1, 2, 6)}}


def main():
    command = argparse.ArgumentParser(description=__doc__)
    subcommands = command.add_subparsers(dest="operation", required=True)
    generator = subcommands.add_parser("build")
    generator.add_argument("--output-dir", type=Path, default=OUTPUT)
    evaluator = subcommands.add_parser("score")
    evaluator.add_argument("workbook", type=Path)
    evaluator.add_argument("--mapping", type=Path, default=MAPPING)
    args = command.parse_args()
    if args.operation == "build":
        print(build(args.output_dir))
    else:
        print(json_bytes(score(args.workbook, args.mapping)).decode(), end="")


if __name__ == "__main__":
    main()
