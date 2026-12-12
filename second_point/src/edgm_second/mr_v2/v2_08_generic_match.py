"""Loss of compatible association in a generic selection without a default."""
from clang.cindex import CursorKind

from ..c11_type_queries import Decision
from ..semantic_adaptation import generic_selection
from .base import Rule


def decide(facts, *, record_fields=None):
    associations = facts.get("associations")
    if associations is None:
        return Decision("UNKNOWN", "GENERIC_ASSOCIATIONS_UNPROVED")
    if any(item.get("default") is True for item in associations):
        return Decision("UNKNOWN", "DEFAULT_OUTSIDE_MATCH_LOSS_SUBSET")
    return generic_selection(facts.get("control"), associations,
                             context_proven=facts.get("context_proven"))


RULE = Rule("V2-08", "MR22", "6.5.1.1p2", "generic_no_match", decide)


def propose(s, site):
    """Change a simple controlling cast to an independently unmatched type."""
    from ..aggregate_analysis import K
    from ..c11_type_queries import kind
    from .native import LocalEdit, require

    ast = s.ast
    _, consumer = ast.above(site)
    require(consumer is not None and ast.nodes[consumer].kind == K.RETURN_STMT,
            "GENERIC_CONSUMER_CONSTRAINT_UNPROVED")
    control = ast.peel(ast.children[site][0])
    require(ast.nodes[control].kind == K.CSTYLE_CAST_EXPR, "SIMPLE_GENERIC_CAST_REQUIRED")
    supported = {("int",): "INT", ("long",): "LONG", ("unsigned", "int"): "UINT"}
    cast = s.lexical(control)
    words = [t[0] for t in cast]
    require(len(words) >= 4 and words[0] == "(" and words[-2] == ")" and words[-1] == "0"
            and tuple(words[1:-2]) in supported, "CAST_TYPE_OR_VALUE_OUTSIDE_SUBSET")
    typ = ast.fact(ast.nodes[control].type)
    require(kind(typ) == supported[tuple(words[1:-2])], "CONTROL_TYPE_FACT_CONFLICT")
    end = s.span(control)[1]
    remainder = [word[0] for word in s.lexical(site) if word[1] >= end]
    require(len(remainder) >= 5 and remainder[0] == "," and remainder[-1] == ")",
            "GENERIC_ASSOCIATION_RANGE_UNPROVED")
    items = []
    current = []
    for word in remainder[1:]:
        if word in {",", ")"}:
            require(len(current) >= 3 and current[-2] == ":" and current[-1].isdecimal()
                    and int(current[-1]) <= 99 and tuple(current[:-2]) in supported,
                    "SIMPLE_COMPLETE_ASSOCIATION_REQUIRED")
            items.append({"type": {"levels": [{"kind": supported[tuple(current[:-2])]}]},
                          "complete_non_vm": True})
            current = []
        else:
            current.append(word)
    require(not current and len(ast.children[site]) == 1 + len(items), "GENERIC_ASSOCIATION_ROLES_UNPROVED")
    before = {"control": typ, "associations": items, "context_proven": True}
    alternatives = []
    for spelling, tag in supported.items():
        after = {**before, "control": {"levels": [{"kind": tag}]}}
        if decide(after).status == "DISALLOWED":
            alternatives.append((spelling, after))
    require(bool(alternatives), "UNMATCHED_TYPE_OUTSIDE_BOUNDED_SET")
    spelling, after = alternatives[0]
    a, b = cast[1][1], cast[-3][2]
    start, _ = s.span(site)
    return LocalEdit((s.change(a, b, " ".join(spelling)),),
                     {"control_range": list(s.span(control)), "enclosing_ast": ast.location(site),
                      "association_kinds": [kind(item["type"]) for item in items]},
                     before, after, (("generic", start), ("cast", cast[0][1]), ("type_name", a)),
                     s.span(site), content={"control_type": " ".join(spelling)})


SOURCE = (CursorKind.GENERIC_SELECTION_EXPR, "generic_control", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
