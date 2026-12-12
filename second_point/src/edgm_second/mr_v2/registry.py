"""Registry of implemented local proof responsibilities only."""
from types import MappingProxyType

from . import (
    v2_01_subscript, v2_02_indirection, v2_03_prototype_argument,
    v2_04_aggregate_write, v2_05_bitfield_width, v2_06_sizeof_bitfield,
    v2_07_assertion_ice, v2_08_generic_match,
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
