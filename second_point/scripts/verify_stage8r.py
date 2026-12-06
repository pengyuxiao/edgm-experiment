"""Check protected baseline bytes and summarize stable pilot differences."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import difflib
import re
import subprocess

from run_stage8r import BASE, ROOT, REPO, read, write, hashfile
from edgm_second.environment import inspect_environment, load_config

BASELINE='876a59a038d1ae29ebccf16761315be9d4ccce62'


def protection():
    prior = read(ROOT / 'evidence/stage8b/before_hashes.json')
    def matched(item):
        path, expected = item
        candidate = REPO / path
        return path if (hashfile(candidate) if candidate.is_file() else None)!=expected else None
    with ThreadPoolExecutor(5) as pool:
        changed = sorted(x for x in pool.map(matched, prior.items()) if x)
    head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip()
    tracked_status = subprocess.check_output(['git','diff','--name-only',BASELINE,'--'],
                                           cwd=REPO,text=True).splitlines()
    unexpected = sorted(set(tracked_status) - {p for p,h in prior.items() if h is None})
    env=inspect_environment(load_config())
    assert all(v['status']=='ok' for v in env['compilers'].values())
    assert '18.1.3' in str(env['libclang'])
    write(BASE/'environment_snapshot.json',dict(baseline=head, environment=env,
         python_sha256=hashfile(Path(__import__('sys').executable).resolve()),
         partition_sha256=hashfile(ROOT/'evidence/stage7b/seed_pool_partition.json')))
    write(BASE/'readonly_check.json',dict(passed=head==BASELINE and not changed and not unexpected,
          checked_against_stage8b_preexecution_hashes=len(prior),changed=changed,
          unexpected_git_baseline_changes=unexpected,preexisting_deletions=tracked_status,
          reserve_seed_executions=0,llm_calls=0))
    if head!=BASELINE or changed or unexpected:
        raise ValueError('PROTECTED_BASELINE_CHANGED')


def review():
    cases=read(BASE/'review_cases.json')
    out=[]
    for case in cases:
        p1=BASE/case['artifact']/'P1.c'
        source=Path(case['original'])
        old=source.read_text().splitlines(keepends=True)
        new=p1.read_text().splitlines(keepends=True)
        diff=''.join(difflib.unified_diff(old,new,fromfile=str(source),tofile=str(p1)))
        gcc_lines={d['line'] for d in case['errors']['gcc']}
        warning_case=case['supplemental_clang_warnings_enabled']
        warnings={}
        if warning_case:
            for line in warning_case['stderr'].splitlines():
                m=re.search(r':(\d+):(\d+): warning: (.*)',line)
                if m and int(m[1]) in gcc_lines and '[-Wincompatible-pointer-types-discards-qualifiers]' in m[3]:
                    warnings[int(m[1])]=m[3]
        all_targets_warned=bool(gcc_lines) and set(warnings)==gcc_lines
        reason='SEVERITY_CONFIRMED_WARNINGS_ENABLED' if all_targets_warned else (
               'UNLOCATED_CLANG_ERROR_LIMIT' if warning_case is None else 'INCOMPLETE_SEVERITY_EVIDENCE')
        out.append(dict(artifact=case['artifact'],p1_sha256=case['p1_sha256'],diff=diff,
                        gcc_error_lines=sorted(gcc_lines),clang_warning_messages=warnings,
                        stable=case['stable'],auxiliary_disposition=reason,
                        c11_rule='6.5.16.1p1 and 6.7.9p11, diagnostic per 5.1.1.3p1' if all_targets_warned else
                                 '6.2.1 and 6.5.1 scope/identifier; termination differs by error limit',
                        confirmed_defect=False,independent_reviewer=None))
    write(BASE/'auxiliary_semantic_review.json',dict(cases=out,
        counts=Counter(x['auxiliary_disposition'] for x in out),confirmed_defects=0,
        interpretation='These are tool/audit observations and auxiliary semantic analysis. Independent reviewer fields remain empty.'))


if __name__=='__main__':
    review()
    protection()
