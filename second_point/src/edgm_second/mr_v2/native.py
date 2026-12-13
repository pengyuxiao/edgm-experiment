"""Source-bound, opt-in C11 conformance actions. No compiler or scheduler."""
from dataclasses import asdict, dataclass
from pathlib import Path
import re

from ..active_enrichment import apply_edits
from ..aggregate_analysis import AggregateQueries, K
from ..c11_type_queries import kind, qualifiers
from ..expression_queries import ExpressionQueries
from ..mr05_edit_validation import tokens
from ..source_edit import anchor, digest
from .base import compare_facts


class Unavailable(ValueError):
    """A local proof precondition is missing or outside the supported subset."""


def require(condition, reason):
    if not condition:
        raise Unavailable(reason)


def standalone_source(data):
    """Conservatively exclude preprocessing tokens before loading a private snapshot."""
    return data.isascii() and not re.search(rb"#|%:|\?\?|\\(?:\r\n|\n|\r)", data)


def runtime_include_source(data):
    """Recognize exactly one literal runtime include and no other PP syntax."""
    directive = rb'(?m)^\#[ \t]*include[ \t]+"csmith\.h"[ \t]*\r?$'
    neutral, count = re.subn(directive, b"", data)
    return count == 1 and standalone_source(neutral)


def require_source_admission(admission, runtime_header_sha256):
    standalone, has_runtime = admission
    require(standalone or (runtime_header_sha256 and has_runtime),
            "PREPROCESSING_OR_COORDINATE_SCOPE_UNPROVED")
    return standalone


@dataclass(frozen=True)
class LocalEdit:
    edits: tuple
    bindings: dict
    before: dict
    after: dict
    anchors: tuple
    expression: tuple
    before_records: object = None
    after_records: object = None
    content: dict | None = None


class Snapshot:
    def __init__(self, source, runtime, *, runtime_header_sha256=None, source_policy=None):
        data = Path(source).read_bytes()
        admission = (source_policy(data) if source_policy else
                     (standalone_source(data), runtime_include_source(data)))
        standalone = require_source_admission(admission, runtime_header_sha256)
        self.preprocessing = None
        self.aggregates = AggregateQueries(source, runtime)
        self.ast = self.aggregates.ast
        self.expressions = ExpressionQueries(self.aggregates)
        self.data = self.ast.data
        self.path = str(self.ast.path)
        self.runtime = runtime
        require(self.data == data, "SOURCE_CHANGED_DURING_ANALYSIS")
        require(self.aggregates.queries.graph["status"] == "OK", "LEGAL_AST_REQUIRED")
        if not standalone:
            self.preprocessing = self.include_evidence(runtime_header_sha256)

    def site_matches(self, node_kind, offset):
        return [i for i, node in enumerate(self.ast.nodes)
                if node.kind == node_kind and node.location.offset == offset]

    def include_evidence(self, header_sha256):
        """Record the actual header graph read by this public AST snapshot."""
        expected = (Path(self.runtime) / "csmith.h").resolve()
        dependencies = list(self.ast.tu.get_includes())
        main = {Path(x.include.name).resolve() for x in dependencies if x.depth == 1}
        require(main == {expected}, "RUNTIME_INCLUDE_RESOLUTION_MISMATCH")
        files = {str(path): digest(path.read_bytes()) for path in
                 {Path(x.include.name).resolve() for x in dependencies}}
        require(files[str(expected)] == header_sha256, "RUNTIME_HEADER_IDENTITY_MISMATCH")
        return {"version": "runtime-include-v1", "runtime_header_sha256": header_sha256,
                "dependencies": files, "scope": "LIBCLANG_READ_SET_MAIN_FILE_EDITS_ONLY"}

    def span(self, i):
        node = self.ast.nodes[i]
        site = self.ast.location(i)
        a, b = site["range"]
        files = (node.location.file, node.extent.start.file, node.extent.end.file)
        require(not site["macro"] and all(file is not None and file.name == self.path for file in files)
                and 0 <= a < b <= len(self.data),
                "MAIN_FILE_PHYSICAL_RANGE_REQUIRED")
        return a, b

    def lexical(self, i):
        self.span(i)
        return tokens(self.ast.nodes[i], self.path)

    def text(self, i):
        return self.data[slice(*self.span(i))].decode("ascii")

    def change(self, start, end, replacement):
        require(0 <= start < end <= len(self.data), "INVALID_EDIT_RANGE")
        return {"start": start, "end": end, "before": self.data[start:end].decode("ascii"),
                "after": replacement}

    def identity(self, i):
        self.span(i)
        ident = self.ast.binding(self.ast.nodes[i])
        require(ident["canonical_node"] is not None and ident["file"] == self.path,
                "DECLARATION_IDENTITY_UNPROVED")
        return ident

    def reference(self, i, declaration_kind):
        bare = self.ast.peel(i)
        self.span(bare)
        target = self.ast.nodes[bare].referenced
        require(target is not None and target.kind == declaration_kind, "REFERENCE_IDENTITY_UNPROVED")
        idx = self.ast.index.get(target.canonical)
        require(idx is not None, "REFERENCE_NOT_IN_MAIN_FILE")
        return idx

    def refs(self, decl, kinds):
        target = self.ast.nodes[decl].canonical
        return [i for i, n in enumerate(self.ast.nodes)
                if n.kind in kinds and n.referenced is not None and n.referenced.canonical == target]

    def block_var(self, i):
        ast = self.ast
        stmt = ast.parents[i]
        require(stmt is not None and ast.nodes[stmt].kind == K.DECL_STMT
                and ast.children[stmt] == [i], "SHARED_OR_NONLOCAL_DECLARATION")
        block = ast.parents[stmt]
        require(block is not None and ast.nodes[block].kind == K.COMPOUND_STMT,
                "DECLARATION_BLOCK_UNPROVED")
        return block

    def children(self, i, node_kind):
        return [j for j in self.ast.children[i] if self.ast.nodes[j].kind == node_kind]

    def unqualified(self, i, name):
        facts = self.ast.fact(self.ast.nodes[i].type)
        return kind(facts) == name and not qualifiers(facts["levels"][0])


