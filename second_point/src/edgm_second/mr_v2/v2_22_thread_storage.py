"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, decision, declaration_semicolon, result
from .native import require

LEGAL_SOURCE = (
    "extern _Thread_local int counter;\n"
    "_Thread_local int counter;\n"
    "int read(void) { return counter; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 2), ("DECL_REF_EXPR", 1),)


def decide(facts, **_):
    written = facts.get("thread_local_specifiers")
    known = (facts.get("same_entity") is True and isinstance(written, list) and len(written) == 2
             and all(type(v) is bool for v in written))
    return decision(not any(written) or all(written) if known else None,
                    "THREAD_SPECIFIERS_CONSISTENT", "THREAD_SPECIFIERS_CONFLICT")


def propose(s, site):
    ast = s.ast
    node = ast.nodes[site]
    first = ast.index.get(node.canonical)
    require(first not in {None, site} and ast.parents[first] == ast.parents[site] == 0
            and node.linkage.name == "EXTERNAL" and ast.nodes[first].linkage.name == "EXTERNAL"
            and sum(n.kind == K.VAR_DECL and n.canonical == node.canonical for n in ast.nodes) == 2,
            "TWO_FILE_DECLARATIONS_OF_SAME_ENTITY_REQUIRED")
    first_tokens = s.lexical(first)
    require([t[0] for t in first_tokens] == ["extern", "_Thread_local", "int", node.spelling]
            and [t[0] for t in s.lexical(site)] == ["_Thread_local", "int", node.spelling],
            "EXACT_THREAD_STORAGE_CONTROL_REQUIRED")
    declaration_semicolon(s, first)
    declaration_semicolon(s, site)
    return result(s, site, [s.change(first_tokens[1][1], first_tokens[2][1], "")],
                  {"first": s.identity(first), "second": s.identity(site)},
                  {"same_entity": True, "thread_local_specifiers": [True, True]},
                  {"same_entity": True, "thread_local_specifiers": [False, True]},
                  anchors=[("declaration", node.location.offset), ("thread_specifier", s.span(site)[0])])


RULE = Rule("V2-22", "MR58", "6.7.1p3", "thread_local_redeclaration", decide)
SOURCE = (K.VAR_DECL, "thread_local_redeclaration", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
