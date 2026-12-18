"""Structured AST feature extraction on frozen legal C inputs."""
import hashlib
import json
from pathlib import Path

from .ast_extract import main_file_nodes, parse_translation_unit
from .llm_provider import DOUBLE
from .llm_semantics import loads_strict
from .reward_history import canonical

FIELDS = ("enum_array_bound", "enum_static_assert", "enum_case",
          "enum_initializer", "nested_switch", "same_scope_compatible_typedef")
SCHEMA_VERSION = "legal-c11-semantic-features-v1"


def project(path, runtime):
    """Capture source-bound semantic witnesses from the main-file AST."""
    from clang.cindex import CursorKind as K, Diagnostic

    path = Path(path).resolve()
    raw = path.read_bytes()
    tu = parse_translation_unit(path, runtime, source_bytes=raw)
    if any(d.severity >= Diagnostic.Error for d in tu.diagnostics):
        raise ValueError("frozen legal input failed AST parsing")
    graph = list(main_file_nodes(tu, path))
    witnesses = {}
    typedefs = {}
    for node, parent in graph:
        key = None
        detail = None
        if node.kind == K.DECL_REF_EXPR and node.referenced and node.referenced.kind == K.ENUM_CONSTANT_DECL:
            child = node
            for ancestor in ancestors(node, graph):
                if ancestor.kind == K.STATIC_ASSERT:
                    key = "enum_static_assert"
                    break
                if ancestor.kind == K.CASE_STMT:
                    if child == next(ancestor.get_children(), None):
                        key = "enum_case"
                    break
                if ancestor.kind == K.VAR_DECL:
                    # A reference inside a declarator bracket prior to the
                    # initializer belongs to the array bound.
                    depth = 0
                    has_initializer = False
                    for token in ancestor.get_tokens():
                        if token.extent.start.offset >= node.location.offset:
                            break
                        if token.spelling == "=" and depth == 0:
                            has_initializer = True
                        if not has_initializer:
                            depth += (token.spelling == "[") - (token.spelling == "]")
                    if depth > 0:
                        key = "enum_array_bound"
                    elif has_initializer:
                        key = "enum_initializer"
                    break
                child = ancestor
            detail = dict(declaration_offset=node.referenced.location.offset,
                          type=node.type.get_canonical().spelling)
        elif node.kind == K.SWITCH_STMT:
            outer = next((a for a in ancestors(node, graph) if a.kind == K.SWITCH_STMT), None)
            if outer is not None:
                key = "nested_switch"
                detail = dict(outer_offset=outer.extent.start.offset)
        elif node.kind == K.TYPEDEF_DECL:
            scope = next(a for a in ancestors(node, graph) if a.kind != K.DECL_STMT)
            identity = (scope.kind.name, scope.extent.start.offset, node.spelling)
            prior = typedefs.get(identity)
            normalized = node.underlying_typedef_type.get_canonical()
            if prior is not None and prior[0] == normalized:
                key = "same_scope_compatible_typedef"
                detail = dict(previous_offset=prior[1], type=normalized.spelling)
            typedefs[identity] = (normalized, node.location.offset)
        if key is not None:
            index = f"w{len(witnesses)}"
            witnesses[index] = dict(relation=key, ast_kind=node.kind.name,
                                    offset=node.location.offset, **detail)
    return dict(schema=SCHEMA_VERSION, source_sha256=hashlib.sha256(raw).hexdigest(),
                witnesses=witnesses)


def project_with_attributes(path, runtime):
    """Add independently inspectable scope identities for the bounded witnesses."""
    from clang.cindex import CursorKind as K

    path = Path(path).resolve()
    raw = path.read_bytes()
    payload = project(path, runtime)
    if hashlib.sha256(raw).hexdigest() != payload["source_sha256"]:
        raise ValueError("source changed while projecting attributes")
    tu = parse_translation_unit(path, runtime, source_bytes=raw)
    graph = list(main_file_nodes(tu, path))
    for witness in payload["witnesses"].values():
        binding = witness.get("declaration_offset", witness.get("previous_offset"))
        if binding is None:
            continue
        declaration = next((n for n, _ in graph if n.location.offset == binding and n.kind in
                            (K.ENUM_CONSTANT_DECL, K.TYPEDEF_DECL)), None)
        if declaration is None:
            continue
        scope = next((n for n in ancestors(declaration, graph)
                      if n.kind in (K.COMPOUND_STMT, K.TRANSLATION_UNIT)), None)
        if scope is not None:
            witness["scope"] = "file" if scope.kind == K.TRANSLATION_UNIT else f"block@{scope.extent.start.offset}"
    return payload


def ancestors(node, graph):
    while (parent := next((parent for cursor, parent in graph if cursor == node), None)) is not None:
        yield parent
        node = parent


class LegalFeatureContract:
    prompt_version = SCHEMA_VERSION
    prompt = ("Extract only the listed C11 features from the supplied main-file AST witnesses. "
              "For each field return its boolean value and a matching witness ID when true. "
              "For false or unknown use a null witness. Do not infer diagnostics, defects or rewards.")

    @staticmethod
    def output_schema():
        claim = dict(type="object", additionalProperties=False, required=["value", "witness"],
                     properties=dict(value={"type": ["boolean", "null"]},
                                     witness={"type": ["string", "null"]}))
        return dict(type="object", additionalProperties=False, required=list(FIELDS),
                    properties={field: claim for field in FIELDS})

    def identity(self):
        digest = lambda data: hashlib.sha256(data).hexdigest()
        return dict(prompt_version=self.prompt_version, prompt_sha256=digest(self.prompt.encode()),
                    output_schema_version=SCHEMA_VERSION,
                    output_schema_sha256=digest(canonical(self.output_schema())))

    def validate(self, text, payload):
        value = loads_strict(text)
        if not isinstance(value, dict) or set(value) != set(FIELDS):
            raise ValueError("invalid feature fields")
        witnesses = payload["witnesses"]
        present = {w["relation"] for w in witnesses.values()}
        for field, item in value.items():
            if not isinstance(item, dict) or set(item) != {"value", "witness"}:
                raise ValueError("invalid feature object")
            answer, witness = item["value"], item["witness"]
            if answer is not None and type(answer) is not bool:
                raise ValueError("feature must be boolean or null")
            if answer is True:
                if not isinstance(witness, str) or witnesses.get(witness, {}).get("relation") != field:
                    raise ValueError("feature lacks a matching witness")
            elif witness is not None or (answer is False and field in present):
                raise ValueError("invalid absent or unknown feature claim")
        return dict(status="MISSING" if any(v["value"] is None for v in value.values()) else "VALID",
                    value=value)


def features_vector(output):
    values = [output[name]["value"] for name in FIELDS]
    if any(type(value) is not bool for value in values):
        raise ValueError("complete feature vector required")
    return [float(value) for value in values]


class LegalFeatureMock:
    kind = DOUBLE
    contract = LegalFeatureContract()

    def identity(self):
        return dict(provider="legal-ast-witness-mock", model=SCHEMA_VERSION,
                    evidence_kind=self.kind, max_attempts=1)

    def generate(self, payload):
        by_relation = {w["relation"]: key for key, w in payload["witnesses"].items()}
        value = {f: dict(value=f in by_relation, witness=by_relation.get(f)) for f in FIELDS}
        return dict(status="RECEIVED", content=json.dumps(value), retryable=False)
