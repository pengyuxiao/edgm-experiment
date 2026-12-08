"""Join the 9B-1 workbook projection, 8R audit, and frozen static inventory."""
import csv
import json
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from edgm_second.environment import PROJECT

DOCS = PROJECT / 'docs'
EVIDENCE = PROJECT / 'evidence'
OUT = EVIDENCE / 'stage9b_complete'

# This index describes evidence granularity, not eligibility.
STRUCTURES = {
    '01':'普通字段取址', '02':'间接原型调用', '03':'整体赋值', '04':'一元解引用',
    '05':'下标', '06':'主文件直接调用', '07':'按值记录实参', '08':'按值返回',
    '09':'成员访问', '10':'条件表达式', '11':'赋值运算', '12':'加法',
    '13':'goto', '14':'switch', '15':'case', '16':'sizeof', '17':'按值记录成员',
    '18':'初始化', '19':'数组重声明', '20':'指定初始化',
    **{str(i):'泛型选择' for i in range(21,29)},
    '29':'静态断言', '30':'静态断言', '31':'静态断言', '32':'case',
    '33':'数组派生层', '34':'枚举声明', '35':'位域', '36':'位域', '37':'sizeof',
    '38':'对齐说明符', '39':'对齐说明符', '40':'对齐说明符', '41':'取址',
    **{str(i):'VLA 派生' for i in range(42,48)},
    '48':'数组派生层', '49':'数组派生层', '50':'函数声明', '51':'函数声明',
    '52':'原子类型', '53':'原子类型', '54':'原子类型', '55':'restrict 限定',
    '56':'restrict 限定', '57':'复合字面量', '58':'线程存储',
    '59':'同字段取址及 sizeof', '60':'泛型选择',
}

AUDIT = {
    'MR01': ('基类型宽度、被取址成员与字段绑定，且变更后位域声明本身合法',
             '显式 int/unsigned/_Bool 单一声明器；内联复合字面量形状，或受限自动对象路径',
             '字段地址/布局逃逸、宏、头文件及未分类使用',
             '作用域及每条引用必须是取址是闭合策略；C11 对禁取位域地址没有该作用域要求',
             'mr_member_bitfield_addressability.py:21,40,112'),
    'MR02': ('原型、成员函数指针和实参侧真实记录/typedef 身份可解析',
             '一个非变参实参，成员函数指针，至少两级别名，简单可见记录和局部对象',
             '其余使用、宏、别名逃逸及间接目标',
             '两级 typedef 和精确 token 形状只适用于现有局部实现',
             'mr_typedef_indirect_struct_arg.py:124'),
    'MR03': ('同记录整体赋值、可修改左侧、由递归 const 成员锁定根因',
             '函数内聚合、单标量叶、至多一层受支持记录包含、两个私有对象及固定初始化/复制前缀',
             '跨过程别名、外部使用、宏、字段其他写入和布局逃逸',
             '要求函数内定义只是闭合证明方式，文件作用域同样服从可修改性规则',
             'mr_member_const_aggregate_write.py:24'),
    'MR05': ('真实声明和逐级下标，独立计算每一步操作数及元素类型；编辑资格另判',
             '邻接维度合并；可定位十进制界和受限初始化；9A-5 选例产生三维外侧合并',
             '宏、共享声明、指针来源、外部用途和复杂 VLA',
             '实际样本集中于三维外侧来自资格与选样，语言不要求三维',
             'mr05_v2_semantics.py:23,82; mr05_edit_validation.py:52,84,112'),
    'MR07': ('直接原型，形参及原实参的记录身份，按值转换；其他语义保持合法',
             '双具名同布局记录、形参 typedef 和固定直接调用配方',
             '跨 TU、间接目标、重声明影响以及编辑性',
             '同布局是控制设计；C11 兼容依据是声明与规则，异标签同布局不会成为兼容证明',
             'stage7_recipes.py:50; function_call_analysis.py:65'),
    'MR19': ('确认同一对象，比较元素类型与编译期常量界；不同常量界不能兼容',
             '先不完整 extern，再固定界重声明，随后固定界定义的配方',
             '链接、跨 TU、依赖界限与确认同实体完整声明集合',
             '三声明序列是回归配方，兼容性不要求三次声明',
             'stage7_recipes.py:89; c11_type_queries.py:187'),
    'MR35': ('先证明宽度是 ICE，再独立证明超过目标基础类型允许位宽',
             'unsigned int 的 sizeof ABI 前提，宽度 2→33、合法对照 32',
             '目标 CHAR_BIT、填充、宽度模型与扩展位域基类型',
             'sizeof 等于 4 自身不足以证明 32 位；须另外绑定目标整数证据',
             'stage7_recipes.py:138; bitfield_queries.py:16'),
    'MR36': ('比较同数值但不同 ICE 资格，确定宽度引用哪一个声明',
             '枚举常量替换为固定静态 int 对象，使用受控字段',
             '复合 ICE、宏与引用重绑定',
             '简单对象与枚举对照为固定配方；可计算数值不能代替 ICE 规则',
             'stage7_recipes.py:141; bitfield_queries.py:8'),
    'MR37': ('通过真实字段身份确认 sizeof 操作数指定该字段，并独立证明新位域声明合法',
             '32 位宽的 unsigned int 字段，sizeof 作为数组界',
             '目标宽度、复杂操作数及编辑源区间',
             '数组界不是 sizeof 位域限制的必要条件，固定宽度对目标敏感',
             'stage7_recipes.py:144; bitfield_queries.py:43'),
    'MR59': ('同字段身份分别绑定 & 与 sizeof，分别证明两个独立约束及位域声明合法',
             '同局部对象和单字段记录、两个固定目标，full-width unsigned',
             '两类 use 的身份及上下文、宏、外部布局和影响集合',
             '共享根因可有两个目标；C11 不要求分别产生两条诊断',
             'stage7_recipes.py:201; bitfield_queries.py:30,43'),
}

