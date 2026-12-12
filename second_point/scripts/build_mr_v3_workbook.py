"""Create the combined rule workbook from frozen source pairs and validation evidence."""
import argparse
import csv
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
VALIDATION = EVIDENCE / "mr_v3_validation/results.json"

CANDIDATES = {
    "V3-01": ("同函数 goto 标签缺失", "GotoStmt → 同一复合语句内的 LabelStmt → ReturnStmt",
              "唯一直接 goto 引用，标签直接修饰 return，保留后续语句", "同块直接 goto，不支持间接标签地址或多处引用",
              "v3_01_missing_label.py"),
    "V3-02": ("对齐说明符与 register 冲突", "VarDecl 的 AlignedAttr、存储类及 DeclRefExpr → ReturnStmt",
              "自然 _Alignas(int)、自动 int 对象、整数字面量初始化、唯一直接返回使用",
              "只处理主文件单声明、单直接值使用，不处理取址、数组或多个对齐说明符",
              "v3_02_register_alignment.py"),
    "V3-03": ("同作用域 typedef 的类型冲突", "第二个 TypedefDecl → 同块 canonical TypedefDecl 及底层整数类型",
              "两份名义相同且均为 int 的局部 typedef，无类型引用使用，选择第二声明",
              "只处理 int 到 long，不处理使用点传播、VLA、复合声明或跨作用域",
              "v3_03_typedef_redeclaration.py"),
}

HEADERS = ("MR ID", "MR 名称", "标准条款", "语义依赖", "P0 完整源码", "P1 完整源码", "具体编辑",
           "前置条件", "实际支持范围", "事前语义事实", "类别 Oracle", "位置 Oracle", "内容 Oracle",
           "诊断义务", "验证状态", "已知限制", "实现文件", "测试证据")


def load(path):
    return json.loads(path.read_bytes())


def historical_cases():
    foundation = load(EVIDENCE / "mr_v2_foundation/fixed_regression.json")
    cases = {c["oracle"]["action"]["rule_id"]: {**c, "plan": c["oracle"]} for c in foundation["cases"]}
    folder = EVIDENCE / "mr_v2_integration"
    for entry in load(folder / "frozen_plan.json")["cases"]:
        p = entry["oracle"]
        rid = p["action"]["rule_id"]
        path = Path(p["action"]["source"])
        cases[rid] = {"plan": p, "P0": ROOT.joinpath(*path.parts[path.parts.index("second_point") + 1:]).read_text(),
                      "P1": (folder / f"{rid}.c").read_text()}
    return cases


def edit_summary(plan):
    return "\n".join(f"P0 字节 [{e['start']}, {e['end']})  {e['before']!r} → {e['after']!r}" for e in plan["edits"])


def rows(data):
    with (ROOT / "docs/MR_V2_SPECIFICATION_MATRIX.csv").open(encoding="utf-8-sig", newline="") as stream:
        specs = {r["id"]: r for r in csv.DictReader(stream)}
    hist = historical_cases()
    fixed = data["fixed_pairs"]
    for rule, case in sorted({**hist, **fixed["frozen"]["cases"]}.items()):
        plan = case["plan"]
        if rule in CANDIDATES:
            name, dependency, preconditions, limits, module = CANDIDATES[rule]
            policy = case["policy"]
            constraints = preconditions
            state = "基础实现；独立功能测试；固定 P0/P1 编译"
            evaluations = [row["evaluation"] for row in fixed["rows"] if row["rule"] == rule and "evaluation" in row]
            evidence = ("mr_v2/test_mr_v3.py；mr_v3_validation/results.json\n" +
                        "\n".join(f"观测 {n}  类别 {r['category']} · 位置 {r['position_outcome']} · 内容 {r['content']}"
                                  for n, r in enumerate(evaluations, 1)))
            implementation = f"mr_v3/{module}"
        else:
            spec = specs[rule]
            name, dependency, preconditions = spec["name"], spec["binding"], spec["original_facts"]
            limits, constraints = spec["refusal"], spec["structure"]
            policy = data["historical"]["policies"][rule]
            state = "V2 冻结实现；V3 离线重放"
            matches = sorted((ROOT / "src/edgm_second/mr_v2").glob(rule.lower().replace("-", "_") + "_*.py"))
            implementation = "mr_v2/" + matches[0].name
            evidence = "mr_v2_integration 或 mr_v2_foundation；mr_v3_validation/results.json"
        standard = plan["standard"]
        proof = plan["local"]
        fact_summary = (proof.get("reason") or " → ".join(
            ": ".join(proof[k]) for k in ("control", "variant")))
        if rule in CANDIDATES:
            fact_summary += "\n" + json.dumps(plan["after"], ensure_ascii=False, sort_keys=True)
        pos = policy["positions"]["diagnostic_expectation"]
        location = pos["kind"] + " · " + pos["basis"]
        if pos["points"]:
            location += "\n" + "；".join(f"{p['line']}:{p['column']} ({p['node_identity']})" for p in pos["points"])
        facts = policy["content"]["facts"]
        content = ("\n".join(f"{k} = {v['expected']}" for k, v in sorted(facts.items()))
                   if facts else "NOT_MODELED")
        obligation = ("已证局部约束违反；§5.1.1.3 要求翻译单元最低诊断"
                      if policy["positions"]["mandatory_diagnostic_proved"] else "UNKNOWN")
        yield (rule, name, standard.get("constraint") or standard.get("related_rules"), dependency,
               case["P0"], case["P1"], edit_summary(plan), preconditions, constraints, fact_summary,
               plan["view"]["category"] or "UNKNOWN", location, content, obligation, state, limits,
               implementation, evidence)


def build(output):
    if output.exists():
        raise FileExistsError(output)
    data = load(VALIDATION)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "规则总表"
    sheet.append(HEADERS)
    for row in rows(data):
        sheet.append(row)
    if sheet.max_row != 28:
        raise ValueError("EXPECTED_24_LEGACY_AND_3_NEW_RULES")
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    for col, width in enumerate((13, 27, 26, 42, 56, 56, 45, 43, 42, 59, 32, 58, 42, 36, 33, 48, 35, 48), 1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    for index, row in enumerate(sheet.iter_rows(), 1):
        sheet.row_dimensions[index].height = 30 if index == 1 else 154
        for cell in row:
            cell.data_type = "s"
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.font = Font(name="Consolas" if cell.column in (5, 6) else "Calibri", size=11,
                             color="FFFFFF" if index == 1 else "253746", bold=index == 1)
            if index == 1 or index >= 26:
                cell.fill = PatternFill("solid", fgColor="223D53" if index == 1 else "E4F1E7")
    workbook.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
