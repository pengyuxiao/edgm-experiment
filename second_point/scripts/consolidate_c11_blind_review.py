"""Build one blind diagnostic review sheet from three frozen archives."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import re

from build_c11_legal_corpus import E, OUT, ROOT, checked, read, save

STAGE12 = E / "stage12_diagnostic_benchmark"
STAGE13 = E / "stage13_independent_evaluation"
FOLLOWUP = E / "c11_followup"
FOLLOWUP_REVIEW = E / "c11_followup_review"
POSITION = re.compile(r"^(.+):(\d+):(\d+): (error|fatal error): (.*)$", re.MULTILINE)
FIELDS = ("category_label", "independent_category", "position_label", "independent_line_column",
          "content_label", "rationale", "reviewer", "disagreement")
VERSIONS = {"gcc13": "GCC 13.3.0", "gcc15": "GCC 15.1.0",
            "clang18": "Clang 18.1.3", "clang22": "Clang 22.1.0"}
QUESTIONS = {
    "MR04": "一元解引用的实际操作数及类型是什么？",
    "MR05": "逐层下标的基底和索引具有什么类型，诊断指向哪一级？",
    "NATIVE05": "原生数组的实际声明和逐级下标类型是什么？",
    "MR03": "聚合赋值左侧及其递归成员具有什么限定符？",
    "MR07": "被调用函数和实参、形参各绑定到什么声明或类型？",
    "MR35": "消息对位域宽度和声明类型的陈述是什么？",
    "MR37": "sizeof 的操作数绑定到哪个成员，它具有什么字段属性？",
    "MR31": "静态断言的表达式具有什么常量表达式属性？",
    "MR22": "控制表达式和各关联项的类型分别是什么？",
    "MR13": "检查跳转源和目标的作用域以及声明的类型。",
    "MR19": "检查重声明的实体、类型和各层数组界限。",
    "clang-28814": "显式初始化形式与其原子声明类型分别适用哪些规则？",
    "clang-39272": "诊断及附注引用的标签分别出现在哪些作用域？",
}
PUBLIC_RULES = {"clang-28814": "6.2.5; 6.7.2.4; 6.7.9; 7.17.2.1",
                "clang-39272": "6.2.1; 6.7.2.3"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_sheet(path, manifest):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        data = list(csv.DictReader(stream))
    checked(path, manifest["blind_sheet"]["sha256"])
    if [row["id"] for row in data] != manifest["review_ids"]:
        raise ValueError("Frozen blind IDs changed")
    if any(row.get(k) for row in data for k in ("label", "rationale", "reviewer", "disagreement")):
        raise ValueError("An archive contains reviewer entries; reconcile without discarding them.")
    return data


def receipt_ref(path, selector):
    return {"path": str(path.relative_to(ROOT)), "selector": selector}


def subject_key(source_sha, targets, public):
    if public:
        return (source_sha, "public", public)
    target, = targets
    anchors = target["anchors"]
    expression = target.get("expression") or anchors[0]
    return (source_sha, expression["start_offset"], expression["end_offset"])


def add(groups, *, origin, ident, source, source_sha, targets, public=None, question, clause,
        tool, raw, command, receipt, judgement, build, multiplicity=1):
    path = Path(source)
    if not path.is_absolute():
        path = ROOT / path
    data = checked(path, source_sha)
    diagnostic, = POSITION.findall(raw)
    reported, line, col, severity, message = diagnostic
    if Path(reported).resolve() != Path(command[-1]).resolve() or Path(reported).name != path.name:
        # Stage 13's portable copies are named by digest; the recorded driver still names P1.c.
        if origin != "stage13" or Path(reported).resolve() != Path(command[-1]).resolve():
            raise ValueError(f"Unexpected primary source identity: {ident}")
        checked(reported, source_sha)
    key = subject_key(source_sha, targets, public)
    start = max(int(line) - 4, 0)
    source_lines = data.decode().splitlines()
    excerpt = "\n".join(
        f"{i + 1}: {source_lines[i]}".rstrip()
        for i in range(start, min(int(line) + 3, len(source_lines)))
    )
    new = {
        "tool": tool, "line": int(line), "column": int(col), "severity": severity,
        "message": message, "raw": raw, "command": command,
    }
    observations = groups.setdefault(key, {
        "source_path": str(path.relative_to(ROOT)), "source_sha256": source_sha,
        "n1570": clause, "question": question, "excerpt": excerpt, "observations": {},
    })["observations"]
    # Preserve notes and context. Normalize only CRLF and a missing final newline.
    signature = (tool, sha(raw.replace("\r\n", "\n").strip("\n").encode()))
    observation = observations.setdefault(signature, {**new, "members": []})
    observation["members"].append({
        "archive": origin, "archive_id": ident, "receipt": receipt, "recorded_build": build,
        "archived_command": command, "represented_configurations": multiplicity, "archived_evaluation": judgement,
    })


def stage12(groups):
    frozen = read(STAGE12 / "frozen_benchmark.json")
    results = {r["id"]: r for r in read(STAGE12 / "results.json")["real"]}
    path = E / "stage11_method_validation/observations.json"
    checked(path, frozen["input_hashes"][str(path)])
    observations = read(path)
    plan_path = E / "stage11_method_validation/frozen_evaluation.json"
    checked(plan_path, frozen["input_hashes"][str(plan_path)])
    plan = {(r["id"], r["role"]): r for r in read(plan_path)["items"]}
    controls = []
    for item in frozen["real"]:
        index = item["observation_index"]
        row = observations[index]
        frozen_item = plan[row["id"], row["role"]]
        if frozen_item["sha256"] != item["sha256"] or row["process"]["command"] != item["command"]:
            raise ValueError("Stage 12 source or command mismatch")
        checked(item["source"], item["sha256"])
        if not item["message"]:
            if row["process"]["returncode"] != 0:
                raise ValueError("Stage 12 control failed")
            controls.append({"id": item["id"], "sha256": item["sha256"], "source": item["source"],
                             "receipt": receipt_ref(path, index), "returncode": 0})
            continue
        d, = [d for d in row["observation"]["parsed"]["diagnostics"] if d["severity"] in {"error", "fatal error"}]
        if d["raw_message"] != item["message"]:
            raise ValueError("Stage 12 message mismatch")
        add(groups, origin="stage12", ident=item["id"], source=item["source"], source_sha=item["sha256"],
            targets=frozen_item["oracle"]["targets"], question=QUESTIONS[row["mr"]],
            clause=item["clause"], tool=f"{d['compiler_id'].upper() if d['compiler_id'] == 'gcc' else 'Clang'} {d['compiler_version']}",
            raw=row["process"]["stderr"], command=item["command"], receipt=receipt_ref(path, index),
            judgement={"developer_facts": item["facts"], "developer_labels": item["labels"],
                       "evidence": item["evidence"], "category": d["diagnostic_category"],
                       "comparison": results[item["id"]]}, build={"driver": item["command"][0]})
    return {"acceptance_only": controls, "synthetic_not_used": len(frozen["synthetic"]),
            "public_metadata_not_used_as_content": len(frozen["public"])}


def stage13(groups):
    manifest = read(STAGE13 / "frozen_holdout.json")
    by_source = {r["sha256"]: r for r in manifest["examples"]}
    dev = {r["id"]: r for r in read(STAGE13 / "developer_labels.json")}
    auto = {r["id"]: r for r in read(STAGE13 / "automatic_results.json")["rows"]}
    for item in load_sheet(STAGE13 / "blind_review.csv", manifest):
        sample = by_source[item["source_sha256"]]
        ident = item["id"]
        compiler = item["compiler"].split()[0]
        receipt_path = Path(sample["receipt"]["path"])
        raw = json.loads(checked(receipt_path, sample["receipt"]["sha256"]))[compiler]
        command = json.loads(item["arguments"])
        if raw["stderr"] != item["raw_diagnostic"] or raw["command"] != command:
            raise ValueError("Stage 13 blind row does not match archived receipt")
        add(groups, origin="stage13", ident=ident, source=STAGE13 / item["source_path"],
            source_sha=item["source_sha256"], targets=sample["oracle"]["targets"],
            question=item["question"], clause=item["clause"],
            tool="GCC 15.1.0" if compiler == "gcc" else "Clang 22.1.0",
            raw=raw["stderr"], command=command, receipt=receipt_ref(receipt_path, compiler),
            judgement={"developer": dev[ident], "automatic": auto[ident], "witness": sample["witness"]},
            build={"driver": command[0]})


def followup(groups):
    manifest = read(FOLLOWUP / "review_manifest.json")
    fixtures = {r["id"]: r for r in read(FOLLOWUP / "matrix_inputs.json")["fixtures"]}
    rows = read(FOLLOWUP_REVIEW / "developer_review_index.json")["rows"]
    auto = {r["id"]: r for r in read(FOLLOWUP / "content_results.json")["rows"]}
    evidence = {r["id"]: r for r in rows}
    path = FOLLOWUP / "text_receipts.json"
    receipts = read(path)
    first = {}
    for i, r in enumerate(receipts):
        if r["errors"]:
            first.setdefault(tuple(r["process"]["command"]), (i, r))
    frozen = read(FOLLOWUP / "frozen_plan.json")
    for item in load_sheet(FOLLOWUP / "blind_review.csv", manifest):
        ident = item["id"]
        matched = auto[ident]
        fixture = fixtures[matched["fixture"]]
        index, receipt = first[tuple(json.loads(item["arguments"]))]
        raw = receipt["process"]["stderr"]
        if raw.rstrip().replace("\n", "\\n") != item["raw_diagnostic"]:
            raise ValueError("Follow-up blind row does not match receipt")
        public = fixture["id"] if fixture["origin"] == "public_snapshot" else None
        mr = fixture["id"].split("-")[0]
        add(groups, origin="followup", ident=ident, source=fixture["source"], source_sha=item["source_sha256"],
            targets=fixture["oracle"]["targets"], public=public, question=QUESTIONS[public or mr],
            clause=PUBLIC_RULES[public] if public else item["clause"], tool=VERSIONS[matched["tool"]],
            raw=raw, command=receipt["process"]["command"], receipt=receipt_ref(path, index),
            judgement={"evidence": evidence[ident], "category": receipt["errors"][0]["diagnostic_category"],
                       "comparison": receipt["strict"]},
            build={k: frozen["tools"][matched["tool"]][k] for k in ("path", "sha256")},
            multiplicity=evidence[ident]["matrix_observations"])


def main():
    groups = {}
    exclusions = stage12(groups)
    stage13(groups)
    followup(groups)
    blind, objects, observation_index = [], [], []
    membership = Counter()
    for i, (key, group) in enumerate(groups.items(), 1):
        object_id = f"C{i:03}"
        ids = []
        for obs in group["observations"].values():
            obs_id = f"D{len(blind) + 1:03}"
            ids.append(obs_id)
            members = obs["members"]
            membership.update(r["archive"] for r in members)
            blind.append({
                "object_id": object_id, "observation_id": obs_id,
                **{k: group[k] for k in ("source_path", "source_sha256", "n1570", "question", "excerpt")},
                "compiler": obs["tool"], "observed_position": f"{obs['line']}:{obs['column']}",
                "command_json": json.dumps(obs["command"], ensure_ascii=False),
                "raw_diagnostic": obs["raw"],
                **dict.fromkeys(FIELDS, ""),
            })
            observation_index.append({"observation_id": obs_id, "object_id": object_id, "members": members})
        objects.append({"object_id": object_id, "source_sha256": group["source_sha256"],
                        "target_identity": key[1:], "observations": ids})
    with (OUT / "unified_blind_review.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=blind[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(blind)
    save(OUT / "developer_review_crosswalk.json", {
        "objects": objects, "observations": observation_index, "excluded": exclusions,
        "archive_memberships": membership,
        "unique_source_objects": len(objects), "unique_version_message_observations": len(blind),
        "cross_archive_duplicate_rows_combined": sum(membership.values()) - len(blind),
        "independent_labels": 0,
        "blind_sha256": sha((OUT / "unified_blind_review.csv").read_bytes()),
        "dedup_scope": "Source digest + frozen expression range (or documented public issue). Within each object, recorded compiler version + full stderr fingerprint; exact overlaps are equivalent review material, not proof of identical compiler binaries.",
    })


if __name__ == "__main__":
    main()
