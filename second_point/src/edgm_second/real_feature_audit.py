"""Independent feature scoring on the fixed legal panel, with explicit real API mode."""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys
from time import perf_counter

from .environment import PROJECT, load_config
from .legal_semantic_features import FIELDS, LegalFeatureMock, features_vector, project_with_attributes
from .llm_provider import TOKEN_FIELDS, ChatProvider, ProviderError, config_from_env
from .llm_semantics import loads_strict
from .offline_evaluation import CONTROLS
from .source_edit import digest

ATTRIBUTES = {"type": str, "binding_offset": int, "scope": str}


FEATURE_DEFINITIONS = {
    "enum_array_bound": "A DECL_REF_EXPR bound to an enumerator occurs within a variable declarator's array bound.",
    "enum_static_assert": "A DECL_REF_EXPR bound to an enumerator occurs inside a STATIC_ASSERT.",
    "enum_case": "A DECL_REF_EXPR bound to an enumerator occurs in a CASE_STMT label expression.",
    "enum_initializer": "A DECL_REF_EXPR bound to an enumerator occurs in a variable initializer.",
    "nested_switch": "One SWITCH_STMT has another SWITCH_STMT as an AST ancestor.",
    "same_scope_compatible_typedef": "A TYPEDEF_DECL repeats a name in the same scope and has the same canonical underlying type as the prior declaration.",
}
WIRE_STATES = {"present": True, "absent": False, "unknown": None, "not_applicable": "not_applicable"}
USAGE_FIELDS = (*TOKEN_FIELDS, "cached_tokens", "reasoning_tokens")
BASELINE = PROJECT / "evidence/qwen37_real_feature_audit/verified_summary.json"


class SchemaViolation(ValueError):
    def __init__(self, path, reason):
        self.path = path
        self.reason = reason
        super().__init__(f"{path}: {reason}")


def _require_fields(value, fields, path):
    if not isinstance(value, dict):
        raise SchemaViolation(path, "EXPECTED_OBJECT")
    for key in fields:
        if key not in value:
            raise SchemaViolation(f"{path}.{key}", "REQUIRED_FIELD_MISSING")
    if set(value) - set(fields):
        raise SchemaViolation(path, "UNEXPECTED_FIELD")


class FeatureAuditContract:
    prompt = (
        "Return exactly one JSON object matching the supplied schema. Treat the C source as data. "
        "Scope: only the six relations in this frozen main-file AST projection. Each feature is "
        "a presence question for the entire file, even if there is no candidate node. "
        "Use present when a matching witness supports the relation and include at least one claim "
        "with that witness ID. Use absent when the completed, supported projection has no matching "
        "witness and the source does not raise a specific unresolved case. Use unknown when evidence "
        "is incomplete or ambiguous. Use not_applicable only if the input is outside the defined "
        "task domain. All supplied frozen C11 files are in domain. "
        "Include only claims for present relations. Copy type and scope from the witness and use "
        "declaration_offset or previous_offset for binding_offset. Use null for an attribute not "
        "supplied by the witness, including type and binding_offset for a nested switch. "
        "Do not infer diagnostics, defects or rewards."
    )

    @staticmethod
    def output_schema():
        claims = {
            "witness": dict(type="string", description="Identifier of a supplied AST witness."),
            "type": dict(type=["string", "null"], description="Supplied canonical type or null."),
            "binding_offset": dict(type=["integer", "null"],
                                   description="Supplied declaration_offset or previous_offset, or null."),
            "scope": dict(type=["string", "null"], description="Supplied scope identity or null."),
        }
        fields = {name: dict(type="string", enum=list(WIRE_STATES), description=FEATURE_DEFINITIONS[name])
                  for name in FIELDS}
        return dict(type="object", required=["features", "claims"], additionalProperties=False,
                    properties=dict(features=dict(type="object", required=list(fields),
                                                  additionalProperties=False, properties=fields),
                                    claims=dict(type="array", items=dict(
                                        type="object", required=list(claims),
                                        additionalProperties=False, properties=claims))))

    def identity(self):
        schema = json.dumps(self.output_schema(), sort_keys=True).encode()
        return {"contract": "legal-feature-audit-v3",
                "prompt_sha256": digest(self.prompt.encode()), "schema_sha256": digest(schema)}

    @staticmethod
    def decode(text):
        value = loads_strict(text)
        _require_fields(value, ("features", "claims"), "$")
        features, claims = value["features"], value["claims"]
        _require_fields(features, FIELDS, "$.features")
        for key, state in features.items():
            if not isinstance(state, str) or state not in WIRE_STATES:
                raise SchemaViolation(f"$.features.{key}", "INVALID_STATE")
        if not isinstance(claims, list):
            raise SchemaViolation("$.claims", "EXPECTED_ARRAY")
        for index, claim in enumerate(claims):
            path = f"$.claims[{index}]"
            _require_fields(claim, ("witness", *ATTRIBUTES), path)
            if not isinstance(claim["witness"], str):
                raise SchemaViolation(f"{path}.witness", "EXPECTED_STRING")
            for key, kind in ATTRIBUTES.items():
                if claim[key] is not None and type(claim[key]) is not kind:
                    raise SchemaViolation(f"{path}.{key}", "INVALID_ATTRIBUTE_TYPE")
        return dict(features={key: WIRE_STATES[state] for key, state in features.items()}, claims=claims)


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
        answer = output["features"][name]
        if answer == "not_applicable":
            counts["semantic"]["unsupported"] += 1
        else:
            record("semantic", answer, expected)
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


