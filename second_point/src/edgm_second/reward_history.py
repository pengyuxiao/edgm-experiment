"""Single-writer, atomically persisted, hash-chained decision/completion journal.

Replay verifies referenced bytes and recomputes rewards; it never recompiles P1.
A process lock belongs to the online driver; concurrent writers are unsupported.
"""
import json
import os
from pathlib import Path
from .source_edit import digest
from .unified_contract import CandidateAction
from .joint_reward import policy,qualify,components
from .unified_execution import checked_oracle


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


def atomic(path,data):
    path=Path(path);temp=path.with_name(path.name+'.tmp')
    with temp.open('wb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)
    fd=os.open(str(path.parent),os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)


class RewardHistory:
    def __init__(self,path,run_id,weight=.8,registry=None):
        self.path=Path(path);self.run_id=run_id;self.policy=policy(weight);self.events=[];self.registry=registry
        self.attempted={};self.succeeded=set();self.consumed=set();self.visits={};self.seen=set();self.failures={};self.records=[]
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                event=json.loads(line);self._validate_event(event);self._apply(event);self.events.append(event)

    def _validate_event(self,event):
        payload={k:v for k,v in event.items() if k!='event_hash'}
        if event['seq']!=len(self.events) or event['prior_hash']!=(self.events[-1]['event_hash'] if self.events else None) or digest(canonical(payload))!=event['event_hash']:raise ValueError('JOURNAL_INTEGRITY')
        if event['run_id']!=self.run_id or event['policy']!=self.policy:raise ValueError('RUN_OR_POLICY_MISMATCH')

    def _append(self,kind,payload):
        event=dict(seq=len(self.events),prior_hash=self.events[-1]['event_hash'] if self.events else None,run_id=self.run_id,policy=self.policy,kind=kind,payload=payload)
        event['event_hash']=digest(canonical(event));self._validate_event(event)
        # Validate on independent replay before committing durable state.
        probe=RewardHistory(self.path,self.run_id,self.policy['lambda'],registry=self.registry);probe._apply(event)
        atomic(self.path,b''.join(canonical(e)+b'\n' for e in self.events+[event]))
        self._apply(event);self.events.append(event)

    def preview(self,action):
        return components(self.visits.get(action.semantic_context_signature,0),[],self.seen,self.policy['lambda'])['exploration_reward']

    def begin(self,action,decision):
        if action.action_id in self.attempted:raise ValueError('ACTION_ALREADY_ATTEMPTED')
        self._append('BEGIN',dict(action=action.to_dict(),decision=decision,prior_context_visit_count=self.visits.get(action.semantic_context_signature,0),exploration_preview=self.preview(action)))

    def _record(self,action,round_id,feedback,reference,review):
        valid,sigs,reasons=qualify(feedback,action,self.run_id,review)
        r=dict(schema_version='reward-record-v1',reward_policy_version=self.policy['version'],run_id=self.run_id,round_id=round_id,
            action_id=action.action_id,seed_id=action.seed_id,mr_id=action.mr_id,semantic_context_signature=action.semantic_context_signature,
            feedback_reference=reference,reward_eligible=valid,reward_ineligible_reason=None if valid else reasons,
            prior_context_visit_count=self.visits.get(action.semantic_context_signature,0),evidence_kind='ONLINE_REAL',qualification_notes=reasons,**{'lambda':self.policy['lambda']})
        if valid:r.update(components(r['prior_context_visit_count'],sigs,self.seen,self.policy['lambda']))
        else:r.update(defect_reward=None,exploration_reward=None,joint_reward=None,eligible_anomaly_signatures=[],new_anomaly_signatures=[],repeated_anomaly_signatures=[])
        r['updated_context_visit_count']=r['prior_context_visit_count']+int(valid)
        return r

    def consume(self,action,path,review=None):
        if action.action_id not in self.attempted:raise ValueError('ACTION_NOT_ATTEMPTED')
        if action.action_id in self.consumed:raise ValueError('FEEDBACK_ALREADY_CONSUMED')
        path=Path(path).resolve();feedback=json.loads(path.read_text());review=review or {}
        round_id=self.attempted[action.action_id]['decision']['round_id']
        record=self._record(action,round_id,feedback,str(path),review)
        evidence={}
        if record['reward_eligible']:
            refs=feedback['evidence_references'];oracle=Path(refs['oracle']);w=json.loads(oracle.read_text())
            if digest(oracle.read_bytes())!=refs['oracle_sha256'] or digest(Path(refs['p1']).read_bytes())!=refs['p1_sha256'] or not checked_oracle(action,w,self.registry):raise ValueError('REWARD_ORACLE_CHECK_FAILED')
            artifacts=[oracle,Path(refs['p1']),path.parent/'oracle_before_compilation.json',path.parent/'compilation.json',*[Path(p) for p in refs['raw_outputs'].values()]]
            if self.registry is not None:artifacts.extend([Path(action.admission_reference),Path(action.provenance_reference),Path(action.p0_file),path.parent/'P0_validation.json'])
            for artifact in artifacts:
                evidence[str(artifact.resolve())]=digest(artifact.read_bytes())
        self._append('COMPLETE',dict(action_id=action.action_id,feedback_reference=str(path),feedback_sha256=digest(path.read_bytes()),review=review,reward=record,evidence_hashes=evidence))
        return record

    def _apply(self,event):
        p=event['payload']
        if event['kind']=='BEGIN':
            action=CandidateAction(**p['action'])
            if action.action_id in self.attempted or p['prior_context_visit_count']!=self.visits.get(action.semantic_context_signature,0) or p['exploration_preview']!=self.preview(action):raise ValueError('INVALID_BEGIN')
            self.attempted[action.action_id]=p
        elif event['kind']=='COMPLETE':
            aid=p['action_id']
            if aid not in self.attempted or aid in self.consumed:raise ValueError('DUPLICATE_OR_UNATTEMPTED_COMPLETION')
            path=Path(p['feedback_reference'])
            if digest(path.read_bytes())!=p['feedback_sha256']:raise ValueError('FEEDBACK_BYTES_CHANGED')
            for ref,sha in p['evidence_hashes'].items():
                if digest(Path(ref).read_bytes())!=sha:raise ValueError('EXECUTION_EVIDENCE_CHANGED')
            f=json.loads(path.read_text());action=CandidateAction(**self.attempted[aid]['action'])
            if self.registry is not None and p['evidence_hashes']:
                refs=f['evidence_references'];w=json.loads(Path(refs['oracle']).read_text())
                if not checked_oracle(action,w,self.registry):raise ValueError('REPLAY_ORACLE_CHECK_FAILED')
            actual=self._record(action,self.attempted[aid]['decision']['round_id'],f,str(path),p['review'])
            if actual!=p['reward']:raise ValueError('NONDETERMINISTIC_REWARD_REPLAY')
            self.consumed.add(aid);self.records.append(actual)
            if f['generation_status']=='GENERATED' and f['execution_valid']:self.succeeded.add(aid)
            if actual['reward_eligible']:
                self.visits[action.semantic_context_signature]=actual['updated_context_visit_count'];self.seen.update(actual['eligible_anomaly_signatures'])
            else:self.failures[aid]=actual['reward_ineligible_reason']
        else:raise ValueError('UNKNOWN_JOURNAL_EVENT')

    def snapshot(self):
        return dict(run_id=self.run_id,policy=self.policy,attempted_actions=sorted(self.attempted),succeeded_actions=sorted(self.succeeded),consumed_actions=sorted(self.consumed),
            valid_context_visits=dict(sorted(self.visits.items())),trusted_anomaly_patterns=sorted(self.seen),failures=self.failures,
            pending_actions=sorted(set(self.attempted)-self.consumed),last_event_hash=self.events[-1]['event_hash'] if self.events else None)


def preview_exploration_reward(action,history):return history.preview(action)
