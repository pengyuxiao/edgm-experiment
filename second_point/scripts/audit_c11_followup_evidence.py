"""Reconcile the frozen follow-up receipts without invoking a compiler."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "second_point/evidence"
ARCHIVE = EVIDENCE / "c11_followup"
ARCHIVED_ROOT = Path("/home/pyx/edgm-experiment")
HUMAN_FIELDS = ("label", "rationale", "reviewer", "disagreement", "notes")


def read(name):
    return json.loads((ARCHIVE / name).read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def local_path(path):
    return Path(path).relative_to(ARCHIVED_ROOT)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def counts(rows):
    return {
        "calls": len(rows),
        "exit_codes": dict(Counter(row["process"]["returncode"] for row in rows)),
        "object_files": sum(row["object_sha256"] is not None for row in rows),
        "strict": dict(Counter(row["strict"]["status"] for row in rows)),
        "error_fatal": sum(len(row["errors"]) for row in rows),
        "unknown_category": sum(
            error["diagnostic_category"] == "unknown"
            for row in rows for error in row["errors"]
        ),
    }


def diagnostic_key(row, error, fixtures):
    return (
        row["tool"], fixtures[row["id"]]["sha256"], error["byte_offset"],
        error["raw_message"],
    )


def coordinate_review(calibration, matrix, fixtures, source_bytes, previous):
    differences = []
    for probe in calibration:
        if probe["format"] != "sarif":
            continue
        tool, fixture = probe["tool"], probe["id"]
        text = matrix[tool, fixture, "-O0", "-fsyntax-only"]
        reported = probe["positions"]
        text_positions = [(error["line"], error["column"]) for error in text["errors"]]
        if [(row["line"], row["col"]) for row in reported] == text_positions:
            continue

        raw = probe["process"]["stderr"]
        sarif, _ = json.JSONDecoder().raw_decode(raw[raw.index("{"):])
        run, = sarif["runs"]
        result, = [item for item in run["results"] if item["level"] == "error"]
        error, = text["errors"]
        line, column = text_positions[0]
        source = source_bytes[fixture]
        require(source.isascii() and b"\t" not in source, fixture)
        offset = sum(map(len, source.splitlines(keepends=True)[:line - 1])) + column - 1
        require(offset == error["byte_offset"], fixture)
        require(result["message"]["text"] == error["raw_message"], fixture)
        locations = []
        for location in result["locations"]:
            physical = location["physicalLocation"]
            require(physical["artifactLocation"]["uri"] == f'file://{fixtures[fixture]["source"]}', fixture)
            region = physical["region"]
            require(region["startLine"] == region.get("endLine", region["startLine"]) == line, fixture)
            start, end = region["startColumn"], region["endColumn"]
            locations.append({
                "region": region, "source_slice": source.splitlines()[line - 1][start - 1:end - 1].decode(),
                "matches_text_point": start == end == column,
            })
        point, = [item for item in locations if item["matches_text_point"]]
        start = locations[0]["region"]
        require((start["startLine"], start["startColumn"]) == (reported[0]["line"], reported[0]["col"]), fixture)
        differences.append({
            "tool": tool, "fixture": fixture, "source": str(local_path(fixtures[fixture]["source"])),
            "source_sha256": fixtures[fixture]["sha256"], "column_kind": run["columnKind"],
            "text": {"line": line, "column": column, "byte_offset": offset, "token": chr(source[offset])},
            "locations_in_order": locations, "sarif_point": point["region"],
            "historical_first_region_position": [start["startLine"], start["startColumn"]],
        })
    reconstructed = {
        (r["tool"], r["fixture"], *r["historical_first_region_position"], r["text"]["line"], r["text"]["column"])
        for r in differences
    }
    recorded = {
        (r["tool"], r["fixture"], *r["structured"][0], *r["text"][0])
        for r in previous["structured_coordinate_differences"]
    }
    require(reconstructed == recorded, "Historical coordinate discrepancy set differs")
    return differences


def review_items(plan, fixtures, groups):
    blind_data = (ARCHIVE / "blind_review.csv").read_bytes()
    manifest = read("review_manifest.json")
    require(digest(blind_data) == manifest["blind_sheet"]["sha256"], "Blind sheet hash mismatch")
    blind = list(csv.DictReader(blind_data.decode("utf-8-sig").splitlines()))
    require([item["id"] for item in blind] == manifest["review_ids"], "Review ordering")
    result = read("content_results.json")
    result_by_id = {item["id"]: item for item in result["rows"]}
    require(set(result_by_id) == set(manifest["review_ids"]), "Content ID mismatch")

    details = []
    objects = defaultdict(list)
    accounted = set()
    for item in blind:
        record = result_by_id[item["id"]]
        fixture = fixtures[record["fixture"]]
        require(item["source_sha256"] == fixture["sha256"], item["id"])
        require(item["source_path"] == str(local_path(fixture["source"])), item["id"])
        require(not any(item[field] for field in HUMAN_FIELDS), item["id"])
        key, = [
            key for key, observations in groups.items()
            if key[:2] == (record["tool"], fixture["sha256"])
            and observations[0][0]["process"]["command"] == json.loads(item["arguments"])
            and observations[0][0]["process"]["stderr"].rstrip().replace("\n", "\\n") == item["raw_diagnostic"]
        ]
        require(key not in accounted, item["id"])
        accounted.add(key)
        result = record["content"]
        snapshot = plan["content"].get(fixture["source"])
        target = result.get("target")
        subject = target or fixture["id"]
        identities = (fixture["sha256"], subject)
        objects[identities].append(item["id"])
        details.append({
            "id": item["id"], "semantic_object": subject, "source_sha256": fixture["sha256"],
            "compiler": item["compiler"], "clause": item["clause"],
            "matrix_observations": len(groups[key]), "physical_byte_offset": key[2],
            "developer_frozen_evidence": snapshot,
            "public_frozen_expectation": fixture.get("independent_expectation"),
            "automated": result, "independent_review_status": "PENDING",
        })
    require(accounted == set(groups), "Blind sheet does not cover unique diagnostics")
    return blind_data, details, [
        {"source_sha256": sha, "semantic_object": obj, "observation_ids": ids}
        for (sha, obj), ids in objects.items()
    ]


def audit():
    plan = read("frozen_plan.json")
    matrix_inputs = read("matrix_inputs.json")
    previous = read("summary.json")
    require(matrix_inputs["plan_sha256"] == digest((ARCHIVE / "frozen_plan.json").read_bytes()), "Plan hash")
    fixtures = {row["id"]: row for row in matrix_inputs["fixtures"]}
    require(len(fixtures) == len(matrix_inputs["fixtures"]), "Duplicate fixture ID")
    source_bytes = {}
    for fixture, item in fixtures.items():
        data = (ROOT / local_path(item["source"])).read_bytes()
        require(digest(data) == item["sha256"], fixture)
        source_bytes[fixture] = data
    require(len({item["sha256"] for item in fixtures.values()}) == len(fixtures), "Duplicate source hash")

    text = read("text_receipts.json")
    matrix = {(r["tool"], r["id"], r["opt"], r["mode"]): r for r in text}
    require(len(matrix) == len(text), "Duplicate run")
    require(set(matrix) == set(product(plan["tools"], fixtures, plan["opts"], plan["modes"])), "Incomplete matrix")
    groups, cells = defaultdict(list), defaultdict(list)
    for row in text:
        key = row["tool"], row["opt"], row["mode"]
        cells[key].append(row)
        item = fixtures[row["id"]]
        proc = row["process"]
        require((row["origin"], row["role"]) == (item["origin"], item["role"]), row["id"])
        require(proc["command"][:5] == [plan["tools"][row["tool"]]["path"], *plan["flags"], row["mode"], row["opt"]], row["id"])
        require(item["source"] in proc["command"], row["id"])
        require(proc["returncode"] in {0, 1} and proc["exception"] is None, row["id"])
        require(bool(row["errors"]) == (proc["returncode"] == 1), row["id"])
        require(bool(row["object_sha256"]) == (row["mode"] == "-c" and proc["returncode"] == 0), row["id"])
        for error in row["errors"]:
            require(error["severity"] in {"error", "fatal error"}, row["id"])
            require(error["diagnostic_category"] != "unknown" or row["strict"]["status"] != "NORMAL", row["id"])
            groups[diagnostic_key(row, error, fixtures)].append((row, error))

    format_rows = read("format_calibration.json")
    format_ids = {item["id"] for item in fixtures.values() if item["role"] == "variant" and item["origin"] == "fixed_regression"}
    require({(r["tool"], r["id"]) for r in format_rows} == set(product(plan["tools"], format_ids)), "Structured calibration coverage")
    admission = [(tool, r["fixture"]["id"], proc) for r in read("corpus.json")["rows"]
                 for tool, proc in r["admission"].items()]
    require(all(fixtures[fixture]["origin"] == "new_legal_corpus" and proc["returncode"] == 0
                for _, fixture, proc in admission), "Corpus admission")
    require((len(text), len(format_rows), len(admission), len(text) + len(format_rows) + len(admission))
            == tuple(previous[k] for k in ("text", "structured", "admission", "total_compiler_runs")), "Receipt totals")
    differences = coordinate_review(format_rows, matrix, fixtures, source_bytes, previous)
    blind_data, details, semantic_objects = review_items(plan, fixtures, groups)
    catalog = {
        row["record_id"]: row
        for row in map(json.loads, (EVIDENCE / "stage8a/historical_bug_catalog.jsonl").read_text().splitlines())
    }
    publics = {}
    for item in fixtures.values():
        if item["origin"] != "public_snapshot":
            continue
        ident = item["id"]
        meta = ROOT / local_path(item["source"]).with_name("source.json")
        metadata = json.loads(meta.read_bytes())
        require(metadata["original_trigger_sha256"] == item["sha256"], ident)
        historical = catalog[ident]
        require(historical["original_trigger_sha256"] == item["sha256"], ident)
        publics[ident] = {
            "source": str(local_path(item["source"])), "source_sha256": item["sha256"],
            "stage8a": metadata, "frozen_expectation": item["independent_expectation"],
            "stage8a_evaluation": {
                key: historical[key] for key in (
                    "reported_actual_diagnostic", "affected_versions", "affected_version_reproduced",
                    "fixed_versions", "fixed_version_verified", "reproduction_status",
                    "independent_semantic_evidence", "standard_clause", "root_cause_evidence_level",
                )
            },
            "tools": {
                tool: counts([r for r in text if r["id"] == ident and r["tool"] == tool])
                for tool in plan["tools"]
            },
            "diagnostic_groups": [
                {"tool": k[0], "primary": records[0][1], "stderr_example": records[0][0]["process"]["stderr"],
                 "configs": [[r["opt"], r["mode"]] for r, _ in records]}
                for k, records in groups.items() if k[1] == item["sha256"]
            ],
        }
    def outcome(row):
        return (row["process"]["returncode"], row["strict"]["status"],
                tuple((d["severity"], d["diagnostic_category"], d["line"], d["column"], d["raw_message"])
                      for d in row["errors"]))

    variable_outcomes = [
        [tool, fixture] for tool, fixture in product(plan["tools"], fixtures)
        if len({outcome(matrix[tool, fixture, opt, mode])
                for opt, mode in product(plan["opts"], plan["modes"])}) != 1
    ]
    return {
        "summary.json": {
            "source_counts": {f"{origin}/{role}": n for (origin, role), n in Counter(
                (r["origin"], r["role"]) for r in fixtures.values()).items()},
            "distinct_sources": len(fixtures), "tool_opt_mode_cells": len(cells),
            "tool_source_groups": len(plan["tools"]) * len(fixtures),
            "tool_source_groups_with_different_text_outcomes": variable_outcomes,
            "matrix": counts(text),
            "matrix_per_tool": {tool: counts([r for r in text if r["tool"] == tool]) for tool in plan["tools"]},
            "matrix_cells": [{"tool": t, "optimization": o, "mode": m, **counts(rows)}
                             for (t, o, m), rows in sorted(cells.items())],
            "physical_origin": {origin: counts([r for r in text if r["origin"] == origin])
                                for origin in sorted({r["origin"] for r in fixtures.values()})},
            "structured_calls": len(format_rows), "structured_by_tool": Counter(r["tool"] for r in format_rows),
            "structured_category_counts": {tool: Counter(cat for r in format_rows if r["tool"] == tool for cat in r["categories"])
                                            for tool in plan["tools"]},
            "admission_calls": len(admission), "admission_by_tool": Counter(t for t, _, _ in admission),
            "all_recorded_calls": len(text) + len(format_rows) + len(admission),
            "unique_text_diagnostic_groups": len(groups),
            "repeat_text_diagnostics": sum(len(rows) - 1 for rows in groups.values()),
            "source_subject_groups": len(semantic_objects),
            "content_statuses": Counter(r["automated"]["status"] for r in details),
            "independent_labels": 0,
        },
        "public_cases.json": publics,
        "sarif_coordinates.json": differences,
        "developer_review_index.json": {"rows": details, "semantic_objects": semantic_objects},
        "blind_review.csv": blind_data,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A new directory for the audit artifacts")
    args = parser.parse_args()
    artifacts = audit()
    args.output.mkdir()
    for name, value in artifacts.items():
        data = value if isinstance(value, bytes) else (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
        (args.output / name).write_bytes(data)


if __name__ == "__main__":
    main()
