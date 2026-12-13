"""Positive ICE width versus an independently established target limit."""
from clang.cindex import CursorKind

from ..bitfield_queries import width_constraint
from ..c11_type_queries import Decision
from ..semantic_adaptation import integer_expression
from .base import Rule


def decide(facts, *, record_fields=None):
    limit = facts.get("max_width")
    if type(limit) is not int or limit < 1:
        return Decision("UNKNOWN", "BASE_WIDTH_UNPROVED")
    if type(facts.get("named")) is not bool:
        return Decision("UNKNOWN", "BITFIELD_DECLARATION_FACTS_MISSING")
    ice = integer_expression(facts.get("expression", {}))
    if ice["status"] == "KNOWN" and ice["value"] <= 0:
        return Decision("UNKNOWN", "NONPOSITIVE_WIDTH_OUTSIDE_SUBSET")
    return width_constraint(ice, named=facts["named"], type_kind=facts.get("type_kind"), max_width=limit)


RULE = Rule("V2-05", "MR35", "6.7.2.1p4", "invalid_bitfield_width", decide)


def propose(s, site, target):
    """Edit the existing positive decimal width on an isolated record declaration."""
    from ..aggregate_analysis import K
    from ..semantic_adaptation import unsigned_int_width
    from .fixed_shapes import has_closed_record_references
    from .native import LocalEdit, require

    ast = s.ast
    field = ast.nodes[site]
    owner = ast.parents[site]
    require(owner is not None and ast.nodes[owner].kind == K.STRUCT_DECL
            and ast.parents[owner] == 0 and field.is_bitfield() and field.spelling
            and has_closed_record_references(s, owner, ())
            and s.unqualified(site, "UINT"), "ISOLATED_UNSIGNED_BITFIELD_REQUIRED")
    require(target is not None, "BOUND_TARGET_MODEL_REQUIRED")
    status, maximum = unsigned_int_width(target["profile"], target["bound_identity"],
                                         target["current_identity"], clang_size=field.type.get_size())
    require(status.status == "KNOWN", status.reason)
    word = s.lexical(site)
    require(len(word) == 5 and [item[0] for item in word[:4]] ==
            ["unsigned", "int", field.spelling, ":"] and word[4][0].isdecimal(),
            "POSITIVE_DECIMAL_WIDTH_REQUIRED")
    width = int(word[4][0])
    require(0 < width == field.get_bitfield_width() <= maximum, "C11_LEGAL_WIDTH_REQUIRED")
    before = {"named": True, "type_kind": "UINT", "max_width": maximum,
              "expression": {"form": "literal", "value": width}}
    after = {**before, "expression": {"form": "literal", "value": maximum + 1}}
    return LocalEdit((s.change(*word[4][1:], str(maximum + 1)),),
                     {"field": s.identity(site), "record": s.identity(owner),
                      "target_identity": target["current_identity"]}, before, after,
                     (("field", word[2][1]), ("width", word[4][1])), s.span(site),
                     content={"field_name": field.spelling, "base_width": maximum,
                              "bitfield_width": maximum + 1, "width_exceeds_base": True})


SOURCE = (CursorKind.FIELD_DECL, "bitfield_width", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
