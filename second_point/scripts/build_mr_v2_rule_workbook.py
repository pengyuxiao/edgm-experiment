"""Export the 24 rule modules and their existing specifications to one workbook."""
import argparse
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from edgm_second.environment import PROJECT
from edgm_second.mr_v2.registry import LOCAL_RULES
from edgm_second.mr_v2.rule_cli import specification

FIELDS = ("MR 编号", "策略名称", "实现状态", "独立模块", "N1570 条款", "语义关系",
          "合法输入前提", "拒绝边界", "Oracle 输出", "固定回归")


def build():
    folder = PROJECT / "src/edgm_second/mr_v2"
    book = Workbook()
    sheet = book.active
    sheet.title = "MR V2 策略"
    sheet.append(FIELDS)
    for number in range(1, 25):
        key = f"V2-{number:02}"
        spec = specification(key)
        module, = folder.glob(f"v2_{number:02}_*.py")
        implemented = key in LOCAL_RULES
        status = "已实现（受限）" if implemented else (
            "待核标准诊断义务" if spec["status"] == "REQUIREMENT_UNRESOLVED" else "仅规范")
        sheet.append((key, spec["name"], status, module.name, spec["n1570"],
                      spec["independent_transition"], spec["original_facts"], spec["refusal"],
                      spec["oracle_output"] if implemented else f'设计：{spec["oracle_output"]}',
                      "冻结 P0/P1、Oracle 与 GCC/Clang 回执" if implemented else "固定合法源码与 AST 角色"))
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    widths = (11, 28, 19, 39, 26, 50, 43, 47, 36, 31)
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for row in sheet:
        sheet.row_dimensions[row[0].row].height = 28 if row[0].row == 1 else 56
        for cell in row:
            cell.data_type = "s"
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if cell.row == 1:
                cell.fill = PatternFill("solid", fgColor="24394D")
                cell.font = Font(bold=True, color="FFFFFF")
            elif cell.row % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EDF3F7")
    return book


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("xb") as workbook:
        build().save(workbook)
