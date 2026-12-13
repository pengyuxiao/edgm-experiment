"""Staging helpers for fixed MR test controls, separate from 00 diversification."""
from edgm_second.legal_source_preservation import legal_ast, projected_nodes
from edgm_second.mr_v3.source_analysis import source_policy
from edgm_second.source_edit import digest


def seed_prefix_facts(path, runtime, limit, *, fragment_start=None):
    ast = legal_ast(path, runtime)
    if fragment_start is not None:
        for node in ast.nodes[1:]:
            if node.location.offset < fragment_start or node.referenced is None:
                continue
            canonical = node.referenced.canonical.location
            if canonical.file and canonical.file.name == str(ast.path) and canonical.offset < limit:
                raise ValueError("RELATION_CONTROL_BINDS_TO_SEED_PREFIX")
    return list(projected_nodes(ast, lambda offset: offset if offset < limit else None))


def stage_relation_control(source, output, fragment, runtime, *, prefix_facts=None):
    """Append one fixed, directive-free legal control to a private C11 P0 staging file."""
    original = source.read_bytes()
    if not source_policy(fragment)[0]:
        raise ValueError("RELATION_CONTROL_MUST_BE_DIRECTIVE_FREE")
    if prefix_facts is None:
        prefix_facts = seed_prefix_facts(source, runtime, len(original))
    separator = b"\n\n"
    data = original + separator + fragment
    with output.open("xb") as stream:
        stream.write(data)
    try:
        replayed = seed_prefix_facts(output, runtime, len(original), fragment_start=len(original) + len(separator))
        if source.read_bytes() != original or output.read_bytes() != data or replayed != prefix_facts:
            raise ValueError("LEGAL_SEED_PREFIX_OR_BINDINGS_CHANGED")
    except Exception:
        # This function owns the newly created staging file.
        output.unlink()
        raise
    return {"kind": "fixed_legal_relation_control", "base_sha256": digest(original),
            "fragment_sha256": digest(fragment), "P0_sha256": digest(data),
            "fragment_start": len(original) + len(separator), "prefix_facts_checked": len(replayed),
            "legality": "AST_VALID_ADMISSION_PENDING"}
