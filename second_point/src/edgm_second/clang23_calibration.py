"""Bounded text calibration. Historical category rules remain separate."""
import re

from .diagnostic_parser import parse

PROFILE = "clang-23.1.8-8bd1f7f0e771-fixed-text-v1"
ERRORS = {"error", "fatal error"}
PATTERNS = (
    (r"passing '([^']+)' to parameter of incompatible type '([^']+)' \(aka '([^']+)'\)",
     "incompatible_struct_argument", ("actual_type", "parameter_alias", "formal_type")),
    (r"cannot jump from this goto statement to its label",
     "goto_enters_vm_scope", ()),
    (r"pointer to function type '[^']+' \(aka '[^']+'\) may not be 'restrict' qualified",
     "invalid_restrict_type", ()),
    (r"redefinition of '([^']+)'", "tag_redefinition_report", ("tag",)),
    (r"illegal initializer type '([^']+)'", "illegal_initializer_type_report", ("reported_type",)),
    (r"typedef redefinition with different types \('([^']+)' vs '([^']+)'\)",
     "typedef_redefinition_report", ("first_type", "second_type")),
)


def evaluate_receipt(process, compiler, version, source_path, source, expected, *, cwd=None):
    """Compare only facts and anchors frozen for this receipt's exact source."""
    observation = parse(process, compiler, version, "fixed-calibration", {source_path: source}, cwd=cwd)
    supported = (compiler, version) in {("clang", "23.1.8"), ("gcc", "15.1.0")}
    groups, warnings, orphans, unparsed = [], [], [], []
    primary = None
    for diagnostic in observation["diagnostics"]:
        message = diagnostic["raw_message"]
        row = {k: diagnostic[k] for k in ("severity", "file", "line", "column", "byte_offset", "raw_message")}
        row["exact"] = supported and source.isascii() and diagnostic["coordinate_status"] == "EXACT"
        severity = row["severity"]
        line = diagnostic["raw_output_line"]
        if line and not re.match(r"^(?:.*?:\s*)?(?:fatal error|error|warning|note):",
                                 process["stderr"].splitlines()[line-1]):
            unparsed.append(row)
            primary = None
            continue
        if severity in ERRORS:
            row.update(category="UNKNOWN", facts={}, notes=[])
            if supported and compiler == "clang":
                for expression, category, keys in PATTERNS:
                    match = re.fullmatch(expression, message)
                    if match:
                        row["category"] = category
                        row["facts"] = dict(zip(keys, match.groups()))
                        if category == "invalid_restrict_type":
                            row["facts"]["restricted_pointee_is_function"] = True
                        break
            groups.append(row)
            primary = row
        elif severity == "warning":
            row["notes"] = []
            warnings.append(row)
            primary = row
        elif severity == "note":
            (primary["notes"] if primary else orphans).append(row)
    for group in groups:
        if (group["category"] == "goto_enters_vm_scope" and
                any(n["raw_message"] == "jump bypasses initialization of variable length array"
                    for n in group["notes"])):
            group["facts"]["goto_enters_vm_scope"] = True
    duplicates = sum(row in groups[:index] for index, row in enumerate(groups))
    rc = process.get("returncode")
    if process["status"] not in ("ok", "nonzero") or rc not in (0, 1) or observation["driver_ice"]:
        capture = "CAPTURE_FAILED"
    elif unparsed:
        capture = "UNKNOWN_CAPTURE"
    elif groups:
        capture = "ERROR_OBSERVED"
    elif rc == 0 and not observation["preamble"]:
        capture = "NO_ERROR_OBSERVED"
    else:
        capture = "UNKNOWN_CAPTURE"
    selected = [row for row in groups if row["category"] == expected.get("category")]
    category = "MATCH" if len(selected) == 1 and capture == "ERROR_OBSERVED" else "UNKNOWN"
    location = content = "UNKNOWN"
    partial_facts = {}
    if category == "MATCH":
        row = selected[0]
        if row["exact"] and row["file"] == source_path and expected.get("anchors"):
            location = "MATCH" if [row["line"], row["column"]] in expected["anchors"] else "MISMATCH"
        facts = expected.get("facts", {})
        partial_facts = {key: ("UNEXPRESSED" if key not in row["facts"] else
                              "MATCH" if row["facts"][key] == value else "MISMATCH")
                         for key, value in facts.items()}
        if facts and facts.keys() <= row["facts"].keys():
            content = "MATCH" if all(row["facts"][key] == value for key, value in facts.items()) else "MISMATCH"
    return dict(profile=PROFILE, capture=capture, category=category, location=location, content=content,
                errors=groups, warnings=warnings, orphan_notes=orphans, duplicate_errors=duplicates,
                preamble=observation["preamble"], unparsed=unparsed, assessed_facts=partial_facts)
