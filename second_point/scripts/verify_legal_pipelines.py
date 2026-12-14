"""Validate the production mode intersection on a frozen, legal-only panel."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from edgm_second.environment import inspect_environment, load_config
from edgm_second.source_edit import digest
from prepare_legal_corpus import prepare
from verify_c11_enrichment import encode

PANEL = {
    "shadowed": (177, b"#include <stdint.h>\nstatic int g_value = 5;\n"
                 b"int read_value(void)\n{\n    int g_value = 2;\n    return g_value;\n}\n"),
    "qualified_alias": (221, b"#include <stdint.h>\ntypedef unsigned long Word;\n"
                        b"static volatile Word g_count = 4;\n"
                        b"int read_count(void)\n{\n    uint8_t byte = 1;\n    return byte;\n}\n"),
    "no_eligible_object": (302, b"#include <stdint.h>\nstruct Item { int n; };\n"
                           b"static struct Item item = {3};\n"
                           b"int read_item(void)\n{\n    int n = item.n;\n    return n;\n}\n"),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def added_features(preservation):
    before = Counter(preservation["input"]["counts"])
    return dict(Counter(preservation["candidate"]["counts"]) - before)


def run(work, config):
    env = inspect_environment(load_config(config))
    protocol = {
        "purpose": "Legal C11 production modes and publication only",
        "config_sha256": digest(config.read_bytes()),
        "panel": {name: {"source_sha256": digest(data), "seed": seed,
                         "cases": {"combined": 1} if name == "no_eligible_object"
                         else {"force-all": 1, "c11-relations": 1, "combined": 2}}
                  for name, (seed, data) in PANEL.items()},
    }
    seal = encode(protocol)
    path = work / "protocol.json"
    path.write_bytes(seal)
    results = {}
    for name, (seed, data) in PANEL.items():
        source = work / f"{name}-S.c"
        source.write_bytes(data)
        observations, outputs = {}, {}
        scheduled = protocol["panel"][name]["cases"]
        for mode, repeats in scheduled.items():
            observations[mode] = []
            for index in range(repeats):
                require(path.read_bytes() == seal and source.read_bytes() == data, "FROZEN_LEGAL_PANEL_CHANGED")
                output = work / f"{name}-{mode}-{index}.c"
                record = prepare(source, output, seed, strict=True, environment=env, mode=mode)
                record.pop("environment", None)
                observations[mode].append(record)
                if name == "no_eligible_object":
                    require(record["status"] == "STAGE_REJECTED" and record["failed_stage"] == "c11-relations"
                            and record["stages"][0]["status"] == "ACCEPTED"
                            and record["stages"][1]["reason"] == "NO_SUPPORTED_FILE_SCOPE_INTEGER_DEFINITION"
                            and not output.exists(), "FAILED_STAGE_PUBLISHED_OUTPUT")
                    continue
                require(record["status"] == "ACCEPTED" and source.read_bytes() == data,
                        f"LEGAL_MODE_REJECTED:{name}:{mode}:{record}")
                produced = output.read_bytes()
                require(digest(produced) == record["sha256"], "PUBLISHED_SOURCE_IDENTITY_MISMATCH")
                if mode in outputs:
                    require(outputs[mode] == produced, "NONDETERMINISTIC_PIPELINE")
                outputs[mode] = produced
                record["feature_growth"] = added_features(record)
        if name != "no_eligible_object":
            single_00 = observations["force-all"][0]
            single_c11 = observations["c11-relations"][0]
            first, second = observations["combined"][0]["stages"]
            require(first["sha256"] == single_00["sha256"]
                    and second["input"]["sha256"] == first["sha256"]
                    and outputs["combined"].startswith(outputs["force-all"])
                    and outputs["c11-relations"].startswith(data)
                    and second["preservation"]["bound_object"]["canonical_type"]
                    == single_c11["preservation"]["bound_object"]["canonical_type"]
                    and second["preservation"]["bound_object"]["name"]
                    == single_c11["preservation"]["bound_object"]["name"],
                    "COMBINED_SOURCE_OR_BINDING_DRIFT")
        results[name] = {"S": data.decode(), "legal_outputs": {k: v.decode() for k, v in outputs.items()},
                         "records": observations}
    return {"protocol": protocol, "protocol_sha256": digest(seal), "results": results,
            "environment": env}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists(), "OUTPUT_ALREADY_EXISTS")
    with TemporaryDirectory(prefix="edgm-legal-pipeline-") as folder:
        result = run(Path(folder), args.config)
    with args.output.open("xb") as stream:
        stream.write(gzip.compress(encode(result), mtime=0))
    for name, case in result["results"].items():
        print(name, {mode: [r["status"] for r in rows] for mode, rows in case["records"].items()})
