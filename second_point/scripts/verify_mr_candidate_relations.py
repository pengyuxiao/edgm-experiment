"""Legal C11 teaching fixtures for three specification-only candidates."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_mr_v2_native_eligibility import RUNTIME
from validate_mr_v2_method import save

from edgm_second.c11_type_queries import array_bounds, compatibility
from edgm_second.native_array_analysis import ArrayAnalysis, K
from edgm_second.source_edit import digest

FIXTURES = {
    "V2-11": "extern int samples[3];\nextern int samples[3];\nint read(void) { return samples[1]; }\n",
    "V2-14": ("int f(int x) { switch (x) { case 1: return 1; case 2: return 2; default: return 0; }}\n"
              "int g(int x) { switch (x) { case 1: return 3; default: return 0; }}\n"),
    "V2-22": "extern _Thread_local int counter;\n_Thread_local int counter;\nint read(void) { return counter; }\n",
}


def declaration_pair(ast):
    nodes = [node for node in ast.nodes if node.kind == K.VAR_DECL]
    left, right = nodes
    use, = [node for node in ast.nodes if node.kind == K.DECL_REF_EXPR]
    if (left.canonical != right.canonical or use.referenced.canonical != left.canonical
            or left.linkage.name != "EXTERNAL" or right.linkage.name != "EXTERNAL"):
        raise ValueError("DECLARATION_PAIR_UNBOUND")
    return left, right, {"declarations": [n.location.offset for n in nodes],
                         "reference": use.location.offset, "canonical_usr": left.canonical.get_usr()}


def arrays(ast):
    left, right, binding = declaration_pair(ast)
    old, same = ast.fact(left.type), ast.fact(right.type)
    abstract = {**same, "levels": [dict(level) for level in same["levels"]]}
    abstract["levels"][0]["bound"] = 4
    controls = [compatibility(old, same), compatibility(old, abstract)]
    if [v.status for v in controls] != ["COMPATIBLE", "INCOMPATIBLE"]:
        raise ValueError("ARRAY_REDECLARATION_RULE_DRIFT")
    return {**binding, "legal_bounds": [array_bounds(fact) for fact in (old, same)],
            "decisions": [{"status": v.status, "reason": v.reason} for v in controls],
            "descriptor_only_change": "second complete constant bound 3 to 4"}


def switches(ast):
    groups = {}
    for i, node in enumerate(ast.nodes):
        if node.kind != K.CASE_STMT:
            continue
        scope = ast.parents[i]
        while scope is not None and ast.nodes[scope].kind != K.SWITCH_STMT:
            scope = ast.parents[scope]
        if scope is None:
            raise ValueError("CASE_WITHOUT_SWITCH")
        expression = ast.nodes[ast.children[i][0]]
        value = [t.spelling for t in expression.get_tokens()]
        control = ast.nodes[ast.children[scope][0]]
        if expression.kind != K.INTEGER_LITERAL or len(value) != 1 or not value[0].isdecimal()                 or control.type.get_canonical().kind.name != "INT":
            raise ValueError("CASE_CONVERSION_UNPROVED")
        groups.setdefault(ast.nodes[scope].location.offset, []).append(
            {"offset": node.location.offset, "label_value_converted_to_int": int(value[0])})
    values = [[entry["label_value_converted_to_int"] for entry in cases] for cases in groups.values()]
    if values != [[1, 2], [1]] or not all(len(set(v)) == len(v) for v in values):
        raise ValueError("CASE_GROUP_DRIFT")
    hypothetical = [values[0][0], values[0][0]]
    return {"switch_groups": groups, "same_value_across_distinct_switches": True,
            "descriptor_only_case_values": hypothetical,
            "same_switch_collision": len(set(hypothetical)) != len(hypothetical)}


def thread_storage(ast):
    left, right, binding = declaration_pair(ast)
    explicit = ["_Thread_local" in [t.spelling for t in n.get_tokens()] for n in (left, right)]
    if explicit != [True, True] or any(n.tls_kind.name == "NONE" for n in (left, right)):
        raise ValueError("THREAD_STORAGE_DECLARATION_DRIFT")
    abstract = [explicit[0], False]
    return {**binding, "written_specifiers": explicit,
            "descriptor_only_specifiers": abstract,
            "constraint_satisfied": all(explicit),
            "descriptor_constraint_satisfied": not any(abstract) or all(abstract)}


def main():
    verified = []
    with TemporaryDirectory() as directory:
        for mr, check, clause in (
            ("V2-11", arrays, "6.7p4;6.2.7p2;6.7.6.2p6"),
            ("V2-14", switches, "6.8.4.2p3,p5"),
            ("V2-22", thread_storage, "6.7.1p3"),
        ):
            source = Path(directory) / f"{mr}.c"
            source.write_text(FIXTURES[mr], encoding="ascii")
            ast = ArrayAnalysis(source, RUNTIME)
            if any(d["severity"] >= 3 for d in ast.diagnostics):
                raise ValueError("TEACHING_LEGAL_AST_INVALID")
            result = check(ast)
            verified.append({"mr": mr, "clause": clause, "source": FIXTURES[mr],
                             "sha256": digest(ast.data), "ast_facts": result,
                             "scope": "LEGAL_TEACHING_SOURCE_AND_ABSTRACT_COUNTERFACTUAL"})
    return {"rows": verified, "new_compiler_invocations": 0, "new_p1_sources": 0,
            "end_to_end_strategy_implementations_added": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, main())
