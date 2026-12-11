"""Versioned transport of proved context, excluding outcomes and LLM truth."""
from math import isfinite

from .integration import VERSION, canonical
from ..source_edit import digest

SCHEMA = "c11-mr-v2-decision-context-v1"


def type_shape(facts):
    """Render source-independent type and rule features, omitting AST identities."""
    if isinstance(facts, list):
        return [type_shape(item) for item in facts]
    if isinstance(facts, dict):
        if "levels" in facts:
            keys = ("kind", "bound", "const", "volatile", "restrict")
            return [{key: level[key] for key in keys if key in level} for level in facts["levels"]]
        return {key: type_shape(value) for key, value in facts.items()}
    return facts


def context_packet(plan):
    if plan.get("schema") != VERSION or plan.get("status") != "QUALIFIED_BOUNDED_CONFORMANCE":
        raise ValueError("QUALIFIED_CONFORMANCE_PLAN_REQUIRED")
    action = plan["action"]
    facts = {"bindings": plan["bindings"], "types_before": plan["before"],
             "types_after": plan["after"], "target_count": len(plan["view"]["targets"])}
    structure = {"rule": action["rule_id"], "role": action["role"],
                 "before": type_shape(plan["before"]), "after": type_shape(plan["after"]),
                 "target_count": facts["target_count"]}
    signature = digest(canonical(structure))
    return {"schema": SCHEMA, "action_id": plan["action_id"], "seed_id": action["source_sha256"],
            "position_id": action["offset"], "mr_id": action["rule_id"], "role": action["role"],
            "semantic_context_signature": signature, "features": structure, "facts": facts,
            "context_sha256": digest(canonical({"action": action, "facts": facts})),
            "evidence_state": "BOUNDED_CONFORMANCE_ONLY", "eligible_for_training": False}


def verify_context(plan, packet):
    """Check transported facts against an already independently verified plan."""
    try:
        return canonical(context_packet(plan)) == canonical(packet)
    except (KeyError, TypeError, ValueError):
        return False


def bind_assistance(packet, proposal):
    """Record an explanation/prior as advisory data bound to named proven facts."""
    refs = proposal.get("fact_refs")
    text = proposal.get("explanation")
    prior = proposal.get("prior")
    if (packet.get("schema") != SCHEMA or proposal.get("action_id") != packet["action_id"]
            or proposal.get("context_sha256") != packet["context_sha256"]
            or not isinstance(refs, list) or not refs or
            any(not isinstance(x, str) or x not in packet["facts"] for x in refs)
            or not isinstance(text, str) or not text.strip()
            or isinstance(prior, bool) or not isinstance(prior, (int, float))
            or not 0 <= prior <= 1 or not isfinite(prior)):
        raise ValueError("UNBOUND_ADVISORY_OUTPUT")
    return {"schema": SCHEMA, "action_id": packet["action_id"],
            "context_sha256": packet["context_sha256"], "fact_refs": sorted(set(refs)),
            "explanation": text, "prior": prior, "evidence_state": "AUXILIARY_UNVERIFIED",
            "eligible_for_oracle_or_reward": False}
