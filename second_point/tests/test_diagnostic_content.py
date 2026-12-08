import runpy
from pathlib import Path
import unittest

from edgm_second.diagnostic_comparison import compare
from edgm_second.diagnostic_content import review_content
from edgm_second.diagnostic_parser import parse
from edgm_second.linucb import SharedLinearModel
from edgm_second.source_edit import digest


class DiagnosticContentTests(unittest.TestCase):
    source = b'int x;\n'
    path = '/synthetic.c'

    def evidence(self, **expected):
        return dict(source_sha256=digest(self.source), facts={
            k: dict(expected=v, proven=True, reference='synthetic independent fact') for k,v in expected.items()})

    def test_wrong_type_same_category_and_anchor(self):
        msg = "invalid type argument of unary '*' (have 'long')"
        result = parse(dict(status='nonzero', returncode=1, stderr=f'{self.path}:1:1: error: {msg}\n'),
                       'gcc','15.1.0','SYNTHETIC',{self.path:self.source},rule_set='stage7a-c11-v1')
        view = dict(category='invalid_indirection', targets=[dict(target_id='x', category='invalid_indirection',
             anchors=[dict(file=self.path, offset=0, line=1, role='operand')],
             expression=dict(start_offset=0,end_offset=5))])
        self.assertEqual(compare(view,result)['status'],'NORMAL')
        verdict = review_content(msg,self.evidence(operand_type=['int','signed int']),self.source)
        self.assertEqual(verdict['status'],'INCORRECT')
        self.assertFalse(verdict['positive_production_eligible'])

    def test_wrong_parameter_and_callee(self):
        review = review_content("incompatible type for argument 2 of 'g'",self.evidence(
            parameter_index=1,callee_name='f'),self.source)
        self.assertEqual({x['status'] for x in review['claims'].values()},{'INCORRECT'})

    def test_only_explicit_field_detailed_facts(self):
        review = review_content("width of 'field' exceeds its type",self.evidence(
            field_name='field',width_exceeds_base=True,bitfield_width=33),self.source)
        self.assertEqual(review['claims']['bitfield_width']['status'],'NOT_EXPRESSED')
        self.assertEqual(review['status'],'CORRECT')

    def test_known_constraint_false_or_unrecognized_wording(self):
        evidence = self.evidence(sizeof_designates_bitfield=False)
        self.assertEqual(review_content("'sizeof' applied to a bit-field",evidence,self.source)['status'],
                         'INCORRECT')
        self.assertEqual(review_content("'sizeof' of a bit-field is allowed",evidence,self.source)['status'],
                         'UNKNOWN')

    def test_source_hash_binding(self):
        self.assertEqual(review_content("width of 'x' exceeds its type",self.evidence(field_name='x'),
                                        b'int y;\n')['reason'],'SOURCE_HASH_MISMATCH')

    def test_ambiguous_type_alias_is_unknown(self):
        evidence = self.evidence(operand_type='int')
        evidence['facts']['operand_type']['exhaustive'] = False
        result = review_content("indirection requires pointer operand ('Alias' invalid)",evidence,self.source)
        self.assertEqual(result['status'],'UNKNOWN')

    def test_missing_independent_reference_does_not_prove_claim(self):
        evidence = self.evidence(field_name='x')
        evidence['facts']['field_name'].pop('reference')
        self.assertEqual(review_content("width of 'x' exceeds its type",evidence,self.source)['status'],'UNKNOWN')

    def test_zero_defect_feedback_only_changes_covariance(self):
        model = SharedLinearModel(2)
        initial = model.score_context([1,0])
        model.update([1,0],0.0)
        current = model.snapshot()
        self.assertEqual(current['A'], [[2,0],[0,1]])
        self.assertEqual(current['b'], [0,0])
        self.assertEqual(current['theta'], [0,0])
        self.assertLess(model.score_context([1,0])[1], initial[1])

    def test_first_research_line_categories_ignore_content_and_column(self):
        path = Path(__file__).resolve().parents[2] / 'scripts/48_compile_diff_errors_norm.py'
        compare_legacy = runpy.run_path(str(path))['same_errors_doctor']
        left = [dict(line=1, column=10, category='indirection', message='operand is int')]
        right = [dict(line=1, column=16, category='indirection', message='operand is long')]
        self.assertTrue(compare_legacy(left, right))
        self.assertTrue(compare_legacy(left, [dict(line=1, category='unknown')]))