FAMILY = {
    '字段与一元操作数': 'ExpressionQueries.operands；BitFieldQueries.field/operand；aggregate_analysis.py:106',
    '原型与调用': 'function_call_analysis.py:65；ArrayAnalysis.call_target；ExpressionQueries.operands',
    '记录、成员与值类别': 'aggregate_analysis.py:21,96,106,160；ExpressionQueries.operands',
    '表达式操作数与转换': 'ExpressionQueries.operands/expression；c11_type_queries.py:212',
    '数组派生与声明器': 'native_array_analysis.py:464,482；c11_type_queries.py:40,67,94,187',
    '作用域、存储与声明属性': 'native_array_analysis.py:122,261；AST 作用域及链接事实',
    '整数常量表达式与目标值': 'bitfield_queries.py:8；仅整数常量及枚举常量子集',
    '泛型选择与组合语义': 'expression_queries.py:context；仅标记角色未证，未实现通用选支',
    '限定符及原子类型': 'native_array_analysis.py:21；各层限定，原子规则未实现',
}


def main():
    old = DOCS / 'MR_SEMANTIC_CAPABILITY_MATRIX.csv'
    with old.open(encoding='utf-8-sig', newline='') as stream:
        previous = list(csv.DictReader(stream))
    with ZipFile(PROJECT / '蜕变策略_语义规范修订版.xlsx') as archive:
        worksheet = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
    original = {}
    for element in worksheet.findall('.//{*}row')[1:]:
        values = [cell.findtext('.//{*}t') for cell in element]
        original[values[0]] = values
    historical = {x['mr']: x for x in json.loads((EVIDENCE / 'stage8r/all_mr_audit.json').read_text())}
    profile = json.loads((OUT / 'profile_summary.json').read_text())
    totals = profile['totals']
    aggregate = json.loads((EVIDENCE / 'stage9b3/summary.json').read_text())['counts']
    observation = {
        '普通字段取址': f"{aggregate['member:ADDRESS']}处成员取址；字段编辑资格未重判",
        '间接原型调用': '本批无已观察间接调用；不据此判定其他语料',
        '整体赋值': f"{aggregate['whole_assignment']}处整体赋值；旧MR03扫描0准入",
        '一元解引用': f"{totals.get('operator:UNARY_OPERATOR:*', 0)}个一元解引用 AST",
        '下标': f"{totals['edge:SUBSCRIPT_BASE']}条下标基关系；既有9A-5有24个真实工程验证",
        '主文件直接调用': f"{totals['call:main:direct']}个直接调用；元数干预未验证",
        '按值记录实参': '95个记录实参含71个结构体；9B-2同布局筛查0',
        '按值返回': f"{aggregate['return_by_value']}个按值返回；目标关系未重判",
        '成员访问': '2496个绑定字段的成员表达式',
        '条件表达式': f"{totals.get('expression_ast:CONDITIONAL_OPERATOR', 0)}个 AST；分支约束未重判",
        '赋值运算': f"{totals['assignment_operator']}个 AST，含复合赋值",
        '加法': f"{totals.get('operator:BINARY_OPERATOR:+', 0)}个二元加法 AST",
        'sizeof': f"{totals.get('type_trait:sizeof', 0)}个确认语法节点；宏及类型形式分别处理",
        '按值记录成员': f"{aggregate['by_value_record_members_including_arrays']}个字段",
        '初始化': f"{aggregate['initialization']}处记录对象初始化；常量性未判断",
        '数组重声明': '使用9A-1的同实体静态证据；本阶段未重判完整准入',
        'goto': f"{totals.get('other_ast:GOTO_STMT', 0)}个 AST；VM 作用域未评估",
        'switch': f"{totals.get('other_ast:SWITCH_STMT', 0)}个 AST；VM 作用域未评估",
        'case': f"{totals.get('other_ast:CASE_STMT', 0)}个 AST；ICE 与转换碰撞未评估",
        '静态断言': f"{totals.get('other_ast:STATIC_ASSERT', 0)}个 AST；断言值未评估",
        '复合字面量': f"{totals.get('other_ast:COMPOUND_LITERAL_EXPR', 0)}个 AST；类型约束未评估",
        '取址': f"{totals.get('operator:UNARY_OPERATOR:&', 0)}个 AST；未证明 register 对象来源",
        '对齐说明符': f"{totals.get('other_ast:ALIGNED_ATTR', 0)}个可见对齐属性；来源及目标支持未评估",
        '数组派生层': f"{sum(v for k,v in totals.items() if k.startswith('type_layer:') and k.endswith('ARRAY'))}个数组类型层；不等同独立声明",
        '原子类型': f"{sum(v for k,v in totals.items() if k.startswith('type_layer:') and k.endswith(':ATOMIC'))}个可见原子层；构造约束未评估",
        'restrict 限定': f"{sum(v for k,v in totals.items() if k.startswith('qualifier:') and k.endswith(':restrict'))}个可见限定层",
        '泛型选择': f"{totals.get('expression_ast:GENERIC_SELECTION_EXPR', 0)}个主文件节点；选支未评估",
        '位域': f"{totals['bitfield_ice:KNOWN']}个已证 ICE 的位域宽度；目标上限见汇总",
        '函数声明': f"{totals['decl:FUNCTION_DECL']}个声明；函数返回约束未重判",
        '同字段取址及 sizeof': '无已经绑定到同字段的双约束形状；未把单一取址计为双条件',
        '枚举声明': f"{totals.get('decl:ENUM_DECL', 0)}个主文件枚举声明",
        'VLA 派生': f"{sum(v for k,v in totals.items() if k.startswith('type_layer:') and k.endswith(':VARIABLEARRAY'))}个类型层；未判定各规则",
    }
    matrix, audit = [], {}
    for row in previous:
        mr = row['原始编号']
        source = historical[mr]
        values = original[mr]
        assert (row['原始名称'], row['C11条款'], row['历史验证状态（工作簿）']) == (values[1], values[3], values[10])
        structure = STRUCTURES[mr[-2:]]
        group = row['共享公共能力'].split('；')[0]
        if mr in AUDIT:
            b, c, d, e, loc = AUDIT[mr]
        else:
            b = row['当前语义规范（工作簿）'].split('独立判断：')[-1]
            c = '精确回归配方与 AST/锚点重放；依赖模式：' + source['dependency']
            d = row['证明边界'].split('不支持：')[-1]
            e = '历史验证只覆盖受控形态；未证明配方语法本身为标准必要条件'
            loc = 'stage7_recipes.py:35；stage7_mr.py:60,233'
        audit[mr] = {
            'A_standard_rule': row['C11条款'] + ' ' + row['类型语义关系'],
            'B_independent_proof': b, 'C_implementation_restrictions': c,
            'D_missing_evidence': d, 'E_assumption_for_review': e,
            'implementation': loc, 'historical_dependency': source['dependency'],
            'historical_oracle': source['oracle_scope'],
        }
        coverage = ('局部规则可独立复用' if mr in {'MR01','MR03','MR05','MR07','MR19','MR35','MR36','MR37','MR59'}
                    else '公共事实已实现，特定规则待验证')
        matrix.append(dict(row, **{
            '主要语义机制': row['类型语义关系'], '依赖表达式及关系': row['声明及引用关系'],
            '公共AST能力': row['所需AST节点及事实'],
            '公共类型规则': row['类型语义关系'], '特定规则': audit[mr]['A_standard_rule'],
            '实现位置': FAMILY[group] + '；历史/特定：' + loc, '公共分析状态': coverage,
            '已观察原始结构': observation.get(structure, structure + '：未按该规则单独清点'),
            '当前准入条件': b + '；' + c,
            '原生证据等级': ('4：9A-5历史真实验证24例' if mr == 'MR05' else
                           '2：局部语义可核查，历史严格筛查0' if mr in {'MR03','MR07'} else
                           '1：按共享画像记录，完整准入未评估'),
            '固定配方依赖': '8R记录为固定配方' if source['generated_template_required'] else '受限原生识别；7B观测形态有限',
            '第一研究点区别': values[12] + '；8R近似关系：' + source['legacy_overlap'],
            '后续适配建议': row['应扩展的公共接口'] + '；仅在独立前提及合法对照可证时进入验证',
        }))
    assert len(matrix) == len(audit) == 60
    with (DOCS / 'MR_SEMANTIC_CAPABILITY_MATRIX_V2.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, matrix[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(matrix)
    with (OUT / 'admission_audit.json').open('x', encoding='utf-8') as stream:
        json.dump(audit, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


if __name__ == '__main__':
    main()
