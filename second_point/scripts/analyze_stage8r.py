"""Matched development-pool comparison and limited diagnostic format checks."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from run_stage8r import BASE, ROOT, ENV, FLAGS, ARMS, legacy, DEFAULT, RULES, read, write, frozen, run_process
from edgm_second.stage7b_seeds import normalized_hash


def rows(name):
    with (BASE / name).open() as src:
        return list(map(json.loads, src))


def native_observations(source):
    options = {'gcc':['-fdiagnostics-format=json','-fmax-errors=1000','-fno-diagnostics-show-caret'],
               'clang':['-ferror-limit=0','-fno-caret-diagnostics','-fno-color-diagnostics','-fdiagnostics-format=sarif']}
    obs, native = {}, {}
    for c, flags in options.items():
        p = run_process([ENV['compilers'][c]['path'], *FLAGS, *flags, str(source)],20)
        obj = legacy.extract_first_json(p['stderr'])
        obs[c] = p
        native[c] = (legacy.parse_gcc_json if c=='gcc' else legacy.parse_clang_sarif)(obj, DEFAULT,RULES)
    return obs, native


def calibrate(row):
    obs, native = native_observations(ROOT / row['reference'] / 'P1.c')
    comparable = all(obs[c]['status'] in ('ok','nonzero') and native[c] for c in obs)
    return dict(action_id=row['action_id'], mr=row['mr'], text=row['legacy'], processes=obs, native_errors=native,
        native='BOTH_REJECT_CONSISTENT' if comparable and legacy.same_errors_doctor(native['gcc'],native['clang'])
               else 'DIFFERENCE' if comparable else 'FORMAT_UNAVAILABLE',
        full_text_errors=row['errors'])


def main():
    a = rows('pilot_observations.jsonl')
    full = rows('full_pool_crosscheck.jsonl')
    pilot = read(BASE / 'pilot_plan.json')
    seeds = {p['seed_id'] for p in pilot['seeds']}
    # Nearest available rule families. Some arms deliberately have no exact analogue.
    families = {'const_and_assignment': ['MR03','MR11'], 'array_and_subscript':['MR05','MR19'],
                'integer_and_record_operands':['MR12','MR26'],'indirect_and_deref':['MR02','MR04','MR07'],
                'scope_related_only':['MR13','MR42','MR43'], 'declaration_compatibility':['MR58']}
    all_mrs = {m for ms in families.values() for m in ms}
    matched = [r for r in full if r['seed_id'] in seeds and r['mr'] in all_mrs]
    normalized = {}
    token_status_conflicts = []
    for row in a:
        if row['generation'] == 'CHANGED':
            data = (BASE / row['artifact'] / 'P1.c').read_bytes()
            sha = normalized_hash(data)
            if sha in normalized and row['legacy'] != normalized[sha]['legacy']:
                token_status_conflicts.append(row['artifact'])
            normalized.setdefault(sha, row)
    format_plan = {}
    for row in full:
        format_plan.setdefault(row['mr'],row)
    frozen(BASE / 'comparison_selection.json',dict(families=families,
           matching='identical seed and nearby rule family; no claim of matched exact mechanism',
           matched_ids=[r['action_id'] for r in matched],
           format_ids=[r['action_id'] for r in format_plan.values()],
           format_selection='first persisted action per MR, selected independently of diagnostics'))
    with ThreadPoolExecutor(max_workers=5) as executor:
        formats = list(executor.map(calibrate, format_plan.values()))
    write(BASE / 'format_checks.json',formats)
    cases = []
    for sha, row in normalized.items():
        if row['legacy'] not in ('DIFFERENCE','PARSE_INCOMPLETE'):
            continue
        folder = BASE / row['artifact']
        p1 = folder / 'P1.c'
        repeats = {c:[run_process(p['command'],20) for _ in range(2)] for c,p in row['processes'].items()}
        stable = all([x['returncode'],x['stderr']]==[row['processes'][c]['returncode'],row['processes'][c]['stderr']]
                     for c, pair in repeats.items() for x in pair)
        supplemental = None
        disposition = 'TEXT_ADAPTER_LIMIT_OR_DIAGNOSTIC_LIMIT'
        if row['legacy']=='DIFFERENCE' and row['arm']=='add_const_keep_writes_adv':
            supplemental = run_process([ENV['compilers']['clang']['path'], *[f for f in FLAGS if f!='-w'],str(p1)],20)
            disposition = 'SEVERITY_OR_EXTENSION_REVIEW_REQUIRED'
        native_processes, native_errors = native_observations(p1)
        recovery = None
        if row['legacy'] == 'PARSE_INCOMPLETE':
            # Keep warnings suppressed and change only the error limit.
            recovery = run_process([ENV['compilers']['clang']['path'], *FLAGS,
                                    '-ferror-limit=0', str(p1)], 20)
        cases.append(dict(artifact=row['artifact'], original=row['source'], normalized_sha256=sha,
               p1_sha256=row['p1_sha256'], first=row['processes'], errors=row['errors'],
               original_status=row['legacy'], repeats=repeats, stable=stable,
               supplemental_clang_warnings_enabled=supplemental, disposition=disposition,
               native_processes=native_processes, native_errors=native_errors,
               clang_unlimited_text=recovery,
               independent_review=None, confirmed_defect=False))
    write(BASE / 'review_cases.json',cases)
    write(BASE / 'matched_summary.json',dict(
        A_unique_lexical=len(normalized),A_status=Counter(r['legacy'] for r in normalized.values()),
        A_by_arm={arm:Counter(r['legacy'] for r in normalized.values() if r['arm']==arm) for arm in ARMS},
        A_token_group_disagreements=token_status_conflicts,
        BC_count=len(matched),B_legacy=Counter(r['legacy'] for r in matched),
        C_oracle=Counter('/'.join(r['oracle'].values()) for r in matched),
        BC_by_family={k:sum(r['mr'] in ms for r in matched) for k,ms in families.items()},
        formats=Counter(r['native'] for r in formats),
        format_decision_changes=sum(r['native']!=r['text'] for r in formats),
        stable_cases=sum(x['stable'] for x in cases), pending_review=len(cases),confirmed=0))


if __name__=='__main__':
    main()
