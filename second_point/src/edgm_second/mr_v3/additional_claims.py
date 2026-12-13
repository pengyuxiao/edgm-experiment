"""Independent semantic propositions and deliberately bounded message readers."""
import re

# A reason is produced by the local rule on semantic evidence before compilation.
# Message templates extract a stated proposition; no claim is inferred from severity or silence.
PROPOSITIONS = {
    "V2-13": ("GOTO_ENTERS_VM_SCOPE", "goto_enters_vm_scope", True),
    "V2-15": ("CASE_REQUIRES_ICE", "case_label_is_ice", False),
    "V2-16": ("INCOMPLETE_ARRAY_ELEMENT", "array_element_complete", False),
    "V2-17": ("STATIC_OBJECT_READ_NOT_CONSTANT", "initializer_is_constant", False),
    "V2-19": ("COMPATIBLE_GENERIC_ASSOCIATION_TYPES", "generic_association_types_compatible", True),
    "V2-20": ("INCOMPLETE_RECORD_COMPOUND_LITERAL", "compound_literal_type_complete", False),
    "V2-21": ("VLA_INITIALIZER", "initialized_variable_length_array", True),
    "V2-22": ("THREAD_SPECIFIERS_CONFLICT", "thread_storage_disagrees", True),
    "V2-23": ("RESTRICT_FUNCTION_POINTER", "restricted_pointee_is_function", True),
    "V2-24": ("QUALIFIED_ATOMIC_TYPE_OPERAND", "atomic_operand_is_qualified", True),
}

# Text has its own proposition polarity. It is independent of the proof table.
TEMPLATES = {
    "jump into scope of identifier with variably modified type": ("goto_enters_vm_scope", True),
    "goto enters the scope of a variably modified object": ("goto_enters_vm_scope", True),
    "goto remains outside the scope of a variably modified object": ("goto_enters_vm_scope", False),
    "case label is not an integer constant expression": ("case_label_is_ice", False),
    "case label does not reduce to an integer constant": ("case_label_is_ice", False),
    "case label is an integer constant expression": ("case_label_is_ice", True),
    "array type has incomplete element type": ("array_element_complete", False),
    "array has incomplete element type": ("array_element_complete", False),
    "array element type is complete": ("array_element_complete", True),
    "initializer element is not constant": ("initializer_is_constant", False),
    "initializer element is not a compile-time constant": ("initializer_is_constant", False),
    "initializer element is a compile-time constant": ("initializer_is_constant", True),
    "generic association types are compatible": ("generic_association_types_compatible", True),
    "generic association types are incompatible": ("generic_association_types_compatible", False),
    "compound literal has incomplete type": ("compound_literal_type_complete", False),
    "compound literal type is complete": ("compound_literal_type_complete", True),
    "variable length array may not be initialized": ("initialized_variable_length_array", True),
    "variable length array is initialized": ("initialized_variable_length_array", True),
    "initialized array has a constant bound": ("initialized_variable_length_array", False),
    "redeclarations disagree on thread-local storage": ("thread_storage_disagrees", True),
    "redeclarations agree on thread-local storage": ("thread_storage_disagrees", False),
    "restrict-qualified pointer points to a function": ("restricted_pointee_is_function", True),
    "restrict-qualified pointer points to an object": ("restricted_pointee_is_function", False),
    "_Atomic type operand is qualified": ("atomic_operand_is_qualified", True),
    "_Atomic type operand is unqualified": ("atomic_operand_is_qualified", False),
}

# A vague objection to the bound cannot assert its value or distinguish zero from negative.
ARRAY_BOUND = re.compile(r"(?:constant )?array bound (?:is|has value) (-?\d+)")


def extract(message):
    if message in TEMPLATES:
        key, value = TEMPLATES[message]
        return {key: value}
    if match := ARRAY_BOUND.fullmatch(message):
        return {"constant_array_bound_value": int(match[1])}
    patterns = (
        (r"thread-local declaration of '[^']+' follows non-thread-local declaration", "thread_storage_disagrees"),
        (r"pointer to function type '[^']+' may not be 'restrict' qualified", "restricted_pointee_is_function"),
        (r"_Atomic cannot be applied to qualified type '[^']+'", "atomic_operand_is_qualified"),
        (r"_Generic specifies two compatible types", "generic_association_types_compatible"),
    )
    for pattern, key in patterns:
        if re.fullmatch(pattern, message):
            return {key: True}
    return {}


_CURRENT_EXPLICIT = (
    (r"array (?:type )?has (incomplete|complete) element type(?: '[^']+')?",
     "array_element_complete", "complete"),
    (r"'?_Generic'? specifies two (compatible|incompatible) types",
     "generic_association_types_compatible", "compatible"),
)
_CURRENT_TRUE = (
    (r"type '[^']+' in generic association compatible with previously specified type '[^']+'",
     "generic_association_types_compatible"),
    (r"variable-sized object may not be initialized(?: except with an empty initializer)?",
     "initialized_variable_length_array"),
    (r"pointer to function type '[^']+'(?: \(aka '[^']+'\))? may not be 'restrict' qualified",
     "restricted_pointee_is_function"),
    (r"'_Atomic' applied to a qualified type", "atomic_operand_is_qualified"),
    (r"'_Alignas' attribute cannot be applied to a variable with 'register' storage class",
     "register_alignment_conflict"),
)
_GENERIC_CONTROL = re.compile(
    r"'_Generic' selector of type '([^']+)' is not compatible with any association|"
    r"controlling expression type '([^']+)' not compatible with any generic association type")


def extract_current(message):
    """Recognize explicit propositions while keeping contextual inference out of prose decoding."""
    for pattern, key, positive in _CURRENT_EXPLICIT:
        if match := re.fullmatch(pattern, message):
            return {key: match[1] == positive}
    for pattern, key in _CURRENT_TRUE:
        if re.fullmatch(pattern, message):
            return {key: True}
    if match := _GENERIC_CONTROL.fullmatch(message):
        return {"control_type": match[1] or match[2]}
    return extract(message)


def infer(rule, verdict, after):
    proposition = PROPOSITIONS.get(rule)
    if proposition and verdict == ("DISALLOWED", proposition[0]):
        return {proposition[1]: proposition[2]}
    if rule == "V2-18" and verdict == ("DISALLOWED", "NONPOSITIVE_CONSTANT_ARRAY_BOUND"):
        expression = after["expression"]
        value = expression.get("value")
        if expression.get("form") == "enumerator" and type(value) is int and value <= 0:
            return {"constant_array_bound_value": value}
    return {}
