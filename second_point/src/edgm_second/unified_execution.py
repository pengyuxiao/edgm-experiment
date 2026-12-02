"""One online entry: frozen MR -> persisted Oracle -> compile -> TestFeedback."""
import difflib
import json
from pathlib import Path
import time
from .active_run import save
from .unified_contract import MRRegistry,CandidateAction
from .source_edit import digest
from .seeds import validate_seed
from .environment import run_process
from .diagnostic_parser import parse,VERSIONS
from .diagnostic_comparison import compare
from .test_feedback import make_feedback,diagnostic_fingerprint


def read(p):return json.loads(Path(p).read_text())


def checked_oracle(action,w,registry=None):
    registry=registry or MRRegistry()
    if w['mr_id']!=action.mr_id or w['p0_sha256']!=action.p0_sha256:raise ValueError('ACTION_ORACLE_IDENTITY')
    provenance=read(action.provenance_reference)
    registry.bind_provenance(action,provenance)
    if w['s_sha256']!=provenance['s_sha256'] or provenance.get('seed_id',Path(w['s_file']).stem)!=action.seed_id:raise ValueError('ACTION_SEED_IDENTITY')
    return registry.replay(w)


def inspect_process(action,w,processes,env,references,registry=None):
    registry=registry or MRRegistry();view=registry.view(w);sources={str(Path(w['p1_file']).resolve()):Path(w['p1_file']).read_bytes()}
    observations={};comparisons={}
    for c,p in processes.items():
        obs=parse(p,c,env['compilers'][c]['expected_version'],references[c],sources,view['identifiers'],rule_set=view.get('diagnostic_rule_set'),semantic_context=view.get('diagnostic_contexts'))
        observations[c]=obs;comparisons[c]=compare(view,obs)
    return view,observations,comparisons


def online(action,folder,env,profile,run_id,history=None,runner=run_process,evidence_kind='ONLINE_REAL',registry=None):
    if runner is not run_process and evidence_kind!='SYNTHETIC_FIXTURE':raise ValueError('INJECTED_RUNNER_REQUIRES_SYNTHETIC_IDENTITY')
    folder=Path(folder);folder.mkdir();p1=folder/'P1.c';registry=registry or MRRegistry();w=None
    references=dict(directory=str(folder),oracle=str(folder/'Oracle.json'));generation='GENERATION_FAILED'
    try:
        admission=validate_seed(action.p0_file,env);save(folder/'P0_validation.json',admission)
        if admission['status']!='valid':raise ValueError('P0_ADMISSION_FAILED')
        w,data=registry.generate(action,p1,env['runtime']['path'],profile,admission,read(action.provenance_reference))
        if data is None:raise ValueError('NO_APPLICABLE_MR')
        p1.write_bytes(data);save(folder/'Oracle.json',w);oracle_hash=digest((folder/'Oracle.json').read_bytes())
        checked_oracle(action,w,registry);generation='GENERATED'
        save(folder/'oracle_before_compilation.json',dict(time_ns=time.time_ns(),oracle_sha256=oracle_hash,replay=True,persisted_before_P1_compilation=True))
        (folder/'P0_to_P1.diff').write_text(''.join(difflib.unified_diff(Path(action.p0_file).read_text().splitlines(True),data.decode().splitlines(True),fromfile=action.p0_file,tofile=str(p1))))
    except Exception as exc:
        feedback=make_feedback(action,run_id,evidence_kind,None,{}, {},references,False,generation,detail=f'{type(exc).__name__}: {exc}')
        save(folder/'TestFeedback.json',feedback);return feedback
    # Fixed contract; only this P1 is compiled. No compiler input to Oracle generation.
    processes={};rawrefs={}
    for c,identity in env['compilers'].items():
        cmd=[identity['path'],'-std=c11','-fsyntax-only','-w','-I',env['runtime']['path'],str(p1.resolve())]
        process=runner(cmd,20);processes[c]=process
        for stream in ('stdout','stderr'):(folder/f'{c}.{stream}.txt').write_text(process[stream])
        rawrefs[c]=str(folder/f'{c}.stderr.txt')
    save(folder/'compilation.json',processes)
    view,observations,comparisons=inspect_process(action,w,processes,env,rawrefs,registry);reproductions={}
    for c,comparison in comparisons.items():
        if comparison['status']=='NORMAL':continue
        reproductions[c]=[]
        for number in (2,3):
            assert digest(p1.read_bytes())==w['p1_sha256'] and checked_oracle(action,w,registry)
            repeated=runner(processes[c]['command'],20);ref=str(folder/f'{c}.repeat{number}.stderr.txt')
            for stream in ('stdout','stderr'):(folder/f'{c}.repeat{number}.{stream}.txt').write_text(repeated[stream])
            parsed=parse(repeated,c,env['compilers'][c]['expected_version'],ref,{str(p1.resolve()):p1.read_bytes()},view['identifiers'],rule_set=view.get('diagnostic_rule_set'),semantic_context=view.get('diagnostic_contexts'))
            result=dict(process=repeated,parsed=parsed,comparison=compare(view,parsed),diagnostic_fingerprint=diagnostic_fingerprint(parsed))
            save(folder/f'{c}.repeat{number}.json',result);reproductions[c].append(result)
    valid=checked_oracle(action,read(folder/'Oracle.json'),registry) and digest((folder/'Oracle.json').read_bytes())==oracle_hash
    references.update(raw_outputs=rawrefs,p1=str(p1),p1_sha256=w['p1_sha256'],oracle_sha256=oracle_hash)
    feedback=make_feedback(action,run_id,evidence_kind,view,observations,comparisons,references,valid,reproductions=reproductions)
    if history:feedback['history']=history.append(feedback,w['p1_sha256'])
    save(folder/'TestFeedback.json',feedback);return feedback
