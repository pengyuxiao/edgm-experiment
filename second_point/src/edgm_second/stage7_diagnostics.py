"""Opt-in lexical diagnostic categories. Unknown never means consistent.

This interprets raw messages, not source semantics or expected Oracle answers.
Old stage3 rules and their version remain unchanged outside this rule set.
"""
import re
VERSION='stage7a-c11-category-v3'
QUALITY_VERSION='c11-diagnostic-quality-category-v1'
RULES=[
 (r'cannot take address of bit-field|address of bit-field requested','address_of_bitfield'),
 (r'sizeof.*bit.field|bit.field.*sizeof','sizeof_bitfield'),
 (r'invalid type argument of unary|indirection requires pointer operand','invalid_indirection'),
 (r'subscripted value is (?:neither|not)|subscripted value is not','invalid_subscript'),
 (r'too (?:few|many) arguments|not enough arguments|expected \d+, have \d+','argument_count'),
 (r'incompatible type for argument|passing .* to parameter of incompatible type','incompatible_struct_argument'),
 (r'incompatible types when returning|returning .* from a function with incompatible result type','incompatible_return'),
 (r'has no member named|no member named','missing_member'),
 (r'type mismatch in conditional expression|incompatible operand types .*:|incompatible operand types \(','incompatible_conditional'),
 (r'incompatible types when assigning|assigning to .* from incompatible type','incompatible_assignment'),
 (r'invalid operands to binary|invalid operands to .*expression','invalid_arithmetic'),
 (r'jump into scope of identifier with variably modified type|cannot jump from this goto statement','goto_enters_vm_scope'),
 (r'switch jumps into scope|cannot jump from switch statement','switch_enters_vm_scope'),
 (r'duplicate case value','duplicate_case'),
 (r'invalid application of .?sizeof.? to incomplete type|invalid application of .?sizeof.? to an incomplete type','incomplete_sizeof'),
 (r'field .* has incomplete type|field has incomplete type','incomplete_member'),
 (r'initializer element is not constant|initializer element is not a compile-time constant','nonconstant_static_initializer'),
 (r'conflicting types for|redefinition of .* with a different type','conflicting_array_declarations'),
 (r'array index in initializer exceeds array bounds|array designator index .* exceeds array bounds','invalid_designator'),
 (r'_Generic.*specifies two compatible types|type .* in generic association compatible with previously specified type|compatible with previously specified type','generic_duplicate_type'),
 (r'_Generic.*selector.*not compatible|controlling expression type .* not compatible with any generic association','generic_no_match'),
 (r'_Generic.*association.*incomplete type|type .* in generic association incomplete|type .* in generic association incomplete|type .* in generic association .*incomplete','generic_incomplete_type'),
 (r'_Generic.*association.*variable length|type .* in generic association is a variably modified type','generic_vm_type'),
 (r'called object(?: .*?)? is not a function|called object type .* is not a function','call_non_function'),
 (r'assignment of read-only|read-only variable is not assignable|cannot assign to .*const-qualified|expression is not assignable','not_modifiable_lvalue'),
 (r'request for member .* in something not a structure or union|member reference base type .* is not a structure or union','invalid_member_access'),
 (r'static assertion failed','static_assertion_failed'),
 (r'expression in static assertion is not constant|static assertion expression is not an integral constant expression','nonconstant_static_assert'),
 (r'case label does not reduce to an integer constant','nonconstant_case'),
 (r'size of array .* is negative|array size is negative|declared as an array with a negative size','negative_array_bound'),
 (r'enumerator value .* is not representable in type .int.|ISO C restricts enumerator values','enum_out_of_int_range'),
 (r'width of .* exceeds its type|width of bit-field .* exceeds the width','invalid_bitfield_width'),
 (r'bit-field .* width not an integer constant','nonconstant_bitfield_width'),
 (r'requested alignment .* is not a positive power of 2|requested alignment is not a power of 2|requested alignment .* is not a power of 2','invalid_alignment'),
 (r'_Alignas.*cannot reduce alignment|requested alignment is less than minimum alignment','weakened_alignment'),
 (r'alignment specified for .register.|alignment.*register|_Alignas.*register','alignment_register_conflict'),
 (r'address of register variable requested|address of register variable','address_of_register'),
 (r'object with variably modified type must have no linkage|variably modified type declaration cannot have .extern.|variably modified.*linkage','vm_linkage'),
 (r'variably modified .* at file scope|variably modified type declaration not allowed at file scope|variable length array declaration not allowed at file scope','vm_file_scope'),
 (r'storage size of .* isn.t constant|variable length array declaration cannot have .static. storage duration','vla_static_storage'),
 (r'variable-sized object may not be initialized|variable.sized object may not be initialized|compound literal has variable size|compound literal cannot be of variable-length array type','vla_initialization'),
 (r'fields must have a constant size|member .* has a variably modified type','vm_record_member'),
 (r'array type has incomplete element type|array has incomplete element type','incomplete_array_element'),
 (r'array of functions|array .* declared as function|array .* function type','function_array_element'),
 (r'function returning an array|function returning a function|function cannot return (?:array|function) type','invalid_function_return_type'),
 (r'_Atomic.*applied to|_Atomic.*qualified (?:array|function)|atomic specifier .* invalid','invalid_atomic_type'),
 (r'invalid use of .restrict.|restrict requires a pointer|pointer to function type .* may not be .restrict. qualified','invalid_restrict_type'),
 (r'compound literal has incomplete type|invalid use of undefined type|invalid use of incomplete typedef|variable has incomplete type','incomplete_compound_literal'),
 (r'non-thread-local declaration .* follows thread-local|thread-local declaration .* follows non-thread-local|non-thread-local declaration .* follows thread-local declaration','thread_local_redeclaration'),
 (r'_Generic.*selector matches multiple associations','generic_multiple_match'),
 (r'expression is not an integer constant expression','non_integer_constant_expression'),
]


def extend(observation,semantic_context=None, *, quality_v2=False):
    for d in observation['diagnostics']:
        if d['severity'] not in ('error','fatal error'):continue
        for expression,category in RULES:
            if re.search(expression,d['raw_message'],re.I):
                d['diagnostic_category']=category;d['category_rule_version']=VERSION;break
        if quality_v2 and d['diagnostic_category']=='unknown' and re.fullmatch(
                r"redeclaration of '[^']+' with a different type: '[^']+\[\d+\]' vs '[^']+\[\d+\]'",
                d['raw_message']):
            d['diagnostic_category']='conflicting_array_declarations'
            d['category_rule_version']=QUALITY_VERSION
        if d['diagnostic_category']=='non_integer_constant_expression':
            # This role comes only from transported P0 FieldDecl width tokens,
            # not the MR id, expected category, or a guessed diagnostic answer.
            for ctx in semantic_context or []:
                if ctx['role'] in ('bitfield_width','case_label') and d['file']==ctx['file'] and d['byte_offset'] in ctx['exact_offsets']:
                    d['diagnostic_category']={'bitfield_width':'nonconstant_bitfield_width','case_label':'nonconstant_case'}[ctx['role']]
                    d['classification_basis']='generic ICE message + exact precompile AST role '+ctx['role'];break
    observation['extension_rule_version']=QUALITY_VERSION if quality_v2 else VERSION
    return observation
