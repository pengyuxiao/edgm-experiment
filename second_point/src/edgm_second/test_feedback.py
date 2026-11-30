"""Versioned pattern identity, isolated sequential history, no reward formula."""
import json
from pathlib import Path
from .source_edit import digest
from .diagnostic_comparison import EXECUTION_FAILURES

SIGNATURE_VERSION='anomaly-pattern-v2'


def pattern_signature(view,observation,comparison):
    errors=[d for d in observation['diagnostics'] if d['severity'] in ('error','fatal error')]
    # No absolute coordinates, artifact names, source hashes or target IDs.
    relations=[]
    for item in comparison.get('relations',[]):
        normalized=[]
        for r in item['relations']:
            relation={k:v for k,v in r.items() if k!='target_id'}
            # Exact token roles supersede name-length-dependent distances.
            # Cross-line byte distances are layout, not semantic identity.
            if r['anchor_roles'] or r['line_relation']!='same':relation.pop('byte_delta',None)
            normalized.append(relation)
        relations.append(normalized)
    payload=dict(version=SIGNATURE_VERSION,compiler=observation['compiler_id'],compiler_version=observation['compiler_version'],
        mr_id=view['mr_id'],constraint_category=view['category'],dependency_type=view['dependency_type'],dependency_facts=view.get('dependency_facts',{}),
        anomaly_types=sorted(comparison['anomaly_types']),expected_categories=sorted(t['category'] for t in view['targets']),
        observed=[dict(severity=d['severity'],category=d['diagnostic_category'],message=d['normalized_message'],parse_status=d['parse_status']) for d in errors],
        location_relations=relations)
    return dict(signature=digest(json.dumps(payload,sort_keys=True).encode()),payload=payload,
        meaning='preliminary diagnostic pattern, not a shared defect root cause')


class AnomalyHistory:
    def __init__(self,path,run_id,evidence_kind):
        self.path=Path(path);self.run_id=run_id;self.kind=evidence_kind
        if self.path.exists():
            self.data=json.loads(self.path.read_text())
            if (self.data['run_id'],self.data['evidence_kind'])!=(run_id,evidence_kind):raise ValueError('HISTORY_RUN_ISOLATION')
        else:self.data=dict(schema_version='history-v1',run_id=run_id,evidence_kind=evidence_kind,steps=[],patterns={},source_hashes={})

    def query(self,signature,reward_eligible_only=False):
        rows=list(self.data['patterns'].get(signature,[]))
        return [r for r in rows if r.get('reward_eligible',False)] if reward_eligible_only else rows

    def append(self,feedback,p1_sha256):
        if (feedback['run_id'],feedback['evidence_kind'])!=(self.run_id,self.kind):raise ValueError('HISTORY_EVIDENCE_ISOLATION')
        step=len(self.data['steps']);seen={s:bool(self.query(s)) for s in feedback['anomaly_signatures']}
        duplicate=p1_sha256 in self.data['source_hashes']
        for s in seen:self.data['patterns'].setdefault(s,[]).append(dict(step=step,action_id=feedback['action_id'],
            reward_eligible=feedback.get('reward_eligible',False),review_status=feedback.get('review_status')))
        self.data['source_hashes'].setdefault(p1_sha256,[]).append(step)
        self.data['steps'].append(dict(step=step,action_id=feedback['action_id'],seen_before=seen,source_duplicate=duplicate))
        self.path.write_text(json.dumps(self.data,ensure_ascii=False,indent=2))
        return dict(step=step,pattern_seen_before=seen,source_duplicate=duplicate,
            root_cause_identity='not inferred',history_run_id=self.run_id)


def reviewed_status(record,status,basis=None):
    allowed={'REVIEW_REQUIRED','REPRODUCIBLE_CANDIDATE','NOT_REPRODUCIBLE','TOOL_OR_ORACLE_ISSUE','EXPECTED_COMPILER_BEHAVIOR','CONFIRMED_DEFECT'}
    if status not in allowed:raise ValueError('UNKNOWN_REVIEW_STATUS')
    if status=='CONFIRMED_DEFECT' and record.get('evidence_status')=='SYNTHETIC_FIXTURE':raise ValueError('SYNTHETIC_IS_NOT_REAL_DEFECT_EVIDENCE')
    if status=='CONFIRMED_DEFECT' and not (basis and basis.get('reviewed') is True and basis.get('analyst') and basis.get('analysis') and basis.get('evidence_reference')):
        raise ValueError('CONFIRMATION_REQUIRES_REVIEWED_EVIDENCE')
    return dict(record,review_status=status,review_basis=basis,confirmed_defect=status=='CONFIRMED_DEFECT')


