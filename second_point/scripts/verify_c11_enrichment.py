"""Accept the independent C11 production profile on a predeclared legal panel."""
import argparse
import gzip
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from edgm_second.environment import PROJECT, inspect_environment, load_config
from edgm_second.source_edit import digest
from prepare_legal_corpus import prepare

PANEL = {
    "signed_shadow": (b"static int value = 7;\nint f(void) { int value = 1; return value; }\n", 17),
    "qualified_typedef": (b"typedef unsigned long Word;\nstatic volatile Word sample = 3;\n"
                          b"int f(void) { return 0; }\n", 31),
    "unavailable": (b"struct Item { int field; };\nstatic struct Item item = {1};\n"
                    b"int f(void) { return item.field; }\n", 57),
}
PAIR = "pair_0003"


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def archived_input():
    root = PROJECT / "evidence/paired_legal_corpus"
    archive = root / "sources.tar.gz"
    expected = json.loads((PROJECT / "evidence/mr_corpus_engineering.json").read_bytes())["archive_sha256"]
    if digest(archive.read_bytes()) != expected:
        raise ValueError("FROZEN_SOURCE_ARCHIVE_CHANGED")
    row, = [r for r in json.loads((root / "pairs.json").read_bytes()) if r["id"] == PAIR]
    with tarfile.open(archive) as tar:
        data = tar.extractfile(row["original"]).read()
    if digest(data) != row["original_sha256"]:
        raise ValueError("FROZEN_CSMITH_SOURCE_CHANGED")
    return data, row


def run(work):
    env = inspect_environment(load_config())
    raw, archived = archived_input()
    fixed = {**PANEL, PAIR: (raw, 109)}
    protocol = {
        "purpose": "Independent C11 production enrichment, no MR planning or variant compilation",
        "panel": {name: {"source_sha256": digest(data), "seed": seed,
                         "expected": "PRESERVATION_UNPROVED" if name == "unavailable" else "ACCEPTED"}
                  for name, (data, seed) in fixed.items()},
        "archived_input": archived,
    }
    plan = work / "panel.json"
    frozen = encode(protocol)
    plan.write_bytes(frozen)
    results = {}
    for name, (data, seed) in fixed.items():
        path, out, repeat = (work / f"{name}-{suffix}.c" for suffix in ("S", "P0", "repeat"))
        path.write_bytes(data)
        first = prepare(path, out, seed, mode="c11-relations", environment=env)
        del first["environment"]
        expected = protocol["panel"][name]["expected"]
        if first["status"] != expected or plan.read_bytes() != frozen or path.read_bytes() != data:
            raise ValueError(f"LEGAL_PANEL_FAILED:{name}:{first.get('reason') or first['status']}")
        if expected == "ACCEPTED":
            second = prepare(path, repeat, seed, mode="c11-relations", environment=env)
            del second["environment"]
            produced = out.read_bytes()
            if (second["status"] != "ACCEPTED" or produced != repeat.read_bytes()
                    or not produced.startswith(data) or first["preservation"] != second["preservation"]):
                raise ValueError(f"LEGAL_PANEL_REPRODUCTION_FAILED:{name}")
            results[name] = dict(S=data.decode(), P0=produced.decode(), first=first, repeat=second)
        else:
            if out.exists() or first.get("reason") != "NO_SUPPORTED_FILE_SCOPE_INTEGER_DEFINITION":
                raise ValueError(f"LEGAL_DECLINE_FAILED:{name}")
            results[name] = dict(S=data.decode(), first=first)
    return {"plan": protocol, "cases": results,
            "toolchains": {name: d["version"] for name, d in env["compilers"].items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    with TemporaryDirectory(prefix="edgm-c11-enrichment-") as folder:
        result = run(Path(folder))
    with args.output.open("xb") as stream:
        stream.write(gzip.compress(encode(result), mtime=0))
    for name, row in result["cases"].items():
        print(name, row["first"]["status"], row["first"].get("reason", row["first"].get("sha256")))
