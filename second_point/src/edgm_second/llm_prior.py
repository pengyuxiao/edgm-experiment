"""Mean-loss ridge prior and observable decomposition; no diagnostic reads."""
import math
from .linucb import cholesky,solve,vector,LinUCB
from .reward_history import canonical
from .source_edit import digest


def fit_prior(rows,dimension,*,evidence_kind):
    if evidence_kind not in ('REAL_LLM','LLM_TEST_DOUBLE','SYNTHETIC_PRIOR_VALIDATION') or not rows:raise ValueError('EMPTY_OR_UNTYPED_PRIOR_POOL')
    xs=[vector(r['vector'],dimension) for r in rows];ps=[]
    for r in rows:
        v=r['prior_priority']
        if type(v) is not int or not 0<=v<=4:raise ValueError('INVALID_PRIORITY')
        ps.append(v/4)
    n=len(xs);b=[[float(i==j)+math.fsum(x[i]*x[j] for x in xs)/n for j in range(dimension)] for i in range(dimension)]
    c=[math.fsum(p*x[i] for p,x in zip(ps,xs))/n for i in range(dimension)];theta=solve(cholesky(b),c)
    predictions=[math.fsum(a*t for a,t in zip(x,theta)) for x in xs]
    mse=math.fsum((v-p)**2 for v,p in zip(predictions,ps))/n
    residual=max(abs(math.fsum(b[i][j]*theta[j] for j in range(dimension))-c[i]) for i in range(dimension))
    return dict(schema_version='llm-ridge-prior-v1',evidence_kind=evidence_kind,regularization=1,loss='mean squared error + squared coefficient norm',sample_count=n,dimension=dimension,
        candidate_ids=[r['action_id'] for r in rows],fitting_rows_sha256=digest(canonical(rows)),B=b,c=c,theta_prior=theta,mse=mse,objective=mse+math.fsum(v*v for v in theta),equation_residual_max=residual,
        initial_predictions=predictions,prediction_range=[min(predictions),max(predictions)],target_meaning='heuristic priority/4, not probability or actual D',protocol='in-pool precompile prior; no cross-pool generalization claim')


class FusionLinUCB(LinUCB):
    name='frozen-llm-fusion-linucb-v1'
    def __init__(self,*args,theta_prior=None,bindings=None,**kwargs):
        super().__init__(*args,theta_prior=theta_prior,**kwargs)
        self.initial_prior=self.model.b[:];self.bindings=bindings or {}
        self.config['strategy_version']=self.name;self.config['initialization']='identity A; frozen heuristic prior or explicit zero; actual rewards only after initialization'
    def snapshot(self):return dict(super().snapshot(),theta_prior=self.initial_prior[:],llm_bindings=self.bindings)
    def contributions(self,probes):
        lower=cholesky(self.model.A);prior=solve(lower,self.initial_prior);feedback=[a-b for a,b in zip(self.model.b,self.initial_prior)];learned=solve(lower,feedback)
        rows=[]
        for name,x in probes.items():
            x=vector(x,self.dimension);p=math.fsum(a*b for a,b in zip(x,prior));f=math.fsum(a*b for a,b in zip(x,learned));prediction,u=self.model.score_context(x,lower,self.model.coefficients())
            if not math.isclose(p+f,prediction,rel_tol=1e-11,abs_tol=1e-11):raise ValueError('PRIOR_DECOMPOSITION_MISMATCH')
            rows.append(dict(probe_id=name,prior_component=p,feedback_component=f,D_hat=prediction,uncertainty=u,model_update_count=self.model.update_count))
        return rows
