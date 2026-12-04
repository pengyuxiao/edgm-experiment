"""Historical compiler diagnostics, separate from production feedback."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from .context_run import ROOT, write
from .diagnostic_parser import parse
from .environment import run_process
from .stage7c import read

BASE=ROOT/'evidence/stage8a'
KIND='HISTORICAL_DIAGNOSTIC_RUN'
CONTRACT=['-std=c11','-fsyntax-only','-w']
REQUIRED=('record_id','compiler','official_bug_url','report_title','official_status','confirmation_evidence',
          'root_cause_group','source_references','affected_versions','expected_diagnostic','original_trigger_file',
          'original_trigger_sha256','original_compiler_arguments','semantic_constraint_family','diagnostic_defect_category')


def hashfile(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def validate(record):
    if record.get('schema_version')!='historical-diagnostic-bug-v1':
        raise ValueError('HISTORICAL_SCHEMA')
    if any(k not in record for k in REQUIRED) or record['compiler'] not in ('gcc','clang','edgm'):
        raise ValueError('HISTORICAL_FIELDS')
    if not record['record_id'] or not record['root_cause_group']:
        raise ValueError('HISTORICAL_IDENTITY')
    if (record['original_trigger_file'] is None)!=(record['original_trigger_sha256'] is None):
        raise ValueError('SOURCE_IDENTITY')
    if record['original_trigger_sha256'] and not re.fullmatch('[0-9a-f]{64}',record['original_trigger_sha256']):
        raise ValueError('SOURCE_HASH_FORMAT')
    return record


def merge(records):
    groups=defaultdict(list)
    seen=set()
    for record in records:
        validate(record)
        if record['record_id'] in seen:
            raise ValueError('DUPLICATE_RECORD_ID')
        seen.add(record['record_id'])
        groups[record['root_cause_group']].append(record['record_id'])
    return dict(groups)


def positive(record, result):
    """Eligibility is intentionally more restrictive than a matching symptom."""
    return bool(record.get('in_scope') and record.get('confirmation_evidence')
        and record.get('independent_semantic_evidence') and record.get('fix_commit')
        and result.get('evidence_kind')==KIND and result.get('version_binding_verified') is True
        and result.get('mode')=='source_native' and result.get('role')=='historical'
        and result.get('stable_reported_symptom') is True and record.get('current_mr_compatibility')=='EXACT_MECHANISM_COVERED')


def classify(process, diagnostics, expectation):
    if process['status'] not in ('ok','nonzero') or re.search(r'internal compiler error|PLEASE submit a bug report',process['stderr'],re.I):
        return 'TOOL_FAILURE'
    errors=[row['raw_message'] for row in diagnostics if row['severity'] in ('error','fatal error')]
    expected=expectation['normal']
    symptom=expectation.get('symptom_regex')
    normal=expectation.get('normal_regex')
    if expected=='accept':
        if process['returncode']==0 and not errors:
            return 'EXPECTED_NORMAL'
        if symptom and any(re.search(symptom,text,re.I) for text in errors):
            return 'REPORTED_SYMPTOM'
    elif expected=='reject':
        if process['returncode']!=0 and normal and any(re.search(normal,text,re.I) for text in errors):
            return 'EXPECTED_NORMAL'
        if process['returncode']==0 and not errors:
            return 'REPORTED_SYMPTOM'
    elif expected=='diagnostic_difference':
        if normal and any(re.search(normal,text,re.I) for text in errors):
            return 'EXPECTED_NORMAL'
        if symptom and any(re.search(symptom,text,re.I) for text in errors):
            return 'REPORTED_SYMPTOM'
    return 'OTHER_OBSERVATION'


def observe(tool, source, sha, argv, output, expectation):
    if hashfile(source)!=sha:
        raise ValueError('TRIGGER_SHA_CHANGED')
    executable=Path(tool['path'])
    if hashfile(executable)!=tool['sha256']:
        raise ValueError('COMPILER_SHA_CHANGED')
    for path, expected in tool.get('execution_dependencies',{}).items():
        if hashfile(path)!=expected:
            raise ValueError('COMPILER_LIBRARY_SHA_CHANGED')
    command=[*tool.get('prefix',[]),str(executable),*argv,str(source)]
    if output.exists():
        result = read(output / 'result.json')
        if (result['command'] != command or result['source_sha256'] != sha
                or result['tool_sha256'] != tool['sha256'] or result['evidence_kind'] != KIND):
            raise ValueError('REPLAY_IDENTITY_CHANGED')
        for stream in ('stdout', 'stderr'):
            if (output / (stream + '.txt')).read_text() != result[stream]:
                raise ValueError('REPLAY_STREAM_CHANGED')
        return result
    result=run_process(command,20)
    output.mkdir(parents=True,exist_ok=False)
    for stream in ('stdout','stderr'):
        (output/(stream+'.txt')).write_text(result[stream])
    parsed=parse(result,tool['compiler'],tool['version'],str(output/'stderr.txt'),{str(source):source.read_bytes()})
    diagnostics=parsed['diagnostics']
    result.update(evidence_kind=KIND,source_sha256=sha,tool_sha256=tool['sha256'],tool_version=tool['version'],
                  result=classify(result,diagnostics,expectation),diagnostics=diagnostics,
                  historical_only=True,new_defect=False,production_reward_eligible=False)
    write(output/'result.json',result)
    return result


def execute():
    plan=read(BASE/'reproduction_plan.json')
    if plan['catalog_sha256']!=hashfile(BASE/'catalog_preexecution.json'):
        raise ValueError('PREEXECUTION_CATALOG_CHANGED')
    catalog={r['record_id']:validate(r) for r in read(BASE/'catalog_preexecution.json')}
    manifest = BASE / 'historical_toolchain_manifest.json'
    if plan['toolchain_manifest_sha256'] != hashfile(manifest):
        raise ValueError('PREEXECUTION_TOOLCHAIN_CHANGED')
    tools=read(manifest)['tools']
    by_case=defaultdict(list)
    for job in plan['jobs']:
        case=catalog[job['record_id']]
        source=(BASE/case['original_trigger_file']).resolve()
        dest=BASE/'reproduction'/case['record_id']/job['mode']/job['tool']
        execute_result=lambda n:observe(tools[job['tool']],source,case['original_trigger_sha256'],
                                        job['argv'],dest/str(n),case['expected_diagnostic'])
        rows=[execute_result(1)]
        if rows[0]['result']=='REPORTED_SYMPTOM':
            rows.extend(execute_result(i) for i in (2,3))
        fingerprints=[(r['returncode'],r['stdout'],r['stderr']) for r in rows]
        by_case[case['record_id']].append(dict(job,evidence_kind=KIND,result=rows[0]['result'],
              stable_reported_symptom=len(rows)==3 and len(set(fingerprints))==1,
              attempt_count=len(rows),artifact=str(dest.relative_to(BASE)),production_reward_eligible=False))
    for case in catalog.values():
        runs=by_case[case['record_id']]
        case['reproduction_attempts']=runs
        case['affected_version_reproduced']=any(r['role']=='historical' and r['mode']=='source_native'
            and r['version_binding_verified'] and r['stable_reported_symptom'] for r in runs)
        case['fixed_version_verified']=any(r['role']=='fixed' and r['mode']=='source_native'
            and r['result']=='EXPECTED_NORMAL' for r in runs)
        case['historical_training_eligibility']=any(positive(case,r) for r in runs)
        case['reproduction_status']='REPRODUCED_AFFECTED_VERSION' if case['affected_version_reproduced'] else (
            'SYMPTOM_MATCH_VERSION_UNBOUND' if any(r['stable_reported_symptom'] and r['role']=='historical' for r in runs)
            else 'NO_HISTORICAL_SYMPTOM_MATCH' if runs else 'NOT_EXECUTED')
    output=list(catalog.values())
    (BASE/'historical_bug_catalog.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in output))
    write(BASE/'reproduction_summary.json',dict(selected=len(by_case.keys() & {j['record_id'] for j in plan['jobs']}),
        observations=sum(j['attempt_count'] for rows in by_case.values() for j in rows),
        affected_version_reproduced=sum(c['affected_version_reproduced'] for c in output),
        fixed_version_verified=sum(c['fixed_version_verified'] for c in output),
        historical_positives=sum(c['historical_training_eligibility'] for c in output),
        classifications=Counter(c['reproduction_status'] for c in output),new_defects=0))
    for filename, selector in (
        ('current_target_version_comparison.json',lambda r:r['mode']=='strict_c11'),
        ('affected_fixed_comparison.json',lambda r:r['mode']=='source_native')):
        write(BASE/filename,[r for rows in by_case.values() for r in rows if selector(r)])
    (BASE/'diagnostic_evidence.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n'
        for rows in by_case.values() for r in rows))
    write(BASE/'matched_controls.json',[dict(record_id=c['record_id'],kind='version_matched',
          observations=[r for r in c['reproduction_attempts'] if r['mode']=='source_native'])
          for c in output if c['affected_version_reproduced'] and c['fixed_version_verified']])


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase',choices=['run'])
    cli.parse_args()
    execute()
