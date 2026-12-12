"""Registry of implemented local proof responsibilities only."""
from types import MappingProxyType

from . import (
    v2_01_subscript, v2_02_indirection, v2_03_prototype_argument,
    v2_04_aggregate_write, v2_05_bitfield_width, v2_06_sizeof_bitfield,
    v2_07_assertion_ice, v2_08_generic_match,
    v2_09_call_arity, v2_10_return_conversion, v2_11_array_redeclaration,
    v2_12_bitfield_address, v2_13_vm_scope, v2_14_case_collision, v2_15_case_ice,
    v2_16_array_element_completeness, v2_17_static_initializer,
    v2_18_positive_constant_bound, v2_19_generic_associations,
    v2_20_compound_literal_completeness, v2_21_vla_initializer,
    v2_22_thread_storage, v2_23_restrict_object_pointer, v2_24_atomic_specifier,
)

_MODULES = (
    v2_01_subscript,
    v2_02_indirection,
    v2_03_prototype_argument,
    v2_04_aggregate_write,
    v2_05_bitfield_width,
    v2_06_sizeof_bitfield,
    v2_07_assertion_ice,
    v2_08_generic_match,
)
LOCAL_RULES = MappingProxyType({module.RULE.rule_id: module.RULE for module in _MODULES})
SOURCE_RULES = MappingProxyType({module.RULE.rule_id: module.SOURCE for module in _MODULES})

# Historical tools consume the original eight-entry views above.
_ADDITIONS = (
    v2_09_call_arity, v2_10_return_conversion, v2_11_array_redeclaration,
    v2_12_bitfield_address, v2_13_vm_scope, v2_14_case_collision, v2_15_case_ice,
    v2_16_array_element_completeness, v2_17_static_initializer,
    v2_18_positive_constant_bound, v2_19_generic_associations,
    v2_20_compound_literal_completeness, v2_21_vla_initializer,
    v2_22_thread_storage, v2_23_restrict_object_pointer, v2_24_atomic_specifier,
)
ALL_RULES = MappingProxyType({module.RULE.rule_id: module.RULE for module in _MODULES + _ADDITIONS})
ALL_SOURCE_RULES = MappingProxyType({module.RULE.rule_id: module.SOURCE for module in _MODULES + _ADDITIONS})
