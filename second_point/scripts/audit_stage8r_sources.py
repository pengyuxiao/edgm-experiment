"""Build source-bound audit tables for all legacy mutators and V1 MRs."""
import ast
import csv
import io
import tokenize

from run_stage8r import BASE, B, REPO, hashfile, read, write
from edgm_second.stage7_recipes import recipes

# Descriptions refer to actual selectors and emitted operations. Numeric ranges
# are structural mode counts and do not count every operand or randomized tag.
LEGACY = {
'add_const_keep_writes_adv':('text declaration/function scan and identifier writes','3','scalar, pointer and pointee; globals and locals','edits declaration, keeps writes','mode priors, weighted top 12 by write counts','retained writes can cascade; no closure; qualifier level heuristic','native-adaptive'),
'arg_delete':('AST call arguments and byte spans','1','calls with arguments','removes one original argument','eligible call/argument selection','calls with prototypes constrain arity','native-adaptive'),
'array_oob_index':('AST array declarations, subscripts and base references','1','selected arrays with known bounds','changes index, keeps base','weighted hot names and bounds','bounds do not imply mandatory translation error','native-adaptive'),
'array_to_pointer_keep_subscript_adv':('line/brace scan and name-based subscript/assignment use count','3','simple numeric 2D arrays and pointers; local/global','flattens array, changes row extent, or reverses pointer to array','auto mode then scored candidates','cap of retained double subscripts; row change may compile','native-adaptive'),
'binary_op_incompatible_adv':('AST binary node operands, canonical types and operator token','4','floating, pointer/function pointer and template record operands','type-selective operator edit or replaces expression with record-literal pair','per-mode plus location score and seeded weighted selection','fallback removes original operands; no multi-error proof','mixed'),
'break_deref_lvalue_adv':('function/line token-pattern scan of written dereferences','3','single/multiple deref of identifier; function bodies','keeps assignment statement around replaced operand','70% advanced-pool preference and ranked occurrences','outer rvalue, inner indirection and combo; many payload spellings','native-adaptive'),
'define_hijack_identifier_adv':('global declaration heuristic and use-site token classifier','multiple context payloads','globals, bounded expression/statement regions','macro temporarily changes original token consumption','global use and site scoring','bounded macro extent, no binding closure','native-adaptive'),
'delete_enum_constant':('AST enum constants, comma range','1','enum declarations','deletes selected enumerator','candidate enumeration','uses can become unresolved','native-adaptive'),
'delete_label_stmt':('AST label and colon range','1','function labels','deletes label syntax while preserving statement','candidate enumeration','original jumps can become unresolved','native-adaptive'),
'delete_typedef_decl':('AST typedef and statement extent','1','main-source typedef declarations','removes original declaration','candidate enumeration','remaining aliases may fail; no full closure','native-adaptive'),
'diversify_syntax':('global anchors, lexical brace/function spans and safe statement sites','6 snippet builders','file and compound scopes','injects typedef/enum/switch/while/do structures','configured counts and seeded generated names','diversification; no intended target error','fixed augmentation'),
'field_delete':('AST fields and referenced member identities','1','record members referenced by expressions','removes field declaration, keeps references','use-index-informed selection','multiple downstream member errors possible','native-adaptive'),
'for_delete':('AST first FOR_STMT','1','first loop in AST','cuts loop span','first match','no independent expected diagnostic','native-adaptive'),
'for_init_inject_bad_expr_adv':('text for-header split, variable and token counts','multiple init payloads','lexically recognized local for','rewrites existing initializer clause','site score and random payload','remaining condition/update can cascade','native-adaptive'),
'func_delete':('AST functions/calls','1','called function definitions','deletes definition, keeps calls','use-aware selection','prototypes may make deletion compile-only legal','native-adaptive'),
'func_inline_conflict_adv':('AST function definitions and parameter spellings','1 conflict construction','function declarations and prototype-compatible names','inserts conflicting prototype for existing function','candidate and return-type choices','preserves original body; no recovery model','native-adaptive'),
'global_use_wrong_type':('AST global type classification and function definitions','type-dispatched use forms','scalar/pointer/aggregate globals','inserts wrong use of existing global','global and function choice','snippet by type; no multi-site closure','mixed'),
'implicit_conv_poison_adv':('AST init, return, assignment, and conditions plus type facts','4 contexts; record/void payload','scalar endpoints in declarations/functions','replaces existing operand or falls back to first function injection','context/type scoring','fallback and void path; no whole-use closure','mixed'),
'insert_bad_array_subscript':('AST array subscripts and scalar globals','1','indexed expressions and scalar types','replaces index with invalid existing scalar class','site/global filters','retains original indexing context','native-adaptive'),
'insert_bad_designator_init':('text designated initializer and index/field matching','field typo, non-ICE, bounds','existing designated initializers','rewrites designator, keeps object and init','seeded payload choices','different invalidity categories; no closure','native-adaptive'),
'insert_bad_free_call':('AST function body anchor','1','function compound','inserts invalid free call','candidate choice','diagnostic severity depends on flags','fixed payload'),
'insert_bad_ret_stackaddr':('AST function-pointer variables','1 carrier','existing function pointer variables','injects stack-address return scenario','eligible anchor selection','can be warning-only or semantic runtime issue','mixed'),
'insert_conflicting_func_decl':('AST existing functions/declarations/compound scopes','prototype variants','file and nested block prototypes','inserts conflicting declaration for known function','scope and variant selection','original declarations remain; no full redecl closure','native-adaptive'),
'insert_deref_nonptr_expr':('AST typed non-pointer DeclRefExpr','1','scalar declaration uses','adds indirection at original use','candidate filter/choice','keeps declaration untouched','native-adaptive'),
'insert_duplicate_enum_constant_adv':('AST enum candidates and enum brace','1','actual enums','duplicates existing enumerator identity','candidate choice','same declaration context','native-adaptive'),
'insert_duplicate_struct_field_adv':('AST existing fields and declaration line','1','record fields','duplicates field declaration','candidate choice','same struct and layout context','native-adaptive'),
'insert_duplicate_switch_case':('AST switch/case/default and case token text','case or default','original switch body','duplicates real label','candidate and insertion selection','existing surrounding switch preserved','native-adaptive'),
'insert_flexible_array_not_last_adv':('AST record selector and member extent','1','selected record definitions','inserts flexible member before existing members','AST filters/selection','other record constraints may also apply','native-adaptive'),
'insert_goto_vla':('AST function body, integer global/parameter for length','1','inserted do block, local VLA','introduces fresh goto and label; existing value can size VLA','global random, no exposed seed parameter','no original jump or scope relation mutated','fixed payload with native value'),
'insert_illegal_break':('AST compound outside allowed control contexts','1','function compounds','inserts break','filtered anchor choice','no preexisting jump changed','fixed payload'),
'insert_illegal_case_default':('AST compounds outside switch and identifier candidates','case or default','function-scope compounds','inserts labels with context-dependent names/values','filtered insertion','may add separate ICE fault','fixed payload'),
'insert_illegal_cast':('AST struct types and deep expression selection','qualified cast chain','function expressions; record-related types','wraps original expression in invalid cast chain','structure/qualifier choices','nested cast can cascade','native-adaptive'),
'insert_illegal_continue':('AST compound not in loop','1','function compounds','inserts continue','filtered anchor choice','no original jump changed','fixed payload'),
'insert_illegal_function_type_object_adv':('text prototype scan plus generated payload','payload variants','file declarations near prototype','inserts derived function-type object pattern','prototype selection','local payload with limited original binding','mixed'),
'insert_illegal_self_nested_struct':('source anchors and generated tag base','payload variants','inserted record declaration','introduces recursive object containment','seeded tag and placement','new record controls main error','fixed payload'),
'insert_invalid_assign_lhs':('AST simple assignment with LHS type classification','typed non-lvalue variants','supported original assignments','replaces real LHS, retains RHS','candidate/typed payload choice','effects depend on original assignment','native-adaptive'),
'insert_invalid_bitfield_width_adv':('AST field candidates and offsets','width payload variants','record fields','reuses real field location/type context','candidate and width choice','may yield multiple independent field constraints','native-adaptive'),
'insert_nonconst_global_init':('AST file-scope initialized declarations and supported type','type-dispatched values','globals','replaces initializer with nonconstant value path','typed declaration choice','retains global storage duration','native-adaptive'),
'insert_param_type_conflict':('AST parameters and declaration spans','type-dependent rewrite','function parameters','changes parameter declaration type','type and candidate selection','body/redeclared signature can cascade','native-adaptive'),
'insert_return_value_in_void_adv':('AST void functions and insertion offsets','1 return shape','void function body','inserts return expression','function and expression selection','diagnostic severity can depend on compiler','mixed'),
'insert_return_void_in_nonvoid_adv':('AST nonvoid function body','1','nonvoid function body','inserts empty return','eligible functions','severity can vary','mixed'),
'insert_struct_type_mismatch':('AST member references plus source macro placement','shadow macro variants','record member-use contexts','temporarily changes record expression via macro','member/temporary type choices','may mask actual nominal type edges','mixed'),
'insert_switch_goto_vla_adv':('text switch/case positions with function fallback','switch-goto and fallback paths','switch or function body','injects new VLA and jump structure','site and safe expression choices','diagnostic sequence intentionally compound','mixed'),
'insert_typedef_chain_proto_conflict':('regex existing prototypes','3','file-scope prototypes','new typedef chain eventually redeclares existing name','uniform prototype plus weighted strategy','RETURNS_FUNCTION, KIND_MISMATCH_VAR, type conflict; synthetic scaffold','mixed'),
'insert_typedef_redefinition_conflict_adv':('AST typedef and text insertion','type-dispatched conflicts','existing typedef declarations','redeclares same spelling with conflicting type','candidate and type choice','shadowing/placement determines whether conflicting','native-adaptive'),
'insert_undefined_goto':('AST compound plus existing label/name collection','1','function compounds','inserts fresh unresolved goto','anchor and fresh name choice','one jump; existing branches unmodified','fixed payload'),
'move_decl_after_first_use_adv':('lexical blocks, function ranges, first identifier token use','3','recognized local declarations','moves or splits declaration/init; can narrow scope','score, top-k, seeded mode','no binding proof; many retained uses and recovery cap','native-adaptive'),
'param_delete':('AST functions/calls and reachability from func1','1','eligible function parameter list','deletes original parameter span','call/reachability filtering','remaining calls/body may error','native-adaptive'),
'prune_nonvoid_return':('AST nonvoid return nodes','1','nonvoid functions','removes return operand','eligible branch selection','severity depends on compiler','native-adaptive'),
'prune_struct_to_forward_decl':('AST record definitions','1','struct/union definitions','replaces actual definition with declaration','eligible record selection','incomplete affected uses can cascade','native-adaptive'),
'prune_var_init':('AST local declaration and initializer ranges','1','local variable declarations','removes existing initializer','candidate filters','uninitialized use need not diagnose','native-adaptive'),
'redeclare_conflicting_type_adv':('regex declarations/prototypes and brace-depth scope','object and function branches','file/block objects plus prototypes','inserts same-name declaration with random type/storage or function signature','scope weighting plus candidate/type choices','no canonical compatibility proof; shadowing can be legal','native-adaptive'),
'return_type_conflict':('collected function declarations and normalized type text','1 type-substitution family','function declarations','changes return type around existing function name','type-conflict choice','other declarations or body may cascade','native-adaptive'),
'swap_call_args_mismatch':('AST call arguments and type categories','1','calls with mismatched type classes','swaps original argument positions','candidate pair filtering','does not prove conversion prohibition','native-adaptive'),
'var_static_extern_conflict_adv':('AST globals and canonical type classifications','storage/type branches','global variable declarations','inserts conflicting type/storage declaration','type and storage selection','linkage and type edges can interact','native-adaptive'),
'vardecl_delete':('AST local declarations and use check','1','local variables','deletes actual declaration','first eligible declaration','retained uses can cascade','native-adaptive'),
}


