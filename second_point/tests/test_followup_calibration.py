"""The follow-up adapter must not infer labels from anchors or Oracle."""
import runpy
from pathlib import Path
import unittest

from edgm_second.diagnostic_comparison import compare


class FollowupCalibrationTests(unittest.TestCase):
    def setUp(self):
        script=Path(__file__).resolve().parents[1]/'scripts'
        import sys
        sys.path.insert(0,str(script))
        self.addCleanup(sys.path.remove,str(script))
        self.classify=runpy.run_path(str(script/'run_c11_followup.py'))['classify']
        self.source=b'*x;\n'
        self.case=dict(source='/tmp/followup-probe.c',id='controlled')

    def test_exact_mapping_is_bounded(self):
        message="invalid type argument of unary '*'"
        process=dict(status='nonzero',returncode=1,stderr=f"{self.case['source']}:1:1: error: {message}\n")
        result=self.classify(process,'gcc13',self.source,self.case,{message:'invalid_indirection'})
        d=result['diagnostics'][0]
        self.assertEqual((d['diagnostic_category'],d['byte_offset'],d['parse_status']),
                         ('invalid_indirection',0,'LOCATED'))
        process['stderr']=process['stderr'].replace(message,message+' unfamiliar')
        result=self.classify(process,'gcc13',self.source,self.case,{message:'invalid_indirection'})
        self.assertEqual(result['diagnostics'][0]['diagnostic_category'],'unknown')
        oracle=dict(category='invalid_indirection',targets=[dict(target_id='target',
            category='invalid_indirection',anchors=[dict(file=self.case['source'],offset=0,line=1,role='operator')],
            expression=dict(start_offset=0,end_offset=2))])
        self.assertNotEqual(compare(oracle,result)['status'],'NORMAL')