def make_feedback(action,run_id,kind,view,observations,comparisons,references,oracle_valid=True,generation_status='GENERATED',reproductions=None,detail=None):
    reproductions=reproductions or {};anomalies=[];signatures=[];ineligible=[]
    if kind!='ONLINE_REAL':ineligible.append(kind+'_NOT_ONLINE_REWARD_DATA')
    if not oracle_valid:ineligible.append('ORACLE_INVALID')
    if generation_status!='GENERATED':ineligible.append(generation_status)
    if set(comparisons)!={'gcc','clang'}:ineligible.append('MISSING_COMPILER_OBSERVATION')
    for c,comparison in comparisons.items():
        codes=comparison['anomaly_types']
        if not codes:continue
        obs=observations[c];rep=reproductions.get(c,[])
        stable=len(rep)==2 and all(r['comparison']==comparison and r['diagnostic_fingerprint']==diagnostic_fingerprint(obs) for r in rep)
        tool_issue=bool(set(codes)&EXECUTION_FAILURES) or bool(comparison.get('unknown_categories'))
        status='TOOL_OR_ORACLE_ISSUE' if tool_issue else 'REPRODUCIBLE_CANDIDATE' if stable else 'NOT_REPRODUCIBLE' if len(rep)==2 else 'REVIEW_REQUIRED'
        pattern=pattern_signature(view,obs,comparison) if view else None
        if pattern:signatures.append(pattern['signature'])
        evidence_id=references.get('fixture_input') or references.get('directory') or references.get('raw_outputs',{}).get(c)
        record=dict(anomaly_id=digest(json.dumps([run_id,action.action_id,c,codes,pattern['signature'] if pattern else None,evidence_id],sort_keys=True).encode()),compiler_id=c,compiler_version=obs['compiler_version'],
            action_id=action.action_id,mr_id=action.mr_id,oracle_reference=references.get('oracle'),expected_diagnostics=view['targets'] if view else [],
            observed_diagnostics=obs['diagnostics'],anomaly_types=codes,evidence_status=kind,
            reproduction_status='STABLE_THREE_OBSERVATIONS' if stable else 'UNSTABLE' if len(rep)==2 else 'NOT_REPEATED',
            review_status=status,signature=pattern,confirmed_defect=False)
        anomalies.append(record)
        if tool_issue:ineligible.append(c+':INVALID_OR_UNPARSED_EXECUTION')
        elif not stable:ineligible.append(c+':ANOMALY_NOT_STABLE')
    return dict(schema_version='test-feedback-v1',run_id=run_id,evidence_kind=kind,action_id=action.action_id,seed_id=action.seed_id,
        p0_id=action.p0_id,mr_id=action.mr_id,semantic_context_signature=action.semantic_context_signature,generation_status=generation_status,
        oracle_valid=oracle_valid,execution_valid=bool(comparisons) and all(x['execution_valid'] for x in comparisons.values()),
        compiler_observations={c:dict(parsed=observations[c],comparison=v) for c,v in comparisons.items()},anomaly_records=anomalies,
        anomaly_signatures=sorted(set(signatures)),reproduction_status='NOT_REQUIRED' if not anomalies else {a['compiler_id']:a['reproduction_status'] for a in anomalies},
        review_status='NO_ANOMALY' if not anomalies else {a['compiler_id']:a['review_status'] for a in anomalies},
        reward_eligible=not ineligible,reward_ineligible_reason=sorted(set(ineligible)),evidence_references=references,detail=detail,
        reward_scope='data validity only; no defect confirmation, D/E values, scores or reward computation')


def diagnostic_fingerprint(observation):
    return [dict(severity=d['severity'],file=d['file'],line=d['line'],column=d['column'],byte_offset=d['byte_offset'],
        message=d['normalized_message'],category=d['diagnostic_category'],parse_status=d['parse_status']) for d in observation['diagnostics'] if d['severity'] in ('error','fatal error')]
