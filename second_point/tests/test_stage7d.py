import json
import unittest
from edgm_second.stage7d_pairs import PairContract, alpha_rename
from edgm_second.stage7d_analysis import candidate_preference
from edgm_second.stage7d_prior import fit


class Stage7DTests(unittest.TestCase):
    def test_equivalence_and_endpoint_validation(self):
        sample=dict(nodes=[dict(id='n0'),dict(id='n1')],
                    relations=[dict(id='e0',source='n0',target='n1')],code='b7_value')
        other=dict(sample,code=alpha_rename(sample['code']))
        evidence=dict(nodes=['n0','n1'],relations=['e0'])
        output=dict(preference='A',distinguishing_semantic_claim='Same declaration.',
                    evidence_A=evidence,evidence_B=evidence,epistemic_status='FACT',concise_reason='Compare.')
        self.assertIn('DIRECTION_ON_EQUIVALENT_CONTROL',PairContract().validate(json.dumps(output),dict(A=sample,B=other))['errors'])
        output['preference']='TIE'
        self.assertEqual(PairContract().validate(json.dumps(output),dict(A=sample,B=other))['status'],'VALID')
        output['evidence_B']=dict(nodes=['n0'],relations=['e0'])
        self.assertIn('B_missing_endpoint',PairContract().validate(json.dumps(output),dict(A=sample,B=other))['errors'])

    def test_mapping_identity_is_not_letter_consistency(self):
        self.assertEqual(candidate_preference(dict(A='x',B='y'),dict(preference='A')),
                         candidate_preference(dict(A='y',B='x'),dict(preference='B')))
        self.assertEqual(candidate_preference(dict(A='x',B='y'),dict(preference='UNKNOWN')),'UNKNOWN')

    def test_pairwise_ridge_and_production_gate(self):
        a,b=[1.]+[0.]*84,[0.]*85
        options=dict(evidence_kind='SYNTHETIC_PRIOR_VALIDATION')
        p=fit([(a,b,'A')],**options)
        self.assertAlmostEqual(p['theta'][0],.5)
        self.assertEqual(p['theta'],fit([(b,a,'B')],**options)['theta'])
        self.assertEqual(p['sample_count'],1)
        self.assertEqual(fit([(a,a,'UNKNOWN')],**options)['theta'],b)
        with self.assertRaises(ValueError):
            fit([(a,b,'A')],evidence_kind='REAL_LLM')
