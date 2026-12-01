"""One shared ridge model, Cholesky solves, prefix-only LinUCB decisions.

No compiler, diagnostic, historical-feedback or filesystem reads in this module.
Synthetic and real strategies have distinct evidence kinds and run identities.
"""
import math
import random
from .joint_reward import policy
from .reward_history import RewardHistory,canonical,preview_exploration_reward
from .source_edit import digest

VERSION='shared-linucb-v1'
SYNTHETIC='SYNTHETIC_BANDIT_ENVIRONMENT'


def finite(value):return not isinstance(value,bool) and isinstance(value,(int,float)) and math.isfinite(value)


def vector(values,dimension):
    if not isinstance(values,(list,tuple)) or len(values)!=dimension or not all(finite(v) for v in values):raise ValueError('INVALID_FEATURE_VECTOR')
    return list(values)


def parameters(weight=.8,kappa=1.):
    policy(weight)
    if not finite(kappa) or kappa<0:raise ValueError('INVALID_KAPPA')
    return dict(strategy_version=VERSION,**{'lambda':weight},kappa=kappa,regularization=1,solver='stdlib Cholesky, triangular solves; no explicit inverse',tie_rule='exact maximum equality, pool order, seeded uniform draw only when >1 ties',model_target='D only; E computed from current prefix history',initialization='identity A, zero b; optional numeric prior interface is not enabled in production CLI')


def cholesky(matrix):
    d=len(matrix)
    if not d or any(not isinstance(row,(list,tuple)) or len(row)!=d or not all(finite(v) for v in row) for row in matrix):raise ValueError('INVALID_MATRIX')
    for i in range(d):
        for j in range(i):
            if not math.isclose(matrix[i][j],matrix[j][i],rel_tol=1e-12,abs_tol=1e-12):raise ValueError('NONSYMMETRIC_MATRIX')
    lower=[[0.]*d for _ in range(d)]
    for i in range(d):
        for j in range(i+1):
            v=matrix[i][j]-math.fsum(lower[i][k]*lower[j][k] for k in range(j))
            if i==j:
                if not math.isfinite(v) or v<=0:raise ValueError('MATRIX_NOT_POSITIVE_DEFINITE')
                lower[i][j]=math.sqrt(v)
            else:lower[i][j]=v/lower[j][j]
    return lower


def forward(lower,rhs):
    result=[]
    for i,value in enumerate(rhs):result.append((value-math.fsum(lower[i][j]*result[j] for j in range(i)))/lower[i][i])
    if not all(math.isfinite(v) for v in result):raise ValueError('NONFINITE_SOLVE')
    return result


def solve(lower,rhs):
    y=forward(lower,rhs);d=len(y);x=[0.]*d
    for i in range(d-1,-1,-1):x[i]=(y[i]-math.fsum(lower[j][i]*x[j] for j in range(i+1,d)))/lower[i][i]
    if not all(math.isfinite(v) for v in x):raise ValueError('NONFINITE_SOLVE')
    return x


class SharedLinearModel:
    def __init__(self,dimension,theta_prior=None):
        if isinstance(dimension,bool) or not isinstance(dimension,int) or dimension<1:raise ValueError('INVALID_DIMENSION')
        self.dimension=dimension;self.A=[[float(i==j) for j in range(dimension)] for i in range(dimension)]
        self.b=[0.]*dimension if theta_prior is None else vector(theta_prior,dimension);self.update_count=0

    def coefficients(self):return solve(cholesky(self.A),vector(self.b,self.dimension))

    def score_context(self,x,lower=None,theta=None):
        x=vector(x,self.dimension);lower=cholesky(self.A) if lower is None else lower
        theta=solve(lower,vector(self.b,self.dimension)) if theta is None else theta
        mean=math.fsum(a*b for a,b in zip(x,theta));y=forward(lower,x)
        variance=math.fsum(v*v for v in y)  # norm squared avoids negative cancellation.
        if not math.isfinite(mean) or not math.isfinite(variance) or variance<0:raise ValueError('INVALID_MODEL_SCORE')
        return mean,math.sqrt(variance)

    def update(self,x,defect_reward):
        cholesky(self.A);vector(self.b,self.dimension)
        x=vector(x,self.dimension)
        if not finite(defect_reward) or not 0<=defect_reward<=1:raise ValueError('INVALID_DEFECT_REWARD')
        # Compute and validate a new state before mutating the current model.
        a=[[self.A[i][j]+x[i]*x[j] for j in range(self.dimension)] for i in range(self.dimension)]
        b=[self.b[i]+defect_reward*x[i] for i in range(self.dimension)]
        cholesky(a);vector(b,self.dimension);self.A=a;self.b=b;self.update_count+=1

    def snapshot(self):return dict(A=[r[:] for r in self.A],b=self.b[:],theta=self.coefficients(),model_update_count=self.update_count)


class PrefixExploration:
    """Same Stage4 preview implementation, with only consumed-prefix counters."""
    preview=RewardHistory.preview
    def __init__(self,weight):self.visits={};self.seen=set();self.policy=policy(weight)


