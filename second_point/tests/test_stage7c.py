import json
import unittest

from edgm_second.stage7c import Contract
from edgm_second.stage7c_interfaces import encode_categories, integration_fixture


class Stage7CTests(unittest.TestCase):
    def setUp(self):
        facts = dict(target_rule='C11:test', mutation_scope='planned_P0_to_P1',
                     target_relation='single_constraint_site', original_read_type='INT')
        self.payload = dict(objective_facts=facts, nodes=[dict(id='a'), dict(id='b')],
                            relations=[dict(id='r',source='a',target='b')])
        self.output = dict(facts=dict(facts), priority='basic',
                           assessment=dict(state='unsupported',kind='none',nodes=[],relations=[],
                                           proposition='',explanation='Insufficient evidence.'))

    def validate(self):
        return Contract().validate(json.dumps(self.output), self.payload)

    def test_factual_errors_and_priority_are_checked_separately_from_format(self):
        self.assertEqual(self.validate()['status'], 'VALID')
        self.output['facts']['target_relation']='independent'
        self.output['priority']='supported_interaction'
        self.assertEqual(self.validate()['errors'], ['target_relation','unsubstantiated_claim'])

    def test_hypothesis_requires_reference_endpoints(self):
        self.output['assessment'].update(state='hypothesis',kind='rule_interaction',nodes=['a'],
                                         relations=['r'],proposition='p',explanation='e')
        self.assertIn('missing_endpoint',self.validate()['errors'])
        self.output['assessment']['nodes'].append('b')
        result=self.validate()
        self.assertEqual(result['status'],'VALID')
        self.assertFalse(result['assertions_human_verified'])

    def test_duplicate_json_and_explicit_missing(self):
        with self.assertRaisesRegex(ValueError,'FORMAT'):
            Contract().validate('{"facts":{},"facts":{}}',self.payload)
        self.assertEqual(encode_categories({},dict(c=['present'])),[0,0,1])
        self.assertEqual(encode_categories(dict(c='unknown'),dict(c=['present'])),[0,1,0])

    def test_fixture_prior_feedback_and_dimension(self):
        rows=[dict(action_id='a',vector=[1.]+[0.]*84,categories={},priority='supported_followup')]
        schema=dict(dimension=85,schema_version='ast-context-stage7b-v2')
        with self.assertRaisesRegex(ValueError,'REVIEW'):
            integration_fixture(rows,schema,{},evidence_kind='REAL_LLM')
        strategy,prior=integration_fixture(rows,schema,{},evidence_kind='SYNTHETIC_PRIOR_VALIDATION')
        self.assertEqual(strategy.dimension,85)
        self.assertAlmostEqual(prior['theta_prior'][0],.25)
        strategy.model.update(rows[0]['vector'],0.)
        components=strategy.contributions({'a':rows[0]['vector']})[0]
        self.assertAlmostEqual(components['prior_component'],.125)
        self.assertEqual(components['feedback_component'],0.)

    def test_fixture_can_append_approved_shape_and_keep_priority_separate(self):
        schema = dict(dimension=85, schema_version='ast-context-stage7b-v2')
        row = dict(action_id='a', vector=[1.]+[0.]*84, categories={'example':'unknown'}, priority='basic')
        strategy, prior = integration_fixture([row], schema, {'example':['supported']},
                                              evidence_kind='SYNTHETIC_PRIOR_VALIDATION')
        self.assertEqual(strategy.dimension, 88)
        self.assertEqual(strategy.features['a'][-3:], [0,1,0])
        self.assertEqual(prior['theta_prior'], [0.]*88)
