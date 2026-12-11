"""Append an isolated legal relation derived from a CsmithEdge source fact."""
from dataclasses import dataclass
from pathlib import Path
import re

from ..aggregate_analysis import K
from ..ast_extract import main_file_nodes, parse_translation_unit
from ..source_edit import digest
from .native import require, runtime_include_source

SCHEMA = "mr-v2-legal-augmentation-v1"
SCOPE = frozenset({"V2-06", "V2-07", "V2-08"})


@dataclass(frozen=True)
class Augmentation:
    data: bytes
    evidence: dict


def augment(rule, source, runtime, expected_sha):
    """Construct P0 only. Compiler admission and V2 planning are subsequent steps."""
    require(rule in SCOPE, "NO_LEGAL_AUGMENTATION_FOR_RULE")
    source = Path(source).resolve()
    data = source.read_bytes()
    require(digest(data) == expected_sha and runtime_include_source(data), "BASE_SOURCE_UNPROVED")
    ast = parse_translation_unit(source, runtime, source_bytes=data)
    require(not any(d.severity >= 3 for d in ast.diagnostics), "BASE_AST_INVALID")
    allowed = {"V2-06": {"UINT"}, "V2-07": {"INT", "UINT", "LONG"},
               "V2-08": {"INT", "UINT", "LONG"}}[rule]
    chosen = next((node for node, parent in main_file_nodes(ast, source)
                   if parent is not None and parent.kind == K.TRANSLATION_UNIT and node.kind == K.VAR_DECL
                   and node.type.get_canonical().kind.name in allowed and node.get_usr()), None)
    require(chosen is not None, "NO_MAIN_FILE_SCALAR_FACT")
    tag = chosen.type.get_canonical().kind.name
    spelling = {"INT": "int", "UINT": "unsigned int", "LONG": "long"}[tag]
    require(tag != "LONG" or chosen.type.get_size() >= 4, "SCALAR_REPRESENTATION_UNPROVED")
    stem = f"edgm_aug_{rule[-2:]}_{expected_sha[:12]}"
    require(not re.search(rb"\b" + stem.encode() + rb"\w*\b", data), "AUGMENTATION_NAME_COLLISION")
    # Width one and value one are legal for the supported unsigned type.
    # The initializer value for the ICE case is derived from the seed's observed
    # object size only when representable in int, never by evaluating the seed.
    size = chosen.type.get_size()
    require(1 <= size <= 16, "SCALAR_SIZE_OUTSIDE_SUBSET")
    if rule == "V2-06":
        snippet = (f"static int {stem}(void){{ struct {stem}_type {{ {spelling} member; }}; "
                   f"struct {stem}_type obj={{1}}; return sizeof(obj.member); }}\n")
        token = b"sizeof"
    elif rule == "V2-07":
        snippet = f'enum {{ {stem}={size} }};\n_Static_assert({stem}, "seed scalar width");\n'
        token = b"_Static_assert"
    else:
        snippet = f"static int {stem}(void){{return _Generic(({spelling})0, {spelling}:{size});}}\n"
        token = b"_Generic"
    suffix = b"\n\n" + snippet.encode("ascii")
    result = data + suffix
    return Augmentation(result, {"schema": SCHEMA, "origin": "STRUCTURE_AUGMENTED", "rule_id": rule,
                                 "source": str(source), "source_sha256": expected_sha,
                                 "p0_sha256": digest(result), "append_range": [len(data), len(result)],
                                 "new_relation_offset": len(data) + suffix.index(token),
                                 "seed_fact": {"canonical_usr": chosen.canonical.get_usr(),
                                               "offset": chosen.location.offset, "kind": tag, "size": size},
                                 "proof_boundary": "Source scalar fact selects structure; appended helper is isolated",
                                 "legal_admission": "PENDING_DUAL_COMPILER_VALIDATION"})


def augment_bound_assertion(source, runtime, expected_sha):
    """Append an assertion whose ICE actually refers to a seed declaration."""
    source = Path(source).resolve()
    data = source.read_bytes()
    require(digest(data) == expected_sha and runtime_include_source(data), "BASE_SOURCE_UNPROVED")
    ast = parse_translation_unit(source, runtime, source_bytes=data)
    require(not any(d.severity >= 3 for d in ast.diagnostics), "BASE_AST_INVALID")
    nodes = list(main_file_nodes(ast, source))
    references = {}
    for node, _ in nodes:
        if node.kind == K.DECL_REF_EXPR and node.referenced is not None:
            target = node.referenced.canonical
            if target.kind == K.VAR_DECL and target.get_usr():
                references.setdefault(target.get_usr(), []).append(node.location.offset)
    candidate = next((node for node, parent in nodes
                      if parent is not None and parent.kind == K.TRANSLATION_UNIT
                      and node.kind == K.VAR_DECL and node.canonical == node
                      and node.storage_class.name == "STATIC" and not node.spelling.startswith("_")
                      and node.get_usr() in references
                      and node.type.get_canonical().kind.name in {"INT", "UINT", "LONG"}
                      and 1 <= node.type.get_size() <= 16
                      and re.fullmatch(r"[a-zA-Z_]\w*", node.spelling, re.ASCII)), None)
    require(candidate is not None, "NO_BOUND_FILE_SCOPE_SCALAR")
    identifier = f"edgm_bound_ice_{expected_sha[:12]}"
    require(not re.search(rb"\b" + identifier.encode() + rb"\b", data), "AUGMENTATION_NAME_COLLISION")
    suffix = (f'\n\nenum {{ {identifier} = sizeof({candidate.spelling}) }};\n'
              f'_Static_assert({identifier}, "existing scalar size");\n').encode("ascii")
    repaired = data + suffix
    return Augmentation(repaired, {"schema": "mr-v2-seed-bound-augmentation-v1",
                                   "origin": "SEED_BOUND_AUGMENTATION", "rule_id": "V2-07",
                                   "source": str(source), "source_sha256": expected_sha,
                                   "p0_sha256": digest(repaired), "append_range": [len(data), len(repaired)],
                                   "new_relation_offset": len(data) + suffix.index(b"_Static_assert"),
                                   "source_declaration": {"name": candidate.spelling,
                                                          "offset": candidate.location.offset,
                                                          "usr": candidate.get_usr(),
                                                          "kind": candidate.type.get_canonical().kind.name,
                                                          "size": candidate.type.get_size(),
                                                          "prior_reference_offsets": references[candidate.get_usr()]}})
