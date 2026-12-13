"""Build the strict MR V3 review workbook with rule, constraint and task matrices."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from build_mr_v3_workbook import EVIDENCE, HEADERS, load, rows
from mr_v3_audit_scope import COMPLETION, CONDITIONS, COVERAGE

RESULTS = EVIDENCE / "mr_v3_strict_review/results.json"


def add_table(sheet, header, records, widths, *, height=55):
    sheet.append(header)
    for record in records:
        sheet.append(record)
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    for col, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    for i, record in enumerate(sheet.iter_rows(), 1):
        sheet.row_dimensions[i].height = 31 if i == 1 else height
        for cell in record:
            cell.data_type = "s"
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.font = Font(name="Consolas" if sheet.title == "规则总表" and cell.column in (5, 6)
                             else "Calibri", size=11, color="FFFFFF" if i == 1 else "253746", bold=i == 1)
            if i == 1 or i % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="223D53" if i == 1 else "ECF4F8")


def review_rows(data):
    judgments = defaultdict(list)
    for cohort in ("historical", "fixed_pairs"):
        for row in data[cohort]["rows"]:
            judgments[row["rule"]].append(row["evaluation"])
    for record in rows(data):
        rule = record[0]
        constraint, standard, edit, proof, limit = CONDITIONS[rule]
        position = Counter(r["position_outcome"] for r in judgments[rule])
        content = Counter(r["content"] for r in judgments[rule])
        counts = lambda counter: "；".join(f"{status} {count}" for status, count in sorted(counter.items()))
        entry = list(record)
        entry[8] = constraint
        if rule == "V2-09":
            entry[16] += "\nV3 扩展入口：mr_v3/v2_call_arity_extension.py"
        if rule == "V2-10":
            entry[11] = "UNKNOWN。强制诊断义务未证，当前没有合格诊断目标可绑定坐标。"
            entry[12] = "NOT_MODELED。不同记录标记的事实可记录，缺独立返回转换约束与诊断目标绑定。"
        if rule in {"V2-09", "V3-01", "V3-02", "V3-03"}:
            entry[14] += "；扩展形态见「扩展验证」"
        yield (*entry, standard, edit, proof, limit, counts(position), counts(content))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    if out.exists():
        raise FileExistsError(out)
    data = load(RESULTS)
    workbook = Workbook()
    main_sheet = workbook.active
    main_sheet.title = "规则总表"
    headers = (*HEADERS, "标准所需条件", "编辑安全条件", "独立证明前提", "实现限制及处理", "原存档位置结果", "原存档内容结果")
    add_table(main_sheet, headers, review_rows(data),
              (13, 27, 26, 42, 56, 56, 45, 43, 42, 59, 32, 58, 42, 36, 33, 48, 35, 48,
               41, 41, 43, 46, 35, 35), height=145)
    if main_sheet.max_row != 28 or {main_sheet.cell(i, 1).value for i in range(2, 29)} != CONDITIONS.keys():
        raise ValueError("EXPECTED_COMPLETE_RULE_AUDIT")
    add_table(workbook.create_sheet("C11 约束覆盖"),
              ("N1570 条款", "语义族", "对应规则及状态", "可独立证明范围", "最低诊断义务", "未覆盖与障碍"),
              COVERAGE, (24, 35, 34, 50, 36, 60))
    add_table(workbook.create_sheet("任务完成矩阵"), ("任务", "上一轮状态", "本轮实际验收"),
              COMPLETION, (25, 46, 81))
    extended = data["extended_pairs"]
    controls = []
    for row in extended["rows"]:
        rid = row["rule"]
        source = extended["frozen"]["cases"][rid]
        result = row.get("evaluation", {})
        controls.append((rid, f"{row['compiler']} {row['version']}", source["P0"], source["P1"],
                         str(row["control"]["returncode"]), str(row.get("variant", {}).get("returncode")),
                         result.get("category", "BLOCKED"), result.get("position_outcome", "BLOCKED"),
                         result.get("content", "BLOCKED"), "mr_v3_strict_review/results.json"))
    add_table(workbook.create_sheet("扩展验证"),
              ("MR ID", "工具链", "P0", "P1", "P0 退出码", "P1 退出码", "类别", "位置", "内容", "证据"),
              controls, (13, 20, 59, 59, 16, 16, 21, 32, 21, 40), height=72)
    workbook.save(out)


if __name__ == "__main__":
    main()
