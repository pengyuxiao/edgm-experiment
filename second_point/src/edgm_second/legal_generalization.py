"""Freeze, run, and score an isolated legal C semantic generalization panel."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import json
import math
import os
from pathlib import Path
import random
import tarfile
import tempfile

from .environment import EDGM, PROJECT, inspect_environment, load_config, run_process
from .legal_generalization_features import HIGH, SURFACE, HighContract, high_reference, high_score
from .legal_semantic_features import FIELDS, project_with_attributes
from .llm_provider import ChatProvider, REAL, config_from_env
from .offline_bandit import OfflineLinUCB
from .real_feature_audit import (BASELINE, FeatureAuditContract, call, decision_vector,
                                 evidence_issues, expected_attributes, private_output,
                                 record_request, reference_output, score, usage_summary)
from .source_edit import digest

EVIDENCE = PROJECT / "evidence"
CORPUS = EVIDENCE / "c11_corpus_and_independent_evaluation"
PAIRS = EVIDENCE / "paired_legal_corpus"
PANEL = EVIDENCE / "llm_legal_generalization" / "panel.json"
MODEL = "qwen3.7-plus-2026-05-26"
VERSION = "legal-generalization-v1"
MAX_SOURCE_BYTES = 48000
SEED = 20261219
SUITES = {"basic": FeatureAuditContract, "high": HighContract}
POLICIES = ("Random", "AST + LinUCB", "LLM-only feature novelty", "AST + LLM + LinUCB")


def read_json(path):
    return json.loads(path.read_text())


def write_json(stream, value):
    json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
    stream.write("\n")


def rank(key):
    return digest(f"{VERSION}:{key}".encode())


def choose_sources():
    """Select one file per generator seed, using archival metadata before analysis."""
    inventory = read_json(CORPUS / "corpus_observations.json")
    groups = defaultdict(list)
    for item in inventory["generated"]:
        if item["accepted"] and item["bytes"] <= MAX_SOURCE_BYTES:
            groups[item["seed"]].append(item)
    if len(groups) != 48:
        raise ValueError("the archival evaluation cohort no longer has 48 eligible seeds")
    # Rotate the preferred generator configuration per seed. If its source
    # exceeds the byte budget, fall back using only archived sizes.
    arms = ("default", "restricted", "size", "types")
    for index, seed in enumerate(sorted(groups, key=rank)):
        preferred = arms[index % len(arms)]
        chosen = min(groups[seed], key=lambda row: (row["group"] != preferred, rank(row["source"])))
        yield dict(path=chosen["source"], sha256=chosen["sha256"], seed=seed,
                   stratum="generated", arm=chosen["group"])
    seen = set(groups)
    normalized = set()
    with tarfile.open(PAIRS / "sources.tar.gz", "r:gz") as archive:
        members = {member.name: member for member in archive.getmembers() if member.isfile()}
        pairs = sorted(read_json(PAIRS / "pairs.json"), key=lambda pair: rank(pair["id"]))
        for arm in ("original", "enriched"):
            count = 0
            for pair in pairs:
                seed = pair["csmith_seed"]
                name = pair[arm]
                norm = pair[arm + "_normalized_sha256"]
                if seed in seen or norm in normalized or members[name].size > MAX_SOURCE_BYTES:
                    continue
                seen.add(seed)
                normalized.add(norm)
                yield dict(archive=str((PAIRS / "sources.tar.gz").relative_to(EDGM)),
                           member=name, sha256=pair[arm + "_sha256"], seed=seed,
                           stratum=arm, arm=pair["id"], normalized_sha256=norm)
                count += 1
                if count == 22:
                    break
            if count != 22:
                raise ValueError(f"insufficient archived sources in {arm}")
    for item in sorted(inventory["standard_controls"], key=lambda row: row["id"]):
        if not item["accepted"]:
            raise ValueError("archived standard control lacks legal admission")
        yield dict(path=item["source"], sha256=item["sha256"], seed=None,
                   stratum="standard", arm=item["id"])


def source_bytes(entry, archive):
    if "path" in entry:
        raw = (EDGM / entry["path"]).read_bytes()
    else:
        if EDGM / entry["archive"] != PAIRS / "sources.tar.gz":
            raise ValueError("unexpected legal source archive")
        with archive.extractfile(entry["member"]) as stream:
            raw = stream.read()
    if digest(raw) != entry["sha256"] or len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("frozen source identity or byte limit changed")
    return raw


def freeze():
    config = load_config()
    environment = inspect_environment(config)
    if not all(entry["status"] == "ok" for entry in environment["compilers"].values()):
        raise ValueError("GCC 15.1.0 and Clang 23.1.8 build preflight failed")
    tools = {name: {key: entry[key] for key in ("version", "expected_build", "observed_build", "binary_sha256")}
             for name, entry in environment["compilers"].items()}
    exclusions = {row["source_sha256"] for row in read_json(BASELINE)["rows"]}
    chosen = list(choose_sources())
    identities = [entry["sha256"] for entry in chosen]
    if len(identities) != 100 or len(set(identities)) != 100 or exclusions.intersection(identities):
        raise ValueError("panel is not isolated from the prompt controls or has duplicate sources")
    per_group = defaultdict(list)
    rows = []
    flags = ["-std=c11", "-pedantic-errors", "-w", "-fsyntax-only", "-I", config["runtime"]]
    with tarfile.open(PAIRS / "sources.tar.gz", "r:gz") as archive, tempfile.TemporaryDirectory() as tmp:
        for i, entry in enumerate(chosen, 1):
            name = f"legal-{i:03d}"
            path = Path(tmp) / (name + ".c")
            raw = source_bytes(entry, archive)
            path.write_bytes(raw)
            admission = {}
            for compiler in tools:
                receipt = run_process([config[compiler], *flags, path], config["timeout_seconds"])
                if receipt["status"] != "ok":
                    raise ValueError(f"strict legal admission failed for {entry}: {receipt['stderr']}")
                admission[compiler] = {key: receipt[key] for key in ("returncode", "stdout", "stderr")}
            basic = project_with_attributes(path, config["runtime"])
            high = high_reference(path, config["runtime"])
            expected = reference_output(basic)
            rows.append(dict(id=name, provenance=entry, byte_count=len(raw), basic=basic,
                             basic_reference=expected, high=high, admission=admission))
            per_group[entry["stratum"]].append(name)
    repeat = [name for group, count in (("generated", 10), ("original", 4), ("enriched", 4), ("standard", 2))
              for name in sorted(per_group[group], key=rank)[:count]]
    return dict(version=VERSION, model=MODEL, rows=rows, repeat=repeat, toolchain=tools,
                libclang=environment["libclang"]["version"], admission_flags=flags[:-1] + ["<runtime>"],
                prompt_exclusions=sorted(exclusions), contract={name: cls().identity() for name, cls in SUITES.items()},
                policy_seed=SEED, surface_fields=list(SURFACE))


def panel_identity(path):
    panel = read_json(path)
    if panel["version"] != VERSION or panel["model"] != MODEL:
        raise ValueError("wrong frozen generalization protocol")
    if panel["contract"] != {name: cls().identity() for name, cls in SUITES.items()}:
        raise ValueError("the current prompts differ from the frozen contract")
    return panel, digest(path.read_bytes())


def inputs(row, source):
    return {"basic": dict(row["basic"], source=source),
            "high": dict(source=source, source_sha256=row["provenance"]["sha256"], **row["high"]["queries"])}


def request_plan(panel):
    for row in panel["rows"]:
        repeats = (1, 2) if row["id"] in panel["repeat"] else (1,)
        for suite in SUITES:
            for repeat in repeats:
                yield row["id"], suite, repeat


def run(panel, sha, path):
    configuration = config_from_env()
    if (not configuration["ready"] or configuration["model"] != MODEL or
            configuration["output_mode"] != "json_schema" or configuration.get("enable_thinking") is not False):
        raise ValueError("set API environment, qwen3.7-plus-2026-05-26, json_schema and non-thinking mode")
    configuration.update(explicit_output_contract=True, capture_http_error_body=True,
                         retry_policy="no automatic retries", max_attempts=1)
    providers = {name: ChatProvider(configuration, os.environ["LLM_API_KEY"], contract=cls())
                 for name, cls in SUITES.items()}
    with tarfile.open(PAIRS / "sources.tar.gz", "r:gz") as archive:
        checked = {row["id"]: (row, source_bytes(row["provenance"], archive).decode())
                   for row in panel["rows"]}
    journal_path = path.with_name(path.name + ".requests.jsonl")
    plan = list(request_plan(panel))
    results = []
    with open(path, "x", opener=private_output) as stream, open(journal_path, "x", opener=private_output) as journal:
        stop_reason = None
        for name, suite, repeat in plan:
            row, source = checked[name]
            payload = inputs(row, source)[suite]
            identity = dict(id=name, suite=suite, repeat=repeat, panel_sha256=sha,
                            source_sha256=row["provenance"]["sha256"])
            record_request(journal, "STARTED", **identity)
            result = call(providers[suite], payload, decoder=SUITES[suite].decode)
            result["model_verified"] = result.get("returned_model") == MODEL
            record_request(journal, "FINISHED", **identity, result=result)
            results.append(dict(**identity, result=result))
            print(f"{len(results)}/{len(plan)} {name} {suite} r{repeat} "
                  f"{result['status']} {result['elapsed_seconds']:.3f}s "
                  f"tokens={(result.get('usage') or {}).get('total_tokens', 'unknown')}", flush=True)
            if result["status"] in {"HTTP_400", "HTTP_401", "HTTP_403", "HTTP_404", "HTTP_429"}:
                stop_reason = result["status"]
                break
            if result.get("returned_model") and not result["model_verified"]:
                stop_reason = "RETURNED_MODEL_MISMATCH"
                break
        write_json(stream, dict(panel_sha256=sha, evidence_kind=REAL,
                                provider={name: p.identity() for name, p in providers.items()},
                                stop_reason=stop_reason, results=results))


def evaluate_basic(row, output):
    expected = row["basic_reference"]["features"]
    metric = score(output, expected, expected_attributes(row["basic"]))
    grounding = evidence_issues(output, row["basic"])
    counts = Counter(metric["axes"]["semantic"])
    for name, target in expected.items():
        stratum = "positive" if target else "negative"
        counts[f"{name}:{stratum}:valid"] += 1
        counts[f"{name}:{stratum}:correct"] += output["features"][name] is target
    return dict(counts=counts, axes=metric["axes"],
                unsupported_witnesses=metric["unsupported_witnesses"],
                grounding_issue=bool(grounding), vector=decision_vector(output, metric, grounding))


def summarize(panel, sha, receipts=None):
    rows = {row["id"]: row for row in panel["rows"]}
    summaries, eligible = {}, defaultdict(dict)
    if receipts is not None:
        if receipts.get("panel_sha256") != sha or receipts.get("evidence_kind") != REAL:
            raise ValueError("receipt identity differs from the frozen real evaluation")
        expected = set(request_plan(panel))
        observed = {}
        for receipt in receipts["results"]:
            key = (receipt["id"], receipt["suite"], receipt["repeat"])
            if key not in expected or key in observed or receipt["panel_sha256"] != sha or (
                rows[key[0]]["provenance"]["sha256"] != receipt["source_sha256"]
            ):
                raise ValueError("invalid request identity")
            observed[key] = receipt["result"]
        for suite, contract in SUITES.items():
            counts, attrs, decoded = Counter(), defaultdict(Counter), {}
            calls = {key: item for key, item in observed.items() if key[1] == suite}
            planned = sum(key[1] == suite for key in expected)
            counts.update({"scheduled": planned, "scheduled_repeats": len(panel["repeat"]),
                           "finished": len(calls)})
            for key, item in calls.items():
                counts[item["status"]] += 1
                if (item["status"] != "SCHEMA_VALID" or
                        item.get("returned_model") != panel["model"]):
                    continue
                wire = json.loads(item["raw_response"])
                if wire["model"] != panel["model"] or wire["choices"][0]["finish_reason"] != "stop":
                    raise ValueError("raw response does not verify the recorded model and completion")
                output = contract.decode(wire["choices"][0]["message"]["content"])
                if output != item["output"]:
                    raise ValueError("stored output differs from raw response")
                decoded[key] = output
                counts["scorable"] += 1
                row = rows[key[0]]
                evaluation = (evaluate_basic(row, output) if suite == "basic"
                              else high_score(output, row["high"]["reference"]))
                counts.update(evaluation["counts"])
                for axis, values in evaluation.get("axes", {}).items():
                    attrs[axis].update(values)
                counts["unsupported_witnesses"] += evaluation.get("unsupported_witnesses", 0)
                counts["grounding_issue"] += evaluation.get("grounding_issue", False)
                counts["eligible"] += evaluation["vector"] is not None
                if key[2] == 1 and evaluation["vector"] is not None:
                    eligible[key[0]][suite] = evaluation["vector"]
            for name in panel["repeat"]:
                first, repeat = decoded.get((name, suite, 1)), decoded.get((name, suite, 2))
                if first is None or repeat is None:
                    continue
                if suite == "basic":
                    order = lambda x: (x["features"], Counter(json.dumps(c, sort_keys=True) for c in x["claims"]))
                    first, repeat = order(first), order(repeat)
                counts["paired"] += 1
                counts["equal"] += first == repeat
            usage = usage_summary(list(calls.values()))
            summaries[suite] = dict(counts=counts, axes=dict(attrs), token_usage=usage,
                                    elapsed_seconds=sum(item["elapsed_seconds"] for item in calls.values()),
                                    metrics=rates(suite, counts, attrs),
                                    cost=estimate_cost(receipts["provider"][suite], usage, list(calls.values())))
    return dict(panel_sha256=sha, real_status="OBSERVED" if receipts is not None else "NOT_RUN",
                reference_distribution=reference_distribution(rows.values()),
                suites=summaries, ablation=ablate(rows, eligible, panel["policy_seed"]),
                inference_value=None, discovery_gain=None, actual_cost="ACCOUNT_BILL_REQUIRED")


def reference_distribution(rows):
    basic, high, provenance = Counter(), defaultdict(Counter), Counter()
    for row in rows:
        provenance[row["provenance"]["stratum"]] += 1
        for field, label in row["basic_reference"]["features"].items():
            basic[field] += label
        for field, fact in row["high"]["reference"].items():
            high[field][fact["label"]] += 1
    return dict(strata=provenance, basic_positive=basic, high_labels=dict(high))


def estimate_cost(provider, usage, calls):
    fields = ("prompt_tokens", "completion_tokens")
    if (provider.get("base_url") != "https://dashscope.aliyuncs.com/compatible-mode/v1" or
            not calls or any(not usage[field]["complete"] for field in fields) or
            any(item.get("returned_model") != MODEL or item["usage"]["prompt_tokens"] > 256000 for item in calls)):
        return dict(status="INSUFFICIENT_VERIFIED_USAGE_OR_PRICE_SCOPE")
    prices = dict(prompt_tokens="0.276", completion_tokens="1.101")
    dollars = sum(Decimal(prices[field]) * usage[field]["observed"] for field in fields) / 1000000
    return dict(status="BEIJING_UNCACHED_LIST_PRICE_ESTIMATE", usd=str(dollars), usd_per_million=prices,
                source="https://www.alibabacloud.com/help/zh/model-studio/model-pricing")


def rates(suite, counts, attrs):
    def rate(n, d):
        return dict(count=n, denominator=d, rate=n / d if d else None)

    basic = suite == "basic"
    answered = counts["correct"] + counts["incorrect"] if basic else counts["answered"]
    correct = counts["correct"] if basic else counts["grounded_correct"]
    size = len(FIELDS) if basic else len(HIGH)
    supported = counts["scorable"]
    result = dict(schema=rate(counts["SCHEMA_VALID"], counts["finished"]),
                  answered=rate(answered, size * counts["scheduled"]),
                  answered_accuracy=rate(correct, answered),
                  correct_coverage=rate(correct, size * counts["scheduled"]),
                  unknown=rate(counts["unexpressed"] if basic else counts["unknown"], size * supported),
                  repeat_equal=rate(counts["equal"], counts["paired"]),
                  repeat_comparable=rate(counts["paired"], counts["scheduled_repeats"]),
                  eligible=rate(counts["eligible"], counts["scheduled"]))
    if basic:
        for axis in ("type", "binding_offset", "scope"):
            a = attrs[axis]
            result[axis + "_agreement"] = rate(a["correct"], a["correct"] + a["incorrect"] + a["unsupported"])
        result["unsupported_attributes"] = rate(
            sum(attrs[axis]["unsupported"] for axis in ("type", "binding_offset", "scope")),
            sum(attrs[axis][key] for axis in ("type", "binding_offset", "scope")
                for key in ("correct", "incorrect", "unsupported")))
        result["per_field"] = {
            field: {label: rate(counts[f"{field}:{label}:correct"], counts[f"{field}:{label}:valid"])
                    for label in ("positive", "negative")} for field in FIELDS}
    else:
        result["unsupported_claims"] = rate(counts["unsupported_claims"], answered + counts["unknown"] +
                                            counts["not_applicable"])
        result["label_accuracy"] = rate(counts["label_correct"], answered)
        result["binding_accuracy"] = rate(counts["binding_correct"], answered)
        result["per_field"] = {
            field: rate(counts[field + ":grounded_correct"], counts[field + ":answered"]) for field in HIGH}
    return result


def ablate(rows, eligible, seed):
    """One zero-reward selection per frozen batch. No policy-value estimate."""
    pool = sorted(rows, key=rank)
    common = {key for key in pool if set(eligible.get(key, ())) == set(SUITES)}
    batches = [pool[i:i + 10] for i in range(0, len(pool), 10)]
    surface = {key: rows[key]["high"]["surface"] for key in pool}
    buckets = defaultdict(set)
    for key in pool:
        labels = tuple(fact["label"] for fact in rows[key]["high"]["reference"].values())
        buckets[tuple(surface[key])].add(labels)
    known_high = {key: {field: fact["label"] for field, fact in rows[key]["high"]["reference"].items()}
                  for key in pool}

    def choices(method, available):
        rng = random.Random(seed)
        chosen, used = [], set()
        for batch in batches:
            keys = [key for key in batch if key in available]
            if not keys:
                continue
            if method == POLICIES[0]:
                selected = rng.choice(keys)
            elif method == POLICIES[2]:
                vectors = {key: tuple(eligible[key]["basic"] + eligible[key]["high"]) for key in keys}
                selected = max(keys, key=lambda key: vectors[key] not in used)
                used.add(vectors[selected])
            else:
                contexts = {key: [1.0] + surface[key] for key in keys}
                if method == POLICIES[3]:
                    for key in keys:
                        block = eligible[key]["basic"] + eligible[key]["high"]
                        contexts[key].extend(value * math.sqrt(len(SURFACE) / len(block)) for value in block)
                selected = OfflineLinUCB(len(contexts[keys[0]]), seed=rng.randrange(2**32)).choose(contexts)
            chosen.append(selected)
        covered = {(field, label) for key in chosen for field, label in known_high[key].items()
                   if label not in ("unknown", "not_applicable")}
        return dict(selected=chosen, covered_high_labels=sorted(covered),
                    strata=dict(Counter(rows[key]["provenance"]["stratum"] for key in chosen)),
                    unique_surface_vectors=len({tuple(surface[key]) for key in chosen}), updates=0)

    return dict(mode="FROZEN_BATCH_EXPLORATION_BEHAVIOR",
                pool=len(pool), common_real_eligible_pool=len(common), seed=seed, batch_size=10,
                surface_dimensions=list(SURFACE), surface_unique=len(buckets),
                surface_buckets_with_multiple_high_labels=sum(len(values) > 1 for values in buckets.values()),
                full_panel={method: choices(method, set(pool)) for method in POLICIES[:2]},
                common_panel={method: choices(method, common) for method in POLICIES} if common else None,
                missing_real_reason=None if common else "NO_MATCHED_ADMISSIBLE_REAL_FEATURE_VECTORS",
                policy_value=None, defect_reward=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "run", "analyze"))
    parser.add_argument("--panel", type=Path, default=PANEL)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--receipts", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        if args.panel.exists():
            parser.error("choose a new panel path")
        panel = freeze()
        with open(args.panel, "x", opener=private_output) as stream:
            write_json(stream, panel)
        return
    if args.output is None or args.output.exists():
        parser.error("choose a new output path")
    panel, sha = panel_identity(args.panel)
    if args.command == "run":
        run(panel, sha, args.output)
    else:
        results = summarize(panel, sha, read_json(args.receipts) if args.receipts else None)
        with open(args.output, "x", opener=private_output) as stream:
            write_json(stream, results)


if __name__ == "__main__":
    main()
