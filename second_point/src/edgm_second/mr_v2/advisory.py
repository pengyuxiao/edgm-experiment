"""Versioned auxiliary-only JSON validation and content-bound cache records."""
import json

from ..source_edit import digest
from .decision_context import bind_assistance, verify_context
from .integration import canonical

SCHEMA = "mr-v2-auxiliary-v1"
IDENTITY_KEYS = ("seed_id", "mr_id", "position_id", "action_id", "context_sha256")


def request(packet, *, model, mode, plan=None):
    if mode not in {"SIMULATED", "REVIEW_ONLY"} or not isinstance(model, str) or not model.strip():
        raise ValueError("UNBOUND_ADVISORY_MODEL")
    if mode == "REVIEW_ONLY" and (plan is None or not verify_context(plan, packet)):
        raise ValueError("ADVISORY_STATIC_CONTEXT_MISMATCH")
    identity = {k: packet[k] for k in IDENTITY_KEYS}
    return {"schema": SCHEMA, "model": model, "mode": mode, "identity": identity,
            "facts": packet["facts"]}


def decode(raw):
    def unique(pairs):
        answer = {}
        for key, value in pairs:
            if key in answer:
                raise ValueError("DUPLICATE_ADVISORY_KEY")
            answer[key] = value
        return answer
    try:
        data = json.loads(raw, object_pairs_hook=unique)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("INVALID_ADVISORY_JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("INVALID_ADVISORY_JSON")
    return data


def accept(req, packet, raw):
    response = decode(raw)
    keys = {"identity", "schema", "model", "fact_refs", "explanation", "prior"}
    if req["schema"] != SCHEMA or req["mode"] not in {"SIMULATED", "REVIEW_ONLY"} \
            or req["identity"] != {k: packet[k] for k in IDENTITY_KEYS} \
            or set(response) != keys or response["identity"] != req["identity"] or response["model"] != req["model"] \
            or response["schema"] != SCHEMA or req["facts"] != packet["facts"]:
        raise ValueError("ADVISORY_RECEIPT_IDENTITY_MISMATCH")
    bound = bind_assistance(packet, {**req["identity"],
                                    **{k: response[k] for k in ("fact_refs", "explanation", "prior")}})
    raw_bytes = raw.encode() if isinstance(raw, str) else raw
    return {"cache_key": digest(canonical(req)), "response_sha256": digest(raw_bytes),
            "model": req["model"], "mode": req["mode"], "bound": bound}


def replay(req, packet, raw, cached):
    return canonical(accept(req, packet, raw)) == canonical(cached)