def offset_after(edits, offset):
    """Map a predeclared boundary; an interior point has no identity."""
    shift = 0
    for size in sorted(edits, key=lambda e: e["start"]):
        a, b = size["start"], size["end"]
        if offset < a or offset == a:
            return offset + shift
        if a < offset < b:
            raise Unavailable("ANCHOR_OVERLAPS_EDIT_INTERIOR")
        shift += len(size["after"].encode()) - (b - a)
    return offset + shift


def qualify(rule, snapshot, local, output):
    proof = compare_facts(rule, local.before, local.after,
                          control_records=local.before_records, variant_records=local.after_records)
    diagnostic_unknown = (rule.rule_id == "V2-10" and proof.control.status == "ALLOWED"
                          and proof.variant.status == "UNKNOWN")
    require(proof.status == "PROVED_LOCAL" or diagnostic_unknown,
            f"LOCAL_PAIR_{proof.status}:{proof.variant.reason}")
    variant, source_map = apply_edits(snapshot.data, list(local.edits))
    a, b = [offset_after(local.edits, p) for p in local.expression]
    anchors = [dict(anchor(output, variant, offset_after(local.edits, p), a, b, rule.rule_id),
                    role=role) for role, p in local.anchors]
    require(bool(anchors) and all(a <= item["offset"] < b for item in anchors), "EMPTY_OR_OUTSIDE_ANCHOR")
    view = {"category": rule.category, "targets": [{
        "target_id": f"{rule.rule_id}:0", "category": rule.category, "clause": rule.clause,
        "expression": {"start_offset": a, "end_offset": b}, "anchors": anchors,
    }]}
    if diagnostic_unknown:
        view = {"category": None, "targets": [], "semantic_locations": anchors}
    return variant, {"edits": list(local.edits), "mapping": source_map, "bindings": local.bindings,
                     "before": local.before, "after": local.after, "local": asdict(proof), "view": view,
                     "content_facts": local.content or {}}
