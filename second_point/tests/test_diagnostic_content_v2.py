import unittest

from edgm_second.diagnostic_content_v2 import canonical_type, review_bound
from edgm_second.source_edit import digest


class BoundContentTests(unittest.TestCase):
    source = b'typedef const int *CP;\n'
    path = '/test.c'

    def evidence(self, **facts):
        return dict(path=self.path,source_sha256=digest(self.source),aliases={'CP':'const int *'},
                    targets=[dict(target_id='object',anchors=[dict(file=self.path)],
                                  expression=dict(start_offset=0,end_offset=12))],
                    facts={k:dict(proven=True,expected=v,reference='independent fixture')
                           for k,v in facts.items()})

    def diagnostic(self, message):
        return dict(file=self.path,coordinate_status='EXACT',byte_offset=4,raw_message=message)

    def test_pointer_derivation_and_qualifier_layers(self):
        self.assertNotEqual(canonical_type('int[2]',{}),canonical_type('int *',{}))
        self.assertNotEqual(canonical_type('const int *',{}),canonical_type('int *const',{}))
        self.assertEqual(canonical_type('int * volatile const',{}),canonical_type('int *const volatile',{}))

    def test_alias_without_lookup_stays_unknown(self):
        evidence=self.evidence(operand_type='const int *')
        diagnostic=self.diagnostic("the operand has type 'CP'")
        self.assertEqual(review_bound(diagnostic,evidence,self.source)['status'],'CORRECT')
        evidence['aliases']={}
        self.assertEqual(review_bound(diagnostic,evidence,self.source)['status'],'UNKNOWN')

    def test_ambiguous_target_is_unbound(self):
        evidence=self.evidence(parameter_index=1)
        evidence['targets'].append(dict(evidence['targets'][0],target_id='other'))
        result=review_bound(self.diagnostic('parameter position is 1'),evidence,self.source)
        self.assertEqual(result['reason'],'TARGET_IDENTITY_UNPROVED')

    def test_wrong_file_even_with_same_byte_offset_is_unbound(self):
        evidence=self.evidence(parameter_index=1)
        d=dict(self.diagnostic('parameter position is 1'),file='/other.c')
        self.assertEqual(review_bound(d,evidence,self.source)['reason'],'SOURCE_LOCATION_UNBOUND')

    def test_unexpressed_position_is_not_wrong(self):
        evidence=self.evidence(parameter_index=1,callee_name='sample')
        result=review_bound(self.diagnostic("declaration is 'sample'"),evidence,self.source)
        self.assertEqual(result['claims']['parameter_index']['status'],'NOT_EXPRESSED')
        self.assertFalse(result['positive_production_eligible'])
