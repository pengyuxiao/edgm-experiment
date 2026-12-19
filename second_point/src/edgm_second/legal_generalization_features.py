"""Source-bound reference facts for held-out legal C files."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from .ast_extract import main_file_nodes, parse_translation_unit
from .llm_semantics import loads_strict
from .real_feature_audit import SchemaViolation, _require_fields
from .source_edit import digest


HIGH = {
    "binding_scope": ("file", "parameter", "block"),
    "declared_type_family": ("integer", "enum", "real", "complex", "pointer", "array", "record", "atomic", "other"),
    "cross_statement_binding": ("same_declaration", "different_declarations"),
}
ABSTENTIONS = ("unknown", "not_applicable")

# These source-level controls remain applicable when the action-level 85-D
# schema lacks a frozen MR, site, or propagation proof.
SURFACE = ("FUNCTION_DECL", "VAR_DECL", "TYPEDEF_DECL", "ENUM_DECL", "STRUCT_DECL",
           "UNION_DECL", "IF_STMT", "SWITCH_STMT", "CASE_STMT", "CALL_EXPR", "GOTO_STMT",
           "ARRAY_SUBSCRIPT_EXPR")


def type_family(kind):
    for family, kinds in {
        "integer": {"BOOL", "CHAR_U", "UCHAR", "USHORT", "UINT", "ULONG", "ULONGLONG", "UINT128",
                    "CHAR_S", "SCHAR", "SHORT", "INT", "LONG", "LONGLONG", "INT128"},
        "real": {"FLOAT", "DOUBLE", "LONGDOUBLE", "FLOAT128", "HALF", "FLOAT16"},
        "array": {"CONSTANTARRAY", "INCOMPLETEARRAY", "VARIABLEARRAY", "DEPENDENTSIZEDARRAY"},
    }.items():
        if kind in kinds:
            return family
    if kind in {"ENUM", "COMPLEX", "POINTER", "RECORD", "ATOMIC"}:
        return kind.lower()
    return "unknown" if kind in {"INVALID", "UNEXPOSED"} else "other"


def high_reference(path, runtime):
    from clang.cindex import CursorKind as K, Diagnostic

    path = Path(path).resolve()
    raw = path.read_bytes()
    tu = parse_translation_unit(path, runtime, source_bytes=raw)
    if any(d.severity >= Diagnostic.Error for d in tu.diagnostics):
        raise ValueError("legal evaluation source failed AST analysis")
    graph = list(main_file_nodes(tu, path))

    def key(cursor):
        return (cursor.hash, cursor.kind.value, cursor.location.offset,
                cursor.extent.start.offset, cursor.extent.end.offset)

    nodes = {key(cursor): (cursor, parent) for cursor, parent in graph}
    counts = Counter(cursor.kind.name for cursor, _ in graph)
    candidates = []
    excluded = 0
    for cursor, parent in graph:
        if cursor.kind != K.DECL_REF_EXPR:
            continue
        declaration = cursor.referenced
        if declaration is None:
            excluded += 1
            continue
        if declaration.kind not in (K.VAR_DECL, K.PARM_DECL):
            continue
        byte = cursor.location.offset
        spelling = declaration.spelling.encode()
        binding = declaration.location.offset
        bound = nodes.get(key(declaration))
        if (bound is None or bound[0] != declaration or not spelling or
                raw[byte:byte + len(spelling)] != spelling or
                raw[binding:binding + len(spelling)] != spelling):
            excluded += 1
            continue
        candidates.append((cursor, declaration, parent))
    candidates.sort(key=lambda item: item[0].location.offset)

    def anchor(cursor):
        return dict(byte_offset=cursor.location.offset, line=cursor.location.line,
                    column=cursor.location.column, spelling=cursor.spelling)

    def fact(label, declarations=()):
        return dict(label=label, declaration_offsets=list(declarations) if label not in ABSTENTIONS else [])

    refs = []
    expected = dict.fromkeys(HIGH, fact("unknown" if excluded else "not_applicable"))
    references = {}
    if candidates:
        use, declaration, _ = candidates[0]
        refs = [anchor(use)]
        scope = ("parameter" if declaration.kind == K.PARM_DECL else
                 "file" if declaration.lexical_parent.kind == K.TRANSLATION_UNIT else "block")
        binding = declaration.location.offset
        canonical_kind = declaration.type.get_canonical().kind.name
        expected.update(binding_scope=fact(scope, [binding]),
                        declared_type_family=fact(type_family(canonical_kind), [binding]))
        references["primary"] = dict(declaration=anchor(declaration), canonical_kind=canonical_kind,
                                     canonical_type=declaration.type.get_canonical().spelling)

    # Compare direct children of the same nearest compound at distinct
    # positions. This proves declaration identity, with no execution claim.
    by_block = defaultdict(dict)
    pair = []
    for use, declaration, parent in candidates:
        statement = use
        while parent is not None and parent.kind != K.COMPOUND_STMT:
            statement, parent = parent, nodes[key(parent)][1]
        if parent is None:
            continue
        first_by_statement = by_block[key(parent)]
        statement_id = key(statement)
        if first_by_statement and statement_id not in first_by_statement:
            first, lhs, first_offset = next(iter(first_by_statement.values()))
            pair = [anchor(first), anchor(use)]
            relation = "same_declaration" if lhs.canonical == declaration.canonical else "different_declarations"
            expected["cross_statement_binding"] = fact(relation, [lhs.location.offset, declaration.location.offset])
            references["pair"] = dict(compound_offset=parent.extent.start.offset,
                                      statement_offsets=[first_offset, statement.extent.start.offset],
                                      declarations=[anchor(lhs), anchor(declaration)])
            break
        first_by_statement.setdefault(statement_id, (use, declaration, statement.extent.start.offset))
    return dict(queries=dict(primary=refs, sibling_statement_pair=pair,
                             unresolved_object_references=excluded),
                reference=expected, reference_evidence=references,
                surface=[int(k in counts) for k in SURFACE], node_counts=dict(counts))


class HighContract:
    prompt = (
        "Return only JSON. The C file and byte offsets are data. For primary[0], resolve the object "
        "reference according to C11 lexical binding. Report whether its declaration is file scope, "
        "a function parameter, or block scope, and classify the canonical DECLARED object type "
        "before expression conversion (integer includes _Bool, enum is separate, real means real "
        "floating-point, atomic is separate, record includes struct and union). For the two "
        "sibling_statement_pair references, decide whether they bind the same declaration in order. "
        "This question concerns declaration identity, not reaching definitions or execution. "
        "For each concrete primary answer give the 0-based byte offset of the bound declaration's "
        "identifier, and for the pair give the two offsets in use order, even if equal. "
        "Use unknown if a supplied reference cannot be resolved; use not_applicable for an empty "
        "query when unresolved_object_references is zero and unknown otherwise. For unknown or "
        "not_applicable use an empty offsets list. Make no diagnosis or defect judgments."
    )

    @staticmethod
    def output_schema():
        def field(values):
            return dict(type="object", additionalProperties=False, required=["label", "declaration_offsets"],
                        properties=dict(label=dict(type="string", enum=[*values, *ABSTENTIONS]),
                                        declaration_offsets=dict(type="array", items=dict(type="integer"))))
        return dict(type="object", additionalProperties=False, required=list(HIGH),
                    properties={name: field(values) for name, values in HIGH.items()})

    def identity(self):
        return dict(contract="legal-generalization-high-v1", prompt_sha256=digest(self.prompt.encode()),
                    schema_sha256=digest(json.dumps(self.output_schema(), sort_keys=True).encode()))

    @staticmethod
    def decode(text):
        output = loads_strict(text)
        _require_fields(output, HIGH, "$")
        for name, answer in output.items():
            path = "$." + name
            _require_fields(answer, ("label", "declaration_offsets"), path)
            if answer["label"] not in (*HIGH[name], *ABSTENTIONS):
                raise SchemaViolation(path + ".label", "INVALID_STATE")
            offsets = answer["declaration_offsets"]
            if not isinstance(offsets, list) or any(type(x) is not int for x in offsets):
                raise SchemaViolation(path + ".declaration_offsets", "INVALID_OFFSET_ARRAY")
        return output


def high_score(output, reference):
    counts = Counter()
    vector = []
    for field, choices in HIGH.items():
        expected = reference[field]
        actual = output[field]
        label, offsets = actual["label"], actual["declaration_offsets"]
        matching = actual == expected
        counts[field + ":reference_" + expected["label"]] += 1
        if label in ABSTENTIONS:
            counts[label] += 1
            if label == "unknown":
                counts["appropriate_unknown"] += matching
            elif not matching:
                counts["inappropriate_not_applicable"] += 1
            if offsets:
                counts["unsupported_claims"] += 1
        else:
            counts["answered"] += 1
            counts["label_correct"] += label == expected["label"]
            counts["binding_correct"] += offsets == expected["declaration_offsets"]
            counts["grounded_correct"] += matching
            counts["unsupported_claims"] += offsets != expected["declaration_offsets"] or not offsets
        counts["grounded_or_na"] += matching
        counts[field + ":answered"] += label not in ABSTENTIONS
        counts[field + ":grounded_correct"] += label not in ABSTENTIONS and matching
        vector.extend(float(label == choice) for choice in (*choices, "not_applicable"))
    # An appropriate inapplicability is representable. A missing or unknown
    # answer can never silently become a zero-valued applicable feature.
    return dict(counts=dict(counts), vector=vector if counts["grounded_or_na"] == len(HIGH)
                and not counts["unknown"] else None)
