"""Small outcome-free encoder for archived V2-01 shape evidence."""
from ..source_edit import digest
from .integration import canonical

SCHEMA = "v2-01-projection-v1"
FIELDS = ("bias", "pre_rank_div_5", "rank_drop_div_5", "merge_axis_div_4", "const_base",
          "base_int", "base_long", "base_short", "uses_clipped_8", "consumer_roles_clipped_4")


def encode_archive(action, witness):
    """Bind an independent witness to the exact historical candidate before projecting."""
    if (witness["source_sha256"] != action["sha256"] or witness["p1_sha256"] != action["p1_sha256"]
            or witness["declaration_offset"] != action["offset"] or witness["axis"] != action["axis"]
            or witness["proof"]["status"] != "PROVED_LOCAL"):
        raise ValueError("FEATURE_SOURCE_OR_WITNESS_MISMATCH")
    semantic = witness["proof"]
    before, after = semantic["before"], semantic["hypothetical"]
    base = before["levels"][-1]
    roles = sorted({path[-1]["context"] or "UNCLASSIFIED" for path in semantic["paths"]})
    count = len(semantic["paths"])
    if (count != action["targets"] or count < 1 or not 2 <= before["rank"] <= 5
            or before["rank"] - after["rank"] != 1 or not 0 <= action["axis"] < before["rank"] - 1):
        raise ValueError("FEATURE_SHAPE_MISMATCH")
    math_inputs = {"rank_before": before["rank"], "rank_after": after["rank"], "axis": action["axis"],
                   "base_kind": base["kind"], "base_const": bool(base["const"]),
                   "use_count": count, "consumer_roles": roles}
    vector = [1., before["rank"]/5, (before["rank"]-after["rank"])/5, action["axis"]/4,
              float(base["const"]), *(float(base["kind"] == name) for name in ("INT", "LONG", "SHORT")),
              min(8, count)/8, min(4, len(roles))/4]
    identity = {"seed_id": action["seed"], "content_sha256": action["sha256"],
                "mr_id": "V2-01", "position_id": action["offset"], "action_id": action["id"]}
    return {"schema": SCHEMA, **identity, "facts": math_inputs, "vector": vector,
            "semantic_context_signature": digest(canonical(math_inputs)),
            "scope": "ARCHIVED_FEATURE_PROJECTION_ONLY", "eligible_for_training": False}
