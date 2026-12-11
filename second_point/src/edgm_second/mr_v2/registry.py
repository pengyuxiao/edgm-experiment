"""Registry of implemented local proof responsibilities only."""
from types import MappingProxyType
from ..aggregate_analysis import K

from . import (
    v2_01_subscript, v2_02_indirection, v2_03_prototype_argument,
    v2_04_aggregate_write, v2_05_bitfield_width, v2_06_sizeof_bitfield,
    v2_07_assertion_ice, v2_08_generic_match,
)

_RULES = (
    v2_01_subscript.RULE, v2_02_indirection.RULE, v2_03_prototype_argument.RULE,
    v2_04_aggregate_write.RULE, v2_05_bitfield_width.RULE, v2_06_sizeof_bitfield.RULE,
    v2_07_assertion_ice.RULE, v2_08_generic_match.RULE,
)
LOCAL_RULES = MappingProxyType({rule.rule_id: rule for rule in _RULES})


# Offsets are physical AST starts with rule-specific roles, not source searches.

SOURCE_RULES = MappingProxyType({
    "V2-01": (K.VAR_DECL, "array_declaration", None),
    "V2-02": (K.UNARY_OPERATOR, "indirection", v2_02_indirection.propose),
    "V2-03": (K.CALL_EXPR, "fixed_record_argument", v2_03_prototype_argument.propose),
    "V2-04": (K.BINARY_OPERATOR, "aggregate_assignment", v2_04_aggregate_write.propose),
    "V2-05": (K.FIELD_DECL, "bitfield_width", v2_05_bitfield_width.propose),
    "V2-06": (K.CXX_UNARY_EXPR, "sizeof_field", v2_06_sizeof_bitfield.propose),
    "V2-07": (K.STATIC_ASSERT, "static_assert_operand", v2_07_assertion_ice.propose),
    "V2-08": (K.GENERIC_SELECTION_EXPR, "generic_control", v2_08_generic_match.propose),
})