def metrics(path):
    source = path.read_text()
    physical = len(source.splitlines())
    docstrings = set()
    for n in ast.walk(ast.parse(source)):
        if isinstance(n,(ast.Module,ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.body:
            x=n.body[0]
            if isinstance(x,ast.Expr) and isinstance(x.value,ast.Constant) and isinstance(x.value.value,str):
                docstrings.update(range(x.lineno,x.end_lineno+1))
    ignore = {tokenize.ENCODING, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT,
              tokenize.NL, tokenize.NEWLINE, tokenize.ENDMARKER}
    lines = {i for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type not in ignore
             for i in range(t.start[0],t.end[0]+1)}
    return physical,len(lines-docstrings)


def main():
    source_dir=REPO/'src/edgm/mutators'
    originals={f.stem:f for f in source_dir.glob('*.py') if f.stem!='__init__'}
    assert set(originals)==set(LEGACY)
    fields=('selector','modes','types_scope','operation','selection','multi_error_boundary','adaptation')
    historical = read(REPO/'second_point/evidence/stage8a/internal_edgm_inventory.json')
    old_chains = []
    for record in historical:
        meta=read(record['metadata'])
        src=__import__('pathlib').Path(record['source'])
        text=src.read_text(errors='replace')
        old_chains.append(dict(historical_id=record['historical_id'],source=record['source'],
           source_sha256_verified=hashfile(src)==record['sha256'],metadata_keys=sorted(meta),
           edit_comments=[l.strip()[:240] for l in text.splitlines() if '/* edgm' in l.lower()][:30],
           attribution='chain markers can indicate mutation family; no isolated per-mutator defect attribution or confirmation'))
    write(BASE/'legacy_historical_links.json',old_chains)
    first=[]
    for name, details in sorted(LEGACY.items()):
        path=originals[name]
        physical,effective=metrics(path)
        first.append(dict(mutator=name,source=str(path.relative_to(REPO)),physical_lines=physical,effective_token_lines=effective,
           **dict(zip(fields,details)),sha256=hashfile(path),confirmed_historical_attribution=None))
    write(BASE/'legacy_mutator_audit.json',first)

    overlaps={1:'none exact',2:'insert_typedef_chain_proto_conflict (different target rule); insert_param_type_conflict',
        3:'add_const_keep_writes_adv (qualification depth is different)',4:'break_deref_lvalue_adv; insert_deref_nonptr_expr',
        5:'array_to_pointer_keep_subscript_adv',6:'arg_delete; param_delete',7:'insert_param_type_conflict; swap_call_args_mismatch',
        8:'return_type_conflict',9:'field_delete; insert_struct_type_mismatch',10:'implicit_conv_poison_adv',
        11:'implicit_conv_poison_adv; global_use_wrong_type',12:'binary_op_incompatible_adv',13:'insert_goto_vla',
        14:'insert_switch_goto_vla_adv',15:'insert_duplicate_switch_case',16:'prune_struct_to_forward_decl',
        17:'insert_illegal_self_nested_struct',18:'insert_nonconst_global_init',19:'redeclare_conflicting_type_adv (shared rule family)',
        20:'insert_bad_designator_init',25:'global_use_wrong_type',26:'insert_invalid_assign_lhs',
        27:'insert_struct_type_mismatch',28:'binary_op_incompatible_adv',35:'insert_invalid_bitfield_width_adv',
        36:'insert_invalid_bitfield_width_adv',48:'prune_struct_to_forward_decl',49:'insert_illegal_function_type_object_adv',
        50:'insert_typedef_chain_proto_conflict',51:'insert_typedef_chain_proto_conflict',57:'prune_struct_to_forward_decl',
        58:'var_static_extern_conflict_adv (related declaration scope only)'}
    legacy_mrs={
        1:('mr_member_bitfield_addressability.py','Native scanner follows FieldDecl/reference/address edges with uses closure; full legal width; public exposure restrictions','address_of_bitfield','6.5.3.2p1'),
        2:('mr_typedef_indirect_struct_arg.py','AST declaration-identity scan of explicitly bounded typedef and function pointer shape; record-signature redirection','incompatible_struct_argument','6.5.2.2p2'),
        3:('mr_member_const_aggregate_write.py','AST record and nested-member scan with assignments and bounded alias/escape closure; adds const to one member','not_modifiable_lvalue','6.3.2.1p1;6.5.16p2')}
    enabled=set(read(B/'enabled_mr_registry.json')['enabled_numbers'])
    priority={3,5,7,19,59}
    secondary={1,2,4,6,8,9,11,12,13,15,16,17,20,21,22,29,32,35,36,37,42,43,48,57,58}
    second=[]
    for number in range(1,61):
        mr=f'MR{number:02}'
        r=recipes().get(number)
        if r:
            implementation='stage7_recipes.py + stage7_mr.py; Stage7B typed wrappers for enabled recipes'
            rule,category=r.clause,r.category
            details=dict(core_p0=r.declaration+' '+r.body,core_edit=r.bad,core_tail=r.bad_tail,
                         dependency=r.flow)
        else:
            implementation,dependency,category,rule=legacy_mrs[number]
            details=dict(dependency=dependency)
        second.append(dict(mr=mr,enabled=mr in enabled,implementation=implementation,rule=rule,target_category=category,**details,
            native_search='bounded original AST' if number<=3 else 'only searches original value carrier; no original target constraint search',
            original_decl_mutated='allowed by native entry, not exercised in 7B' if number<=3 else False,
            generated_template_required=number>=4,core_semantic_modes=1,
            seed_changes_target_mechanism=False,variation='input route, wrapper and original position; core invariant',
            interaction='same declaration, two constraint sites' if number==59 else
                       'generic selection mediates ICE loss; one violated constraint' if number==60 else
                       'closed expected target set; independently competing roots outside model',
            legacy_overlap=overlaps.get(number,'no direct implementation overlap identified'),
            oracle_scope='bounded rule/impact with shape restrictions' if number<=3 else 'approved exact recipe and graph/anchor replay',
            proposed_disposition='V2_PRIORITY' if number in priority else 'RETAIN_AND_REASSESS' if number in secondary else
              'REGRESSION_ONLY' if mr in enabled else 'KEEP_QUARANTINED'))
    write(BASE/'all_mr_audit.json',second)
    for name,table in [('legacy_mutator_audit',first),('all_mr_audit',second)]:
        columns=list(dict.fromkeys(k for row in table for k in row))
        with (BASE/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as csvfile:
            writer=csv.DictWriter(csvfile,columns)
            writer.writeheader()
            writer.writerows(table)


if __name__=='__main__':
    main()
