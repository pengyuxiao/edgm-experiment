"""Remove a bound label prefix from a simple function-block statement."""
from ..mr_v2.base import Rule
from ..mr_v2.fixed_shapes import K, ancestors, decision, result
from ..mr_v2.native import require
from .source_analysis import comments_as_space


def decide(facts, **_):
    exists = facts.get("target_exists_in_function")
    return decision(exists if type(exists) is bool else None, "BOUND_FUNCTION_LABEL", "MISSING_FUNCTION_LABEL")


def propose(s, site):
    ast = s.ast
    target = ast.nodes[site].referenced
    label = ast.index.get(target) if target else None
    require(label is not None and ast.nodes[label].kind == K.LABEL_STMT, "BOUND_LABEL_REQUIRED")
    function = ancestors(s, site, K.FUNCTION_DECL)
    require(function is not None and function == ancestors(s, label, K.FUNCTION_DECL),
            "SAME_FUNCTION_GOTO_AND_LABEL_REQUIRED")
    require(s.refs(label, {K.GOTO_STMT}) == [site], "SOLE_BOUND_GOTO_REQUIRED")
    require(not any(node.kind.name == "ADDR_LABEL_EXPR" for node in ast.nodes),
            "INDIRECT_LABEL_USE_UNSUPPORTED")
    body = ast.children[label]
    parent = ast.parents[label]
    require(len(body) == 1 and (ast.nodes[body[0]].kind.is_statement() or ast.nodes[body[0]].kind.is_expression())
            and parent is not None and ast.nodes[parent].kind == K.COMPOUND_STMT,
            "DIRECT_LABELED_STATEMENT_REQUIRED")
    name = ast.nodes[label].spelling
    tokens = s.lexical(site)
    label_tokens = s.lexical(label)
    require([t[0] for t in tokens] == ["goto", name]
            and [t[0] for t in label_tokens[:2]] == [name, ":"], "LABEL_SPELLING_UNPROVED")
    body_start = s.span(body[0])[0]
    prefix_end = label_tokens[1][2]
    require(s.span(label)[0] == label_tokens[0][1] and body_start >= prefix_end
            and not comments_as_space(s.data[prefix_end:body_start]).strip(),
            "LABEL_PREFIX_RANGE_UNPROVED")
    return result(s, site, [s.change(label_tokens[0][1], label_tokens[1][2], "")],
                  {"label": s.identity(label)},
                  {"target_exists_in_function": True, "label_name": name},
                  {"target_exists_in_function": False, "label_name": name},
                  anchors=[("goto", tokens[0][1]), ("label_use", tokens[1][1])])


RULE = Rule("V3-01", "", "6.8.6.1p1", "undefined_goto_label", decide)
SOURCE = (K.GOTO_STMT, "bound_goto_label", propose)
