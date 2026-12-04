"""Pairwise ridge validated with synthetic labels only."""
from math import fsum
from .linucb import cholesky, solve, vector
from .source_edit import digest
from .reward_history import canonical

LABELS={'A':1,'B':-1,'TIE':0}


def fit(pairs, *, evidence_kind):
    if evidence_kind!='SYNTHETIC_PRIOR_VALIDATION':
        raise ValueError('INDEPENDENT_REVIEW_REQUIRED')
    samples=[]
    for a,b,label in pairs:
        if label=='UNKNOWN':
            continue
        delta=[x-y for x,y in zip(vector(a,85),vector(b,85))]
        samples.append((delta,LABELS[label]))
    n=len(samples)
    if not n:
        return dict(theta=[0.]*85,residual=0.,sample_count=0,predictions=[],evidence_kind=evidence_kind)
    matrix=[[float(i==j)+fsum(x[i]*x[j] for x,_ in samples)/n for j in range(85)] for i in range(85)]
    rhs=[fsum(x[i]*y for x,y in samples)/n for i in range(85)]
    theta=solve(cholesky(matrix),rhs)
    residual=max(abs(fsum(a*b for a,b in zip(row,theta))-y) for row,y in zip(matrix,rhs))
    return dict(theta=theta,residual=residual,sample_count=n,
        predictions=[fsum(a*b for a,b in zip(x,theta)) for x,_ in samples],
        evidence_kind=evidence_kind,input_sha256=digest(canonical(samples)))
