"""Explicitly isolated fixtures for verifying the future integration boundary."""
from .llm_prior import fit_prior, FusionLinUCB
from .stage7b_features import append_block
from .stage7c import PRIORITY


def encode_categories(values, vocabulary):
    block = []
    for field, choices in vocabulary.items():
        if len(set(choices)) != len(choices) or {'unknown', 'missing'} & set(choices):
            raise ValueError('INVALID_CATEGORY_VOCABULARY')
        v = values.get(field)
        v = 'missing' if v is None else v
        if v not in (*choices, 'unknown', 'missing'):
            raise ValueError('UNDECLARED_CATEGORY')
        block.extend(int(v == c) for c in (*choices, 'unknown', 'missing'))
    return block


def integration_fixture(rows, base_schema, vocabulary, *, evidence_kind):
    """Exercise encoding, ridge and shared-model contracts without production fitting."""
    if evidence_kind != 'SYNTHETIC_PRIOR_VALIDATION':
        raise ValueError('INDEPENDENT_REVIEW_REQUIRED')
    if not rows or base_schema['dimension'] != 85:
        raise ValueError('EXPECTED_STAGE7B_FEATURES')
    vectors = {}
    fit_rows = []
    for row in rows:
        vector = row['vector']
        if vocabulary:
            block = encode_categories(row['categories'], vocabulary)
            vector = append_block(vector, block, base_schema=base_schema, block_schema='stage7c-fixture-v1',
                                  declared_dimension=sum(len(v)+2 for v in vocabulary.values()))['vector']
        vectors[row['action_id']] = vector
        if row['priority'] in PRIORITY:
            fit_rows.append(dict(action_id=row['action_id'], vector=vector, prior_priority=PRIORITY[row['priority']]))
    dimension = len(next(iter(vectors.values())))
    prior = fit_prior(fit_rows, dimension, evidence_kind=evidence_kind)
    schema = dict(schema_version='stage7c-isolated-fixture-v1', dimension=dimension)
    return FusionLinUCB(20261130, vectors, schema, 'stage7c-fixture', .8, 1.,
                         evidence_kind='SYNTHETIC_BANDIT_ENVIRONMENT', theta_prior=prior['theta_prior']), prior
