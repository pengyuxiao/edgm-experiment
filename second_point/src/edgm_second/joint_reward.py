"""Conservative defect qualification and pure, bounded reward arithmetic.

Logic fixtures exercise math only; they cannot be submitted to RewardHistory.
A stable Stage 3 candidate alone does not establish substantive diagnostic harm.
"""
import math
from pathlib import Path
from .source_edit import digest

VERSION='joint-reward-v1'


def policy(weight=.8):
    if isinstance(weight,bool) or not isinstance(weight,(int,float)) or not math.isfinite(weight) or not 0<=weight<=1:raise ValueError('INVALID_LAMBDA')
    return dict(version=VERSION,**{'lambda':weight},defect='I * (0.2 + 0.8 * N)',exploration='1/sqrt(1+prior_valid_signature_visits)',
        qualification='ONLINE_REAL, matched identity, valid Oracle/execution, stable three observations, independent reviewed substantive evidence; Stage3 reward_eligible alone insufficient',
        excluded=['unreviewed anomaly','contract-only location/partial coverage differences','unknown/unparsed diagnostic','tool/Oracle failure','crash/timeout','historical replay','synthetic fixture'],
        novelty='current run trusted signatures BEFORE consume',invalid='D/E/R null; attempts retained; no visits/patterns update',confirmed_defects='not inferred from reward',
        evidence_boundary='External semantic review is required for positive production D. This module is not a C11 diagnostic completeness prover.')


def components(prior_count,eligible_signatures,seen,weight=.8):
    policy(weight)
    if isinstance(prior_count,bool) or not isinstance(prior_count,int) or prior_count<0:raise ValueError('INVALID_VISIT_COUNT')
    signatures=set(eligible_signatures);new=signatures-set(seen);repeated=signatures&set(seen)
    d=0.0 if not signatures else (1.0 if new else .2);e=1/math.sqrt(1+prior_count)
    return dict(defect_reward=d,exploration_reward=e,joint_reward=weight*d+(1-weight)*e,
        eligible_anomaly_signatures=sorted(signatures),new_anomaly_signatures=sorted(new),repeated_anomaly_signatures=sorted(repeated))


def qualify(feedback,action,run_id,review=None):
    if feedback.get('evidence_kind')!='ONLINE_REAL':raise ValueError('PRODUCTION_REQUIRES_ONLINE_REAL')
    for key,value in dict(run_id=run_id,action_id=action.action_id,seed_id=action.seed_id,p0_id=action.p0_id,mr_id=action.mr_id,semantic_context_signature=action.semantic_context_signature).items():
        if feedback.get(key)!=value:raise ValueError('FEEDBACK_IDENTITY_'+key)
    valid=all(feedback.get(k) is True for k in ('oracle_valid','execution_valid','reward_eligible')) and feedback.get('generation_status')=='GENERATED'
    if not valid:
        reason=feedback.get('reward_ineligible_reason') or ['INVALID_FEEDBACK']
        return False,[],reason if isinstance(reason,list) else [reason]
    if set(feedback.get('compiler_observations',{}))!={'gcc','clang'}:return False,[],['DUAL_COMPILER_OBSERVATIONS_REQUIRED']
    for observation in feedback['compiler_observations'].values():
        comparison=observation.get('comparison',{})
        if comparison.get('unknown_categories') or comparison.get('execution_valid') is not True or set(comparison.get('anomaly_types',[])) & {'COMPILER_TIMEOUT','COMPILER_CRASH','EXECUTION_FAILED','ORACLE_INVALID','UNPARSED_DIAGNOSTIC','AMBIGUOUS_TARGET_ASSIGNMENT'}:
            return False,[],['TOOL_PARSE_OR_EXECUTION_INVALID']
    eligible=[];reasons=[];review=review or {}
    for anomaly in feedback.get('anomaly_records',[]):
        signature=anomaly['signature']['signature']
        reason=assess_anomaly(anomaly,review.get(signature,{}))
        if reason:reasons.append(reason+':'+signature)
        else:eligible.append(signature)
    return True,sorted(set(eligible)),reasons


def assess_anomaly(anomaly,basis,*,expected_kind='ONLINE_REAL'):
    """Evidence gate shared with explicitly labelled, isolated policy fixtures."""
    if expected_kind not in ('ONLINE_REAL','REWARD_LOGIC_FIXTURE'):raise ValueError('INVALID_POLICY_EVIDENCE_KIND')
    if anomaly.get('evidence_status')!=expected_kind or anomaly.get('reproduction_status')!='STABLE_THREE_OBSERVATIONS':return 'UNSTABLE_OR_NONREAL'
    if anomaly.get('review_status') not in ('REPRODUCIBLE_CANDIDATE','CONFIRMED_DEFECT'):return 'UNTRUSTED_REVIEW_STATUS'
    required=basis.get('reviewed') is True and basis.get('substantive_semantic_anomaly') is True and basis.get('strict_contract_only') is False
    signature=anomaly['signature']['signature']
    if not required or not all(basis.get(k) for k in ('analyst','analysis','evidence_reference','evidence_sha256')) or basis.get('anomaly_signature')!=signature:return 'INDEPENDENT_SUBSTANTIVE_REVIEW_REQUIRED'
    path=Path(basis['evidence_reference'])
    if not path.is_file() or digest(path.read_bytes())!=basis['evidence_sha256']:return 'SUBSTANTIVE_EVIDENCE_HASH_INVALID'
    allowed={'MISSING_TARGET_DIAGNOSTIC','UNEXPECTED_ERROR','TARGET_LOCATION_MISMATCH','TARGET_COVERAGE_INCOMPLETE','TARGET_CATEGORY_MISMATCH'}
    kinds=set(anomaly.get('anomaly_types',[]))
    if not kinds or not kinds<=allowed:return 'UNSUPPORTED_ANOMALY_CLASS'
    return None



class RewardLogicHarness:
    """Explicitly non-production oracle for artificial reward branch tests."""
    evidence_kind='REWARD_LOGIC_FIXTURE'
    def __init__(self,weight=.8):self.weight=policy(weight)['lambda'];self.seen=set();self.visits={}
    def consume(self,signature,anomalies=(),valid=True):
        if not valid:return dict(defect_reward=None,exploration_reward=None,joint_reward=None,evidence_kind=self.evidence_kind)
        r=components(self.visits.get(signature,0),anomalies,self.seen,self.weight)
        self.seen.update(anomalies);self.visits[signature]=self.visits.get(signature,0)+1
        return dict(r,evidence_kind=self.evidence_kind)
