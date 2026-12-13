"""Verify insertion-only diversification against canonical AST bindings."""
from bisect import bisect_right
from collections import Counter
from functools import lru_cache
import random
import runpy

from clang.cindex import Diagnostic

from .environment import EDGM
from .native_array_analysis import ArrayAnalysis, K
from .source_edit import digest

IMPLEMENTATION = EDGM / "src/edgm/mutators/diversify_syntax.py"


@lru_cache(maxsize=1)
def first_point_tools(identity):
    """Load existing planning functions for independent replay, with no writes."""
    if digest(IMPLEMENTATION.read_bytes()) != identity:
        raise ValueError("DIVERSIFIER_IDENTITY_CHANGED")
    return runpy.run_path(str(IMPLEMENTATION))


def insertion_mapping(original, diversified, seed, implementation_hash):
    if b"\r" in original:
        raise ValueError("DIVERSIFIER_TEXT_NORMALIZATION_UNPROVED")
    text = original.decode("utf-8")
    tools = first_point_tools(implementation_hash)
    integers, pointers = tools["_collect_global_names"](text)
    insertions = tools["_force_all_inserts"](
        text, random.Random(seed), tools["DiversifyConfig"](force_all=True),
        integers, pointers, tools["_find_function_spans"](text))
    predicted = tools["_insert_many"](text, insertions).encode()
    if predicted != diversified:
        raise ValueError("DIVERSIFIER_INSERTION_REPLAY_MISMATCH")

    # The original writer prepends at each offset, including equal offsets.
    groups = {}
    for offset, addition in insertions:
        groups.setdefault(len(text[:offset].encode()), []).insert(0, addition.encode())
    originals, additions, old, new = [], [], 0, 0
    for offset, pieces in sorted(groups.items()):
        if offset > old:
            originals.append((new, new + offset - old, old))
        new += offset - old
        length = sum(map(len, pieces))
        additions.append({"start": new, "end": new + length, "source_offset": offset,
                          "sha256": digest(b"".join(pieces))})
        old, new = offset, new + length
    if old < len(original):
        originals.append((new, new + len(original) - old, old))
    starts = [segment[0] for segment in originals]

    def original_offset(offset):
        index = bisect_right(starts, offset) - 1
        if index < 0:
            return None
        start, stop, previous = originals[index]
        return previous + offset - start if offset < stop else None

    return original_offset, additions


def coordinate(location, main, remap):
    if not location.file:
        return None
    name = location.file.name
    if name != str(main):
        return name, location.offset
    return "<main-file>", remap(location.offset)


def projected_nodes(ast, remap):
    """Preserve physical declaration, lexical context, and written uses."""
    for i, node in enumerate(ast.nodes[1:], 1):
        offset = remap(node.location.offset)
        if offset is None:
            continue
        target = node.referenced
        binding = None if target is None else (
            target.kind.name, coordinate(target.location, ast.path, remap),
            coordinate(target.canonical.location, ast.path, remap),
        )
        parent = ast.parents[i]
        context = None if parent in {None, 0} else (
            ast.nodes[parent].kind.name, remap(ast.nodes[parent].location.offset))
        typ = node.type.get_canonical()
        # Libclang's display name of anonymous types embeds a physical file/line.
        # Check their declaration identity via source mapping instead.
        spelling = typ.spelling
        if " at " in spelling and ("unnamed" in spelling or "anonymous" in spelling):
            spelling = None
        tag = typ.get_declaration()
        declared_type = coordinate(tag.canonical.location, ast.path, remap) if not tag.kind.is_invalid() else None
        yield node.kind.name, offset, node.spelling, typ.kind.name, spelling, declared_type, context, binding


def legal_ast(path, runtime):
    ast = ArrayAnalysis(path, runtime)
    if any(d["severity"] >= Diagnostic.Error for d in ast.diagnostics):
        raise ValueError(f"LEGAL_AST_REQUIRED:{path.name}:{ast.diagnostics}")
    return ast


def validate_diversification(source, candidate, runtime, seed, implementation_hash):
    before, after = (legal_ast(path, runtime) for path in (source, candidate))
    remap, insertions = insertion_mapping(before.data, after.data, seed, implementation_hash)
    old = list(projected_nodes(before, lambda offset: offset))
    if old != list(projected_nodes(after, remap)):
        raise ValueError("ORIGINAL_AST_TYPE_SCOPE_OR_BINDING_CHANGED")

    relations = Counter()
    for i, node in enumerate(after.nodes[1:], 1):
        if remap(node.location.offset) is not None:
            continue
        target = node.referenced
        if node.kind.is_declaration():
            canonical = coordinate(node.canonical.location, after.path, remap)
            if canonical and (canonical[0] != "<main-file>" or canonical[1] is not None
                              or node.canonical.location.offset != node.location.offset):
                raise ValueError("INTRODUCED_DECLARATION_REUSES_EXISTING_IDENTITY")
        if (node.kind == K.TYPE_REF and target and target.kind == K.TYPEDEF_DECL
                and after.parents[i] is not None and after.nodes[after.parents[i]].kind == K.TYPEDEF_DECL
                and target.location.file.name == str(after.path) and remap(target.location.offset) is None):
            relations["typedef_chain_edges"] += 1
        if node.kind == K.DECL_REF_EXPR and target and target.kind == K.ENUM_CONSTANT_DECL:
            relations["enumerator_references"] += 1
        if node.kind == K.SWITCH_STMT and after.children[i]:
            control = after.nodes[after.peel(after.children[i][0])].referenced
            if control and control.kind == K.VAR_DECL and control.location.file.name == str(after.path):
                if remap(control.location.offset) is None:
                    relations["switch_control_bindings"] += 1
    minimum = {"typedef_chain_edges": 4, "enumerator_references": 1, "switch_control_bindings": 1}
    if any(relations[key] < count for key, count in minimum.items()):
        raise ValueError("INTRODUCED_RELATION_PROOF_INCOMPLETE")
    return {"preserved_nodes": len(old), "introduced_relations": dict(relations), "insertions": insertions}
