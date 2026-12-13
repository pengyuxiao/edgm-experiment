"""Bounded C11 rule with a fixed legal control."""
from .base import Rule
from .fixed_shapes import K, decision, declaration_semicolon, node_children
from .native import LocalEdit, require

LEGAL_SOURCE = (
    "int f(int n) { if (n <= 0) return 0; int a[n]; goto done; done: a[0] = 0; return a[0]; }\n"
)
EXPECTED_ROLES = (("VAR_DECL", 1), ("GOTO_STMT", 1), ("LABEL_STMT", 1),)


def decide(facts, **_):
    outside, target = facts.get("source_outside"), facts.get("target_inside")
    known = type(outside) is bool and type(target) is bool
    return decision(not (outside and target) if known else None, "NO_ENTRY_INTO_VM_SCOPE", "GOTO_ENTERS_VM_SCOPE")


def propose(s, site):
    ast = s.ast
    parent = ast.parents[site]
    target = ast.nodes[site].referenced
    label = ast.index.get(target) if target else None
    require(parent is not None and ast.nodes[parent].kind == K.COMPOUND_STMT
            and label is not None and ast.parents[label] == parent and ast.nodes[label].kind == K.LABEL_STMT,
            "SAME_BLOCK_GOTO_LABEL_REQUIRED")
    statements = ast.children[parent]
    index = statements.index(site)
    require(0 < index and index + 1 < len(statements) and statements[index + 1] == label,
            "ADJACENT_GOTO_AND_LABEL_REQUIRED")
    declaration_stmt = statements[index - 1]
    require(ast.nodes[declaration_stmt].kind == K.DECL_STMT, "ADJACENT_VM_DECLARATION_REQUIRED")
    declaration, = node_children(s, declaration_stmt, 1, "SINGLE_VM_DECLARATION_REQUIRED")
    node = ast.nodes[declaration]
    bounds = [i for i in ast.children[declaration] if ast.nodes[i].kind.is_expression()]
    require(node.kind == K.VAR_DECL and node.type.get_canonical().kind.name == "VARIABLEARRAY"
            and ast.variable_initializer(declaration) is None and len(bounds) == 1
            and all(i in bounds or ast.nodes[i].kind == K.TYPE_REF for i in ast.children[declaration]),
            "UNINITIALIZED_VLA_REQUIRED")
    a, c = s.span(declaration_stmt)[0], s.span(site)[0]
    b, d = declaration_semicolon(s, declaration), declaration_semicolon(s, site)
    require(not s.data[b:c].strip(), "GOTO_DECLARATION_GAP_UNPROVED")
    edits = (s.change(a, b, s.data[c:d].decode()), s.change(c, d, s.data[a:b].decode()))
    return LocalEdit(edits, {"declaration": s.identity(declaration), "label": s.span(label)},
                     {"source_outside": False, "target_inside": True},
                     {"source_outside": True, "target_inside": True},
                     (("goto", a),), (a, d))


RULE = Rule("V2-13", "MR13", "6.8.6.1p1", "goto_enters_vm_scope", decide)
SOURCE = (K.GOTO_STMT, "goto_vla_scope", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE, legal_fixture=(LEGAL_SOURCE, EXPECTED_ROLES)))
