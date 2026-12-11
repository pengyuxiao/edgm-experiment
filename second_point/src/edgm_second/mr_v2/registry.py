"""Registry of implemented local proof responsibilities only."""
from types import MappingProxyType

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
