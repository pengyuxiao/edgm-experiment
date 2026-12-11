"""Join the reviewed source inventory and rule specifications without changing either."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re

from edgm_second.environment import PROJECT
from edgm_second.mr_v2.registry import SOURCE_RULES

DOCS = PROJECT / "docs"
AUDIT = PROJECT / "evidence/stage8r"

# Labels describe proposed study roles, separate from implementation and availability.
V2_RESEARCH = (
    ("ORIGINAL_DEPENDENCY", "主实验候选", "原生数组形状与逐级实际用点"),
    ("ORIGINAL_DEPENDENCY", "窄路径回归", "唯一返回解引用的语法限制与影响闭合"),
    ("ORIGINAL_DEPENDENCY", "优先研究", "多形参仍可逐一证明，保留实际记录身份"),
    ("ORIGINAL_DEPENDENCY", "优先研究", "按值字段路径与整体赋值，别名及传播待证"),
    ("DECLARATION_LOCAL", "目标位宽回归", "目标 ABI 独立绑定，修改宽度不单列为跨节点"),
    ("ORIGINAL_OR_BOUND_DEPENDENCY", "优先研究", "实际 FieldDecl 与 sizeof 用点，位置版本单列"),
    ("BOUND_DEPENDENCY", "窄路径实证", "证据来自绑定补充；与 case/静态初始化共享 ICE 查询"),
    ("EXPRESSION_RELATION", "优先研究", "合法关联表的匹配；与关联表自身失效分开"),
    ("ORIGINAL_DEPENDENCY", "优先研究", "复用直接原型；计数与赋值转换分开"),
    ("ORIGINAL_DEPENDENCY", "标准义务待证", "返回值的语义规则不直接等同约束"),
    ("ORIGINAL_DEPENDENCY", "优先研究", "canonical 重声明与常量界兼容，区别下标"),
    ("ORIGINAL_OR_BOUND_DEPENDENCY", "优先研究", "同一位域可共享来源，取址和 sizeof 分别评价"),
    ("ORIGINAL_DEPENDENCY", "继续研究", "goto/switch 共享作用域数据，控制流角色分别证明"),
    ("ORIGINAL_DEPENDENCY", "优先研究", "同 switch 且按控制类型转换后的值比较"),
    ("EXPRESSION_RELATION", "继续研究", "共享 ICE 分析，case 语境额外限定"),
    ("TYPE_DERIVATION", "继续研究", "元素完整性独立于数组界"),
    ("INITIALIZER_RELATION", "继续研究", "静态初始化常量集合不等同 ICE"),
    ("DECLARATION_LOCAL", "语言规则回归", "非正常量数组界有约束；运行越界另计"),
    ("EXPRESSION_RELATION", "继续研究", "泛型关联声明约束；与 V2-08 共享 AST"),
    ("TYPE_DERIVATION", "继续研究", "限定复合字面量、完整性和 VLA 独立取证"),
    ("INITIALIZER_RELATION", "继续研究", "实际 VLA 与初始化对象关系，检查扩展"),
    ("ORIGINAL_DEPENDENCY", "优先研究", "身份可与 V2-11 共用，线程存储声明义务独立"),
    ("DECLARATION_LOCAL", "语言规则回归", "不同被限定类型为同一族的不同模式"),
    ("TYPE_DERIVATION", "语言规则回归", "不同不合法类型构造共享原子类型限制"),
)

V2_NEAR = {
    6: "field_delete", 7: "insert_nonconst_global_init", 8: "insert_param_type_conflict",
    9: "arg_delete;param_delete", 11: "redeclare_conflicting_type_adv",
    12: "field_delete", 13: "insert_goto_vla;insert_switch_goto_vla_adv",
    14: "insert_duplicate_switch_case", 17: "insert_nonconst_global_init",
    20: "prune_struct_to_forward_decl", 22: "var_static_extern_conflict_adv",
}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def build():
    statuses = {row["MR"]: row for row in read(DOCS / "MR_SEMANTIC_IMPLEMENTATION_STATUS_V3.csv")}
    links = {row["legacy_id"]: row for row in read(DOCS / "MR_V2_LEGACY_CROSSWALK.csv")}
    inventory = {row["mutator"]: row for row in read(AUDIT / "legacy_mutator_audit.csv")}
    actual = {p.stem for p in (PROJECT.parent / "src/edgm/mutators").glob("*.py")} - {"__init__"}
    if set(inventory) != actual:
        raise ValueError("FIRST_POINT_SOURCE_INVENTORY_CHANGED")
    v1, v2 = [], []
    first_links = {name: [] for name in inventory}
    for row in read(AUDIT / "all_mr_audit.csv"):
        key = row["mr"]
        crosswalk, status = links[key], statuses[key]
        near = [name for name in inventory if re.search(rf"\b{re.escape(name)}\b", row["legacy_overlap"])]
        for name in near:
            first_links[name].append(key)
        fixed = row["generated_template_required"] == "True"
        standard = ("MANDATORY_DIAGNOSTIC_BOUNDARY_PENDING" if key == "MR08" else
                    "PROJECT_POLICY_REVIEW_PENDING" if row["proposed_disposition"] == "KEEP_QUARANTINED"
                    else "RULE_CITED_LIMITED_PROOF")
        v1.append(dict(family="V1", id=key, name=crosswalk["legacy_name"], c11=row["rule"],
                       relationship=row["dependency"], shape="FIXED_CORE" if fixed else "BOUNDED_ORIGINAL_BINDING",
                       v1_links="", v2_links=crosswalk["v2_related"], first_links=";".join(near),
                       research_status=crosswalk["design_disposition"], standard_status=standard,
                       limit=crosswalk["rationale"] + "；" + status["剩余限制"],
                       implementation_status=("HISTORIC_ENABLED" if row["enabled"] == "True"
                                              else "HISTORIC_QUARANTINE"),
                       validation=status["工程种子验证"], source=row["implementation"]))
    for index, row in enumerate(read(DOCS / "MR_V2_SPECIFICATION_MATRIX.csv"), 1):
        key = row["id"]
        shape, research, limit = V2_RESEARCH[index - 1]
        prior = [v for v in v1 if key in re.findall(r"V2-\d{2}", v["v2_links"])]
        near = sorted({n for v in prior for n in v["first_links"].split(";") if n}
                      | set(V2_NEAR.get(index, "").split(";")) - {""})
        for name in near:
            first_links[name].append(key)
        entry = SOURCE_RULES.get(key)
        source = "MR_V2_SPECIFICATION_MATRIX.csv"
        if entry is not None:
            source = f'{entry[2].__module__}.propose' if entry[2] is not None else "mr_v2.integration._array"
        v2.append(dict(family="V2", id=key, name=row["name"], c11=row["n1570"],
                       relationship=row["independent_transition"], shape=shape,
                       v1_links=";".join(v["id"] for v in prior), v2_links=row["overlap"],
                       first_links=";".join(near), research_status=research,
                       standard_status=row["status"] if key == "V2-10" else "RULE_CITED_SEPARATE_FROM_ERROR_POLICY",
                       limit=limit + "；" + row["refusal"],
                       implementation_status="BOUNDED_IMPLEMENTED" if key in SOURCE_RULES else row["status"],
                       validation=({1: "冻结 225 声明／24 历史动作", 7: "真实 3 对／6 诊断；新增合法对照",
                                    8: "已编译夹具／合法 AST 对照", 11: "合法及抽象规则探针",
                                    14: "合法及抽象规则探针", 22: "合法及抽象规则探针"}.get(index)
                                   or row["validation"]),
                       source=source))
    first = []
    for name, row in inventory.items():
        relevant = first_links[name]
        first.append(dict(family="EIDETIC_REPO", id=name, name=name, c11="",
                          relationship=row["operation"], shape=row["adaptation"],
                          v1_links=";".join(x for x in relevant if x.startswith("MR")),
                          v2_links=";".join(x for x in relevant if x.startswith("V2")),
                          first_links="", research_status="对照" if relevant else "无已核实逐项映射",
                          standard_status="NO_INDEPENDENT_STANDARD_ORACLE_ASSIGNED",
                          limit=row["multi_error_boundary"], implementation_status="SOURCE_AVAILABLE",
                          validation="8R 已核验实现", source=row["source"]))
    rows = v1 + v2 + first
    if Counter(row["family"] for row in rows) != {"V1": 60, "V2": 24, "EIDETIC_REPO": 56}:
        raise ValueError("STRATEGY_INVENTORY_CHANGED")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    with parser.parse_args().output.open("x", encoding="utf-8-sig", newline="") as stream:
        rows = build()
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