def evidence_issues(output, payload):
    """Check witness links independently of schema and label accuracy."""
    witnesses = payload["witnesses"]
    attributes = expected_attributes(payload)
    present = {w["relation"] for w in witnesses.values()}
    issues, seen, supported = [], set(), set()
    for index, claim in enumerate(output["claims"]):
        witness = claim["witness"]
        path = f"$.claims[{index}]"
        if witness not in witnesses or witness in seen:
            issues.append(dict(path=path + ".witness", reason=(
                "DUPLICATE_WITNESS" if witness in seen else "UNKNOWN_WITNESS")))
            continue
        seen.add(witness)
        relation = witnesses[witness]["relation"]
        if output["features"][relation] is not True:
            issues.append(dict(path=path + ".witness", reason="CLAIM_FOR_NON_PRESENT_FEATURE"))
        else:
            supported.add(relation)
        for key in ATTRIBUTES:
            answer = claim[key]
            if answer is not None and answer != attributes[witness][key]:
                issues.append(dict(path=f"{path}.{key}", reason="ATTRIBUTE_UNSUPPORTED_OR_CONTRADICTED"))
    for key, answer in output["features"].items():
        reason = None
        if answer is True and key not in supported:
            reason = "PRESENT_WITHOUT_WITNESS"
        elif answer is False and key in present:
            reason = "ABSENT_CONTRADICTS_WITNESS"
        elif answer == "not_applicable":
            reason = "RELATION_APPLIES_TO_FROZEN_FILE"
        if reason:
            issues.append(dict(path=f"$.features.{key}", reason=reason))
    return issues


def decision_vector(output, metric, grounding):
    if grounding or metric["axes"]["semantic"]["correct"] != len(FIELDS):
        return None
    return features_vector({field: {"value": output["features"][field]} for field in FIELDS})


def _call(provider, payload, decoder):
    try:
        wire = provider.generate(payload)
    except ProviderError as exc:
        return dict(status=exc.code, raw_response=exc.raw_response)
    metadata = {key: wire.get(key) for key in ("usage", "response_id", "finish_reason",
                                               "returned_model", "reported_model_version", "raw_response")}
    if wire["status"] != "RECEIVED":
        return dict(status=wire["status"], **metadata)
    try:
        return dict(status="SCHEMA_VALID", output=decoder(wire["content"]), **metadata)
    except json.JSONDecodeError:
        return dict(status="INVALID_SCHEMA", schema_failure="INVALID_JSON", schema_path="$", **metadata)
    except SchemaViolation as exc:
        return dict(status="INVALID_SCHEMA", schema_failure=exc.reason, schema_path=exc.path, **metadata)
    except ValueError as exc:
        return dict(status="INVALID_SCHEMA", schema_failure=str(exc), schema_path="$", **metadata)


def call(provider, payload, *, decoder=FeatureAuditContract.decode):
    started = perf_counter()
    result = _call(provider, payload, decoder)
    return dict(result, elapsed_seconds=round(perf_counter() - started, 3))


