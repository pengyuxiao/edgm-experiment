"""Seed-bound C11 legal enrichment independent of the historical 00 recipes."""
from pathlib import Path
import re

from .legal_source_preservation import legal_ast, projected_nodes
from .native_array_analysis import K
from .source_edit import digest

INTEGER_TYPES = {"INT": "int", "UINT": "unsigned int", "LONG": "long", "ULONG": "unsigned long"}
IDENTIFIER = re.compile(r"[A-Za-z_]\w*\Z", re.ASCII)
IMPLEMENTATION = Path(__file__).resolve()


def select_object(ast):
    for i in ast.children[0]:
        node = ast.nodes[i]
        if node.kind != K.VAR_DECL or node.canonical != node or not node.is_definition():
            continue
        typ = node.type.get_canonical()
        if (typ.kind.name in INTEGER_TYPES and 0 < typ.get_size() <= 64
                and IDENTIFIER.fullmatch(node.spelling)
                and not node.spelling.startswith("_")
                and not ast.location(i)["macro"]):
            return i, INTEGER_TYPES[typ.kind.name]
    raise ValueError("NO_SUPPORTED_FILE_SCOPE_INTEGER_DEFINITION")


def append_c11_relations(source: Path, output: Path, runtime: Path, seed: int):
    """Stage only legal C11 structure; the caller runs dual compiler admission."""
    if source.resolve() == output.resolve():
        raise ValueError("SOURCE_AND_STAGING_PATH_MUST_DIFFER")
    before = legal_ast(source, runtime)
    target, scalar = select_object(before)
    ref = before.nodes[target].spelling
    token = digest(before.data + f"/{seed}".encode())[:16]
    prefix = f"edgm_c11_{token}"
    if prefix.encode() in before.data:
        raise ValueError("ENRICHMENT_NAMESPACE_ALREADY_USED")
    suffix = f'''
enum {prefix}_limits {{ {prefix}_extent = sizeof({ref}) }};
_Static_assert({prefix}_extent == sizeof({ref}), "bound object size");
typedef unsigned char {prefix}_frame[{prefix}_extent];
struct {prefix}_result {{ unsigned int code; }};
_Alignas(unsigned int) static unsigned char {prefix}_aligned;
static inline struct {prefix}_result {prefix}_classify(void) {{
    return (struct {prefix}_result){{.code = _Generic(({scalar}){ref}, {scalar}: 1u, default: 0u)}};
}}
'''.encode()
    staged = before.data + suffix
    output.write_bytes(staged)
    after = legal_ast(output, runtime)
    split = len(before.data)

    def remap(offset):
        return offset if offset < split else None

    old = list(projected_nodes(before, lambda offset: offset))
    if old != list(projected_nodes(after, remap)):
        raise ValueError("ORIGINAL_AST_TYPE_SCOPE_OR_BINDING_CHANGED")
    target_location = before.nodes[target].location.offset
    site = {node.spelling: i for i, node in enumerate(after.nodes) if node.location.offset >= split
            and node.kind.is_declaration() and node.spelling.startswith(prefix)}
    roles = ("extent", "frame", "result", "aligned", "classify", "limits")
    if set(site) != {f"{prefix}_{role}" for role in roles}:
        raise ValueError("C11_INTRODUCED_DECLARATIONS_UNPROVED")
    extent, frame, record, aligned, function, enumeration = (site[f"{prefix}_{r}"] for r in roles)
    if any(after.nodes[i].canonical != after.nodes[i] for i in site.values()):
        raise ValueError("C11_INTRODUCED_DECLARATION_REUSED")
    if after.parents[extent] != enumeration or any(after.parents[i] != 0 for i in (record, frame, function, aligned, enumeration)):
        raise ValueError("C11_SCOPE_OR_ENUM_BINDING_UNPROVED")

    def within(i, root):
        while i is not None:
            if i == root:
                return True
            i = after.parents[i]
        return False

    def single(kind):
        matches = [i for i, node in enumerate(after.nodes) if node.kind == kind and node.location.offset >= split]
        if len(matches) != 1:
            raise ValueError(f"C11_{kind.name}_UNPROVED")
        return matches[0]

    def references(root, declared):
        cursor = after.nodes[declared]
        return any(node.kind == K.DECL_REF_EXPR and node.referenced is not None
                   and node.referenced.canonical == cursor.canonical and within(i, root)
                   for i, node in enumerate(after.nodes))

    after_object, = [i for i in after.children[0] if after.nodes[i].kind == K.VAR_DECL
                     and after.nodes[i].location.offset == target_location]
    assertion, generic, literal, alignment = (single(kind) for kind in (
        K.STATIC_ASSERT, K.GENERIC_SELECTION_EXPR, K.COMPOUND_LITERAL_EXPR, K.ALIGNED_ATTR))
    generic_control = after.children[generic][0]
    bound = before.nodes[target].type.get_canonical().get_size()
    frame_type = after.nodes[frame].underlying_typedef_type.get_canonical()
    if not (
        references(extent, after_object) and references(assertion, after_object)
        and references(assertion, extent) and references(frame, extent)
        and references(generic_control, after_object)
        and after.nodes[generic_control].type.get_canonical().kind == before.nodes[target].type.get_canonical().kind
        and after.nodes[extent].enum_value == bound and frame_type.kind.name == "CONSTANTARRAY"
        and frame_type.element_count == bound and within(generic, literal) and within(literal, function)
        and after.nodes[literal].type.get_canonical().get_declaration().canonical == after.nodes[record]
        and after.parents[alignment] == aligned
    ):
        raise ValueError("C11_INTRODUCED_SEMANTIC_RELATIONS_UNPROVED")
    return {
        "source_sha256": before.source_sha256, "suffix_offset": split, "suffix_sha256": digest(suffix),
        "preserved_nodes": len(old), "bound_object": {"name": ref, "byte_offset": target_location,
                                                         "canonical_type": scalar, "size_bytes": bound},
        "introduced": {role: after.location(site[f"{prefix}_{role}"]) for role in roles},
        "relations": ["sizeof_object_enum_ice", "assertion_uses_enum_and_object",
                      "constant_array_typedef_uses_enum", "generic_control_uses_object",
                      "compound_literal_names_record", "alignment_binds_object"],
    }
