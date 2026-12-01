"""Frozen real-LLM groups and pre-COMPLETE semantic-review gate.

No LLM provider is invoked: execution/recovery cannot regenerate features.
"""
import json
from pathlib import Path
from . import bandit_run
from .llm_frozen import validate_bundle
from .llm_prior import FusionLinUCB
from .source_edit import digest
from .reward_history import canonical
from .context_run import write


class ReviewPending(RuntimeError):pass


class SemanticReviewGate:
    def __init__(self,root,*,expected_kind='ONLINE_REAL'):self.root=Path(root);self.expected_kind=expected_kind
    def __call__(self,action,feedback_path,run_id):
        f=json.loads(Path(feedback_path).read_text())
        if f['evidence_kind']!=self.expected_kind or f['run_id']!=run_id or f['action_id']!=action.action_id:raise ValueError('REVIEW_GATE_IDENTITY')
        if not f.get('reward_eligible') or not f.get('anomaly_records'):return None
        folder=self.root/'reviews';folder.mkdir(exist_ok=True);path=folder/(action.action_id+'.json')
        if not path.exists():
            write(folder/(action.action_id+'.pending.json'),dict(status='PENDING_INDEPENDENT_SEMANTIC_REVIEW',run_id=run_id,action_id=action.action_id,feedback_sha256=digest(Path(feedback_path).read_bytes()),anomaly_signatures=f['anomaly_signatures'],D_not_committed=True))
            raise ReviewPending('Independent semantic review required before RewardHistory COMPLETE')
        review=json.loads(path.read_text())
        if review.get('run_id')!=run_id or review.get('action_id')!=action.action_id or review.get('feedback_sha256')!=digest(Path(feedback_path).read_bytes()):raise ValueError('REVIEW_FEEDBACK_BINDING')
        patterns=review.get('patterns',{})
        if set(patterns)!=set(f['anomaly_signatures']):raise ValueError('REVIEW_ALL_ANOMALIES_REQUIRED')
        for signature,b in patterns.items():
            if b.get('reviewed') is not True or not b.get('analyst') or not b.get('analysis') or b.get('anomaly_signature')!=signature or b.get('disposition') not in ('substantive_candidate','exclude_defect_reward'):raise ValueError('INVALID_REVIEW_BASIS')
            ref=Path(b['evidence_reference'])
            if not ref.is_file() or digest(ref.read_bytes())!=b.get('evidence_sha256'):raise ValueError('REVIEW_EVIDENCE_HASH')
            if b['disposition']=='substantive_candidate' and (b.get('substantive_semantic_anomaly') is not True or b.get('strict_contract_only') is not False):raise ValueError('SUBSTANTIVE_EVIDENCE_REQUIRED')
            if b['disposition']=='exclude_defect_reward' and b.get('substantive_semantic_anomaly') is not False:raise ValueError('EXCLUSION_MUST_NOT_CLAIM_SUBSTANTIVE_DEFECT')
        return patterns


def group_context(root,group):
    root=Path(root).resolve()
    if group not in ('feature_only','feature_and_prior'):raise ValueError('UNKNOWN_LLM_GROUP')
    path=root/'frozen/bundle.json';bundle=validate_bundle(path);frozen=Path(bundle['features_reference']);prior=json.loads(Path(bundle['prior_reference']).read_text())
    theta=prior['theta_prior'] if group=='feature_and_prior' else [0.]*bundle['feature_dimension']
    bindings=dict(group=group,bundle_reference=str(path),bundle_sha256=digest(path.read_bytes()),theta_prior_sha256=digest(canonical(theta)),initialization='identity A, frozen prior' if group=='feature_and_prior' else 'identity A, zero prior',feature_dimension=bundle['feature_dimension'])
    def factory(*args,**kwargs):
        validate_bundle(path)
        return FusionLinUCB(*args,theta_prior=theta,bindings=bindings,**kwargs)
    factory.name=FusionLinUCB.name
    return root,bundle,frozen,bindings,factory


def run_group(root,group,budget=100):
    root,bundle,frozen,bindings,factory=group_context(root,group)
    theta=json.loads(Path(bundle['prior_reference']).read_text())['theta_prior'] if group=='feature_and_prior' else [0.]*bundle['feature_dimension']
    out=root/group
    result=bandit_run.run(out,budget=budget,pool_path=bundle['pool_reference'],feature_root=frozen,strategy_factory=factory,initialization=bindings,review_handler=SemanticReviewGate(out))
    # Each model prefix was checked by Stage5 replay, including the original prior.
    curves=[];features={r['action_id']:r['vector'] for r in map(json.loads,(frozen/'feature_vectors.jsonl').read_text().splitlines())};probes={aid:features[aid] for aid in bundle['probe_action_ids']}
    from .linucb import cholesky,solve
    import math
    for p in sorted((out/'models').glob('state_*.json')):
        state=json.loads(p.read_text());lower=cholesky(state['A']);pc=solve(lower,theta);fc=solve(lower,[b-t for b,t in zip(state['b'],theta)])
        for aid,x in probes.items():
            a=math.fsum(v*t for v,t in zip(x,pc));b=math.fsum(v*t for v,t in zip(x,fc));prediction=math.fsum(v*t for v,t in zip(x,state['theta']))
            if not math.isclose(a+b,prediction,rel_tol=1e-11,abs_tol=1e-11):raise ValueError('DECOMPOSITION_REPLAY')
            y=__import__('edgm_second.linucb',fromlist=['forward']).forward(lower,x)
            curves.append(dict(evidence_kind='ONLINE_REAL',group=group,model_update_count=state['model_update_count'],probe_id=aid,prior_component=a,feedback_component=b,D_hat=prediction,uncertainty=math.sqrt(math.fsum(v*v for v in y))))
    (out/'prior_contribution_curves.jsonl').write_bytes(b''.join(canonical(r)+b'\n' for r in curves));return result

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--group',choices=('feature_only','feature_and_prior'),required=True);p.add_argument('--budget',type=int,default=100);a=p.parse_args();run_group(a.root,a.group,a.budget)