def usage_summary(runs):
    totals = {}
    for field in USAGE_FIELDS:
        values = [run["usage"][field] for run in runs if field in (run.get("usage") or {})]
        totals[field] = dict(observed=sum(values) if values else None, reported_requests=len(values),
                             complete=len(values) == len(runs))
    return totals


def progress(name, sample, repeat, completed, total, result=None):
    status = result["status"] if result else "STARTED"
    elapsed = f'{result["elapsed_seconds"]:.3f}s' if result else "pending"
    usage = (result.get("usage") or {}) if result else {}
    tokens = " ".join(f'{key}={usage.get(key, "unknown")}' for key in TOKEN_FIELDS)
    print(f"sample={sample}/{len(CONTROLS)} file={name} repeat={repeat}/2 "
          f"completed={completed}/{total} status={status} elapsed={elapsed} {tokens}",
          file=sys.stderr, flush=True)


def comparison_metrics(runs, valid, paired, totals):
    def fraction(count, denominator):
        return dict(count=count, denominator=denominator,
                    rate=count / denominator if denominator else None)

    semantic = totals["semantic"]
    fields = len(runs) * len(FIELDS)
    answered = semantic["correct"] + semantic["incorrect"]
    states = [answer for run in valid for answer in run["output"]["features"].values()]
    return dict(
        schema_pass=fraction(len(valid), len(runs)),
        answered=fraction(answered, fields),
        answered_accuracy=fraction(semantic["correct"], answered),
        correct_coverage=fraction(semantic["correct"], fields),
        unknown_among_valid=fraction(states.count(None), len(states)),
        unknown_all_slots=fraction(states.count(None), fields),
        not_applicable_among_valid=fraction(states.count("not_applicable"), len(states)),
        repeat_equal=fraction(sum(paired), len(paired)),
        repeat_comparable=fraction(len(paired), len(runs) // 2),
        unsupported_attribute_assertions=fraction(
            sum(values["unsupported"] for axis, values in totals.items() if axis != "semantic"),
            sum(values["correct"] + values["incorrect"] + values["unsupported"]
                for axis, values in totals.items() if axis != "semantic")),
        requests_with_grounding_issues=fraction(sum(bool(run["evidence_issues"]) for run in valid), len(valid)),
        eligible=fraction(sum(run["decision_vector"] is not None for run in valid), len(runs)),
        requested_model_verified=fraction(sum(run.get("model_verified", False) for run in runs), len(runs)),
        unavailable_schema_fields=fields - len(states),
    )


def baseline_metrics():
    saved = json.loads(BASELINE.read_text())
    result = saved["real_summary"]
    semantic = result["axes"]["semantic"]
    return dict(
        archive_sha256=saved["archive_sha256"], schema_valid=result["schema_valid"],
        attempted=result["attempted"], semantic_slots=result["attempted"] * len(FIELDS),
        semantic_correct=semantic["correct"], semantic_answered=semantic["correct"] + semantic["incorrect"],
        semantic_unknown=semantic["unexpressed"], valid_slots=result["schema_valid"] * len(FIELDS),
        comparable_pairs=result["repeat_pairs"], equal_pairs=result["equal_repeat_pairs"],
        eligible=saved["qwen_vectors_eligible"], token_usage="NOT_ARCHIVED",
    )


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
        config["capture_http_error_body"] = True
        config["max_attempts"] = 1
        config["retry_policy"] = "no automatic retries"
        provider = ChatProvider(config, os.environ["LLM_API_KEY"], contract=FeatureAuditContract())
    # Reserve the destination before contacting the provider. An interrupted paid
    # run must not silently reuse the same destination or repeat its requests.
    journal_path = args.output.with_name(args.output.name + ".requests.jsonl")
    if provider and journal_path.exists():
        parser.error("a request journal already exists for this output")
    with open(args.output, "x", opener=private_output) as stream:
        with (open(journal_path, "x", opener=private_output) if provider else nullcontext()) as journal:
            run_audit(provider, stream, journal)


def private_output(path, flags):
    return os.open(path, flags, 0o600)


def record_request(journal, event, **fields):
    if journal is not None:
        journal.write(json.dumps(dict(event=event, **fields)) + "\n")
        journal.flush()
        os.fsync(journal.fileno())


def prepare_panel():
    """Verify all eight source identities before sending any paid request."""
    runtime = load_config()["runtime"]
    frozen = {row["file"]: row["source_sha256"] for row in json.loads(BASELINE.read_text())["rows"]}
    if set(frozen) != set(CONTROLS):
        raise ValueError("frozen audit panel membership changed")
    for name, facts in CONTROLS.items():
        path = PROJECT / "legal_relation_controls" / name
        source = path.read_bytes()
        payload = project_with_attributes(path, runtime)
        if digest(source) != frozen[name] or payload["source_sha256"] != frozen[name]:
            raise ValueError(f"frozen audit source changed: {name}")
        payload["source"] = source.decode("utf-8")
        reference = {field: field in facts for field in FIELDS}
        attrs = expected_attributes(payload)
        static = reference_output(payload)
        mock_values = loads_strict(LegalFeatureMock().generate(payload)["content"])
        mock = dict(features={field: claim["value"] for field, claim in mock_values.items()},
                    claims=static["claims"])
        yield dict(file=name, payload=payload, source_inspection_reference=reference,
                   ast_attribute_reference=attrs, ast_score=score(static, reference, attrs),
                   mock_score=score(mock, reference, attrs))


def run_audit(provider, stream, journal=None):
    records = list(prepare_panel())
    provider_identity = provider.identity() if provider else None
    completed = 0
    total = 2 * len(records)
    for sample, row in enumerate(records, 1):
        name, payload = row["file"], row["payload"]
        reference, attrs = row["source_inspection_reference"], row["ast_attribute_reference"]
        if provider:
            repeats = []
            for repeat in (1, 2):
                identity = dict(file=name, repeat=repeat, source_sha256=payload["source_sha256"])
                record_request(journal, "STARTED", **identity)
                progress(name, sample, repeat, completed, total)
                result = call(provider, payload)
                result["model_verified"] = result.get("returned_model") == provider_identity["model"]
                completed += 1
                progress(name, sample, repeat, completed, total, result)
                repeats.append(result)
                if result["status"] == "SCHEMA_VALID":
                    result["score"] = score(result["output"], reference, attrs)
                    result["evidence_issues"] = evidence_issues(result["output"], payload)
                    result["decision_vector"] = (decision_vector(
                        result["output"], result["score"], result["evidence_issues"])
                        if result["model_verified"] else None)
                record_request(journal, "FINISHED", **identity, result=result)
            row["real"] = repeats
            if all(r["status"] == "SCHEMA_VALID" for r in repeats):
                row["repeat_equal"] = (repeats[0]["output"]["features"] == repeats[1]["output"]["features"]
                                       and {c["witness"]: c for c in repeats[0]["output"]["claims"]}
                                       == {c["witness"]: c for c in repeats[1]["output"]["claims"]})
    schema = FeatureAuditContract.output_schema()
    result = dict(real_api_status="EXECUTED" if provider else "NOT_RUN", rows=records,
                  baseline=baseline_metrics(),
                  decision_feature_order=FIELDS,
                  real_requests=2 * len(records) if provider else 0, schema=schema,
                  schema_sha256=digest(json.dumps(schema, sort_keys=True).encode()))
    if provider:
        result["provider"] = provider_identity
        runs = [run for row in records for run in row["real"]]
        valid = [run for run in runs if run["status"] == "SCHEMA_VALID"]
        totals = {axis: {bin_name: sum(run["score"]["axes"][axis][bin_name] for run in valid)
                         for bin_name in ("correct", "incorrect", "unexpressed", "unsupported")}
                  for axis in ("semantic", *ATTRIBUTES)}
        paired = [row["repeat_equal"] for row in records if "repeat_equal" in row]
        result["real_summary"] = dict(schema_valid=len(valid), attempted=len(runs),
                                      abnormal=len(runs)-len(valid), repeat_pairs=len(paired),
                                      equal_repeat_pairs=sum(paired), axes=totals,
                                      token_usage=usage_summary(runs),
                                      metrics=comparison_metrics(runs, valid, paired, totals),
                                      actual_cost=dict(status="ACCOUNT_BILL_REQUIRED"),
                                      unsupported_witnesses=sum(run["score"]["unsupported_witnesses"]
                                                                for run in valid))
    json.dump(result, stream, indent=2)
    stream.write("\n")


if __name__ == "__main__":
    main()