class LinUCB:
    name=VERSION
    def __init__(self,seed,features,schema,run_id,weight=.8,kappa=1.,*,evidence_kind='ONLINE_REAL',theta_prior=None,schema_sha256=None,vectors_sha256=None):
        if evidence_kind not in ('ONLINE_REAL',SYNTHETIC):raise ValueError('INVALID_STRATEGY_EVIDENCE_KIND')
        self.config=parameters(weight,kappa);self.dimension=schema['dimension'];self.schema_version=schema['schema_version']
        self.schema_hash=schema_sha256 or digest(canonical(schema));self.run_id=run_id;self.kind=evidence_kind
        self.features={aid:vector(x,self.dimension) for aid,x in features.items()}
        if not self.features:raise ValueError('EMPTY_FEATURES')
        self.features_hash=digest(canonical(self.features));self.vectors_file_hash=vectors_sha256;self.model=SharedLinearModel(self.dimension,theta_prior)
        self.history=PrefixExploration(weight);self.rng=random.Random(seed);self.attempted=set();self.consumed=set();self.pending=None;self.last_decision=None

    def choose(self,available):
        if self.pending is not None:raise ValueError('UNCONSUMED_DECISION')
        available=[a for a in available if a.action_id not in self.attempted]
        if not available or len({a.action_id for a in available})!=len(available):raise ValueError('EMPTY_OR_DUPLICATE_AVAILABLE_ACTIONS')
        lower=cholesky(self.model.A);theta=solve(lower,vector(self.model.b,self.dimension));rows=[]
        for a in available:
            if a.action_id not in self.features:raise ValueError('MISSING_CANDIDATE_FEATURES')
            mean,u=self.model.score_context(self.features[a.action_id],lower,theta);e=preview_exploration_reward(a,self.history)
            score=self.config['lambda']*(mean+self.config['kappa']*u)+(1-self.config['lambda'])*e
            if not math.isfinite(score):raise ValueError('NONFINITE_FINAL_SCORE')
            rows.append(dict(action_id=a.action_id,D_hat=mean,uncertainty=u,exploration_reward_preview=e,prior_context_visit_count=self.history.visits.get(a.semantic_context_signature,0),final_score=score))
        top=max(r['final_score'] for r in rows);ties=[r['action_id'] for r in rows if r['final_score']==top]
        before=digest(canonical(self.rng.getstate()));selected=ties[self.rng.randrange(len(ties))] if len(ties)>1 else ties[0]
        action=next(a for a in available if a.action_id==selected)
        self.last_decision=dict(selected=next(r for r in rows if r['action_id']==selected),available_action_count=len(available),candidate_scores_sha256=digest(canonical(rows)),
            candidate_order_sha256=digest(canonical([a.action_id for a in available])),tie_action_ids=ties,tie_rule=self.config['tie_rule'],
            rng_state_before_sha256=before,rng_state_after_sha256=digest(canonical(self.rng.getstate())),model_update_count=self.model.update_count)
        self.attempted.add(selected);self.pending=dict(action_id=selected,semantic_context_signature=action.semantic_context_signature)
        return action

    def observe(self,reward):
        if reward.get('evidence_kind')!=self.kind or reward.get('run_id')!=self.run_id:raise ValueError('MODEL_FEEDBACK_ISOLATION')
        aid=reward['action_id']
        if aid in self.consumed:raise ValueError('DUPLICATE_MODEL_FEEDBACK')
        if not self.pending or self.pending['action_id']!=aid or self.pending['semantic_context_signature']!=reward['semantic_context_signature']:raise ValueError('MODEL_DECISION_FEEDBACK_MISMATCH')
        z=reward['semantic_context_signature'];n=self.history.visits.get(z,0)
        if reward['prior_context_visit_count']!=n:raise ValueError('MODEL_HISTORY_PREFIX_MISMATCH')
        if not isinstance(reward['reward_eligible'],bool):raise ValueError('INVALID_REWARD_ELIGIBILITY')
        if reward['reward_eligible'] is True:
            if not all(finite(reward[k]) and 0<=reward[k]<=1 for k in ('defect_reward','exploration_reward','joint_reward')):raise ValueError('NONFINITE_OR_INVALID_REWARD')
            if not isinstance(reward['eligible_anomaly_signatures'],list) or not all(isinstance(s,str) for s in reward['eligible_anomaly_signatures']):raise ValueError('INVALID_ANOMALY_SIGNATURES')
            e=preview_exploration_reward(type('Context',(),{'semantic_context_signature':z})(),self.history)
            if reward['exploration_reward']!=e:raise ValueError('EXPLORATION_PREVIEW_MISMATCH')
            self.model.update(self.features[aid],reward['defect_reward'])
            self.history.visits[z]=n+1;self.history.seen.update(reward['eligible_anomaly_signatures'])
        else:
            if any(reward.get(k) is not None for k in ('defect_reward','exploration_reward','joint_reward')):raise ValueError('INVALID_FEEDBACK_HAS_REWARD')
        self.consumed.add(aid);self.pending=None

    def snapshot(self):
        return dict(schema_version='linucb-state-v1',run_id=self.run_id,evidence_kind=self.kind,feature_schema_version=self.schema_version,
            feature_schema_sha256=self.schema_hash,feature_map_sha256=self.features_hash,feature_vectors_sha256=self.vectors_file_hash,feature_dimension=self.dimension,**self.config,**self.model.snapshot(),
            consumed_feedback_identities=sorted(self.consumed),attempted_actions=sorted(self.attempted),pending=self.pending,
            valid_context_visits=dict(sorted(self.history.visits.items())),trusted_anomaly_patterns=sorted(self.history.seen),rng_state=self.rng.getstate())
