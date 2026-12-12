"""Record-valued fixed argument at an already resolved direct prototype."""
from clang.cindex import CursorKind

from ..c11_type_queries import Decision, kind
from ..function_call_analysis import fixed_argument_conversion
from .base import Rule


def decide(facts, *, record_fields=None):
    if facts.get("direct_prototype") is not True:
        return Decision("UNKNOWN", "DIRECT_PROTOTYPE_UNPROVED")
    formal, actual = facts.get("formal"), facts.get("actual")
    if kind(formal) != "RECORD" or kind(actual) != "RECORD":
        return Decision("UNKNOWN", "RECORD_ARGUMENT_SUBSET_ONLY")
    return fixed_argument_conversion(formal, actual)


RULE = Rule("V2-03", "MR07", "6.5.2.2p2;6.5.16.1p1", "incompatible_struct_argument", decide)


def propose(s, site):
    """Substitute an already existing, initialized local record at a real call."""
    from ..aggregate_analysis import K
    from ..function_call_analysis import DirectCallQueries
    from .native import LocalEdit, require

    ast = s.ast
    # Reuse the existing public direct-call/prototype/parameter resolver.
    call_queries = DirectCallQueries(ast.path, s.runtime)
    require(call_queries.analysis.source_sha256 == ast.source_sha256
            and call_queries.analysis.location(site) == ast.location(site), "PROTOTYPE_SNAPSHOT_MISMATCH")
    call = call_queries.call(site)
    require(call["status"] == "KNOWN" and not call["prototype"]["variadic"]
            and len(call["arguments"]) == 1, "SINGLE_FIXED_DIRECT_ARGUMENT_REQUIRED")
    argument = call["arguments"][0]
    require(argument["parameter"] is not None and call["target"]["file"] == s.path,
            "MAIN_FILE_FORMAL_IDENTITY_REQUIRED")
    children = ast.children[site]
    require(len(children) == 2, "SINGLE_DIRECT_CALL_OPERAND_REQUIRED")
    bare = ast.peel(children[1])
    original = s.reference(bare, K.VAR_DECL)
    block = s.block_var(original)
    _, stmt = ast.above(site)
    while stmt is not None and ast.parents[stmt] != block:
        stmt = ast.parents[stmt]
    # Subset: direct top-level return in the same compound block as the
    # declarations, with no earlier intervening statements.
    require(stmt is not None and ast.nodes[stmt].kind == K.RETURN_STMT, "CALL_SCOPE_UNPROVED")
    alternatives = []
    for prior in ast.children[block]:
        if prior == stmt:
            break
        require(ast.nodes[prior].kind == K.DECL_STMT, "INTERVENING_CONTROL_OR_WRITES")
        for i in ast.children[prior]:
            if i == original or ast.nodes[i].kind != K.VAR_DECL or not s.unqualified(i, "RECORD"):
                continue
            if len(s.children(i, K.INIT_LIST_EXPR)) != 1:
                continue
            if any(ast.parents[j] != prior and ast.nodes[j].spelling == ast.nodes[i].spelling
                   and ast.nodes[j].kind in {K.VAR_DECL, K.PARM_DECL}
                   for j in range(len(ast.nodes))):
                continue
            facts = {"formal": argument["signature"], "actual": ast.fact(ast.nodes[i].type),
                     "direct_prototype": True}
            if decide(facts).status == "DISALLOWED":
                alternatives.append((i, facts))
    require(len(alternatives) == 1, "UNIQUE_INCOMPATIBLE_INITIALIZED_RECORD_REQUIRED")
    selected, after = alternatives[0]
    before = {"formal": argument["signature"], "actual": argument["before"], "direct_prototype": True}
    callee = ast.nodes[ast.peel(children[0])]
    a, b = s.span(bare)
    start, _ = s.span(site)
    return LocalEdit((s.change(a, b, ast.nodes[selected].spelling),),
                     {"function": call["target"], "parameter": argument["parameter"],
                      "original": s.identity(original), "replacement": s.identity(selected)},
                     before, after, (("argument", a), ("callee", start)), s.span(site),
                     content={"parameter_index": 1, "callee_name": callee.spelling,
                              "actual_type": after["actual"]["canonical"],
                              "formal_type": after["formal"]["canonical"]})


SOURCE = (CursorKind.CALL_EXPR, "fixed_record_argument", propose)


if __name__ == "__main__":
    from .rule_cli import run_rule

    raise SystemExit(run_rule(RULE, SOURCE))
