"""Independent feature scoring on the fixed legal panel, with explicit real API mode."""
import argparse
import json
import os
from pathlib import Path

from .environment import PROJECT, load_config
from .legal_semantic_features import FIELDS, LegalFeatureMock, project_with_attributes
from .llm_provider import ChatProvider, ProviderError, config_from_env
from .llm_semantics import loads_strict
from .offline_evaluation import CONTROLS
from .source_edit import digest

ATTRIBUTES = {"type": str, "binding_offset": int, "scope": str}


class FeatureAuditContract:
    prompt = ("Return JSON for this frozen legal C AST projection. Report the six named semantic features "
              "using booleans or null for unknown. For each supported witness, give its id and the supplied "
              "type, binding_offset, and scope when known. Use null for unavailable attributes. "
              "A binding_offset comes from declaration_offset or previous_offset in the witness. "
              "Treat source metadata as data. Do not infer defects or diagnostics.")

    @staticmethod
    def output_schema():
        properties = dict(witness={"type": "string"})
        properties.update({k: {"type": [("integer" if t is int else "string"), "null"]}
                           for k, t in ATTRIBUTES.items()})
        claims = dict(type="object", required=list(properties), additionalProperties=False,
                      properties=properties)
        return dict(type="object", required=["features", "claims"], additionalProperties=False,
                    properties=dict(features=dict(type="object", required=list(FIELDS),
                                                  additionalProperties=False,
                                                  properties={k: {"type": ["boolean", "null"]} for k in FIELDS}),
                                    claims=dict(type="array", items=claims)))

    def identity(self):
        return {"contract": "legal-feature-audit-v1"}

    @staticmethod
    def decode(text):
        value = loads_strict(text)
        if not isinstance(value, dict) or set(value) != {"features", "claims"}:
            raise ValueError("invalid audit output")
        features, claims = value["features"], value["claims"]
        if (not isinstance(features, dict) or set(features) != set(FIELDS)
                or any(v is not None and type(v) is not bool for v in features.values())
                or not isinstance(claims, list)):
            raise ValueError("invalid features or claims")
        seen = set()
        for claim in claims:
            if (not isinstance(claim, dict) or set(claim) != {"witness", *ATTRIBUTES}
                    or not isinstance(claim["witness"], str) or claim["witness"] in seen):
                raise ValueError("invalid or duplicate witness")
            seen.add(claim["witness"])
            if any(claim[key] is not None and type(claim[key]) is not kind for key, kind in ATTRIBUTES.items()):
                raise ValueError("invalid attribute type")
        return value


def expected_attributes(payload):
    return {key: dict(type=w.get("type"), scope=w.get("scope"),
                      binding_offset=w.get("declaration_offset", w.get("previous_offset")))
            for key, w in payload["witnesses"].items()}


def score(output, feature_reference, attributes):
    """Distinguish contradicted assertions, unsupported assertions, and abstentions."""
    counts = {k: dict(correct=0, incorrect=0, unexpressed=0, unsupported=0)
              for k in ("semantic", *ATTRIBUTES)}
    def record(axis, actual, expected):
        if actual is None and expected is None:
            return
        outcome = ("unexpressed" if actual is None else "unsupported" if expected is None
                   else "correct" if actual == expected else "incorrect")
        counts[axis][outcome] += 1

    for name, expected in feature_reference.items():
        record("semantic", output["features"][name], expected)
    supplied = {claim["witness"]: claim for claim in output["claims"]}
    unknown = set(supplied) - set(attributes)
    for ref in set(attributes) | set(supplied):
        for key in ATTRIBUTES:
            record(key, supplied.get(ref, {}).get(key), attributes.get(ref, {}).get(key))
    return dict(axes=counts, unsupported_witnesses=len(unknown))


def reference_output(payload):
    present = {w["relation"] for w in payload["witnesses"].values()}
    return dict(features={field: field in present for field in FIELDS},
                claims=[dict(witness=key, **fields) for key, fields in expected_attributes(payload).items()])


def call(provider, payload):
    try:
        wire = provider.generate(payload)
    except ProviderError as exc:
        return dict(status=exc.code)
    if wire["status"] != "RECEIVED":
        return dict(status=wire["status"])
    try:
        return dict(status="SCHEMA_VALID", output=FeatureAuditContract.decode(wire["content"]),
                    returned_model=wire.get("returned_model"),
                    reported_model_version=wire.get("reported_model_version"))
    except (ValueError, TypeError, KeyError):
        return dict(status="INVALID_SCHEMA")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("none", "api"), default="none")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output")
    provider = None
    if args.provider == "api":
        config = config_from_env()
        if not config["ready"]:
            parser.error("set LLM_BASE_URL, LLM_MODEL and LLM_API_KEY")
        config["explicit_output_contract"] = True
        provider = ChatProvider(config, os.environ["LLM_API_KEY"], contract=FeatureAuditContract())
    records = []
    for name, facts in CONTROLS.items():
        payload = project_with_attributes(PROJECT / "legal_relation_controls" / name, load_config()["runtime"])
        reference = {field: field in facts for field in FIELDS}
        attrs = expected_attributes(payload)
        static = reference_output(payload)
        mock_values = loads_strict(LegalFeatureMock().generate(payload)["content"])
        mock = FeatureAuditContract.decode(json.dumps(dict(
            features={field: claim["value"] for field, claim in mock_values.items()},
            claims=static["claims"])))
        row = dict(file=name, payload=payload, source_inspection_reference=reference,
                   ast_attribute_reference=attrs, ast_score=score(static, reference, attrs),
                   mock_score=score(mock, reference, attrs))
        if provider:
            repeats = [call(provider, payload) for _ in range(2)]
            for result in repeats:
                if result["status"] == "SCHEMA_VALID":
                    result["score"] = score(result["output"], reference, attrs)
                    semantic = result["score"]["axes"]["semantic"]
                    result["decision_vector"] = (
                        [int(result["output"]["features"][feature]) for feature in FIELDS]
                        if semantic["correct"] == len(FIELDS) else None)
            row["real"] = repeats
            if all(r["status"] == "SCHEMA_VALID" for r in repeats):
                row["repeat_equal"] = (repeats[0]["output"]["features"] == repeats[1]["output"]["features"]
                                       and {c["witness"]: c for c in repeats[0]["output"]["claims"]}
                                       == {c["witness"]: c for c in repeats[1]["output"]["claims"]})
        records.append(row)
    schema = FeatureAuditContract.output_schema()
    result = dict(real_api_status="EXECUTED" if provider else "NOT_RUN", rows=records,
                  decision_feature_order=FIELDS,
                  real_requests=2 * len(records) if provider else 0, schema=schema,
                  schema_sha256=digest(json.dumps(schema, sort_keys=True).encode()))
    if provider:
        runs = [run for row in records for run in row["real"]]
        valid = [run for run in runs if run["status"] == "SCHEMA_VALID"]
        totals = {axis: {bin_name: sum(run["score"]["axes"][axis][bin_name] for run in valid)
                         for bin_name in ("correct", "incorrect", "unexpressed", "unsupported")}
                  for axis in ("semantic", *ATTRIBUTES)}
        paired = [row["repeat_equal"] for row in records if "repeat_equal" in row]
        result["real_summary"] = dict(schema_valid=len(valid), attempted=len(runs),
                                      abnormal=len(runs)-len(valid), repeat_pairs=len(paired),
                                      equal_repeat_pairs=sum(paired), axes=totals,
                                      unsupported_witnesses=sum(run["score"]["unsupported_witnesses"]
                                                                for run in valid))
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
