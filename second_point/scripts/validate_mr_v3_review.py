"""Record this MR V3 review and four fixed extension pairs, without altering earlier evidence."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from edgm_second.source_edit import digest
from mr_v2.test_mr_v3_strict_review import EXTENDED_FIXTURES
from validate_mr_v3 import BASE, encode, fixed_pairs, historical, load, replay_fixed

PREVIOUS = BASE / "mr_v3_validation/results.json"


def review(frozen_extended=None):
    previous = load(PREVIOUS)
    replayed = historical()
    fixed = replay_fixed(previous["fixed_pairs"])
    with TemporaryDirectory(prefix="mr-v3-reviewed-") as directory:
        extended = (fixed_pairs(Path(directory), EXTENDED_FIXTURES) if frozen_extended is None
                    else replay_fixed(frozen_extended))
    all_models = list(replayed["policies"].values()) + [c["policy"] for c in fixed["frozen"]["cases"].values()]
    counts = Counter((q["positions"]["diagnostic_expectation"]["kind"] != "UNKNOWN",
                      bool(q["content"]["facts"])) for q in all_models)
    if len(all_models) != 27:
        raise ValueError("RULE_DENOMINATOR_CHANGED")
    return {
        "scope": "Existing 27 MR V3 rules; no additional registry or version family",
        "baseline_commit": "ac14890e0d0dd6fd68ba429d5ae69ae6e4e72926",
        "previous_validation_sha256": digest(PREVIOUS.read_bytes()),
        "rule_model_coverage": {"total": 27, "position": sum(n for (p, _), n in counts.items() if p),
                                "content": sum(n for (_, c), n in counts.items() if c)},
        "baseline_historical_summary": previous["historical"]["summary"],
        "historical": replayed, "fixed_pairs": fixed, "extended_pairs": extended,
        "independent_accuracy": None, "confirmed_new_defects": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay-extended", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    previous = load(args.replay_extended)["extended_pairs"] if args.replay_extended else None
    result = review(previous)
    with args.output.open("xb") as stream:
        stream.write(encode(result))
