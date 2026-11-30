import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from edgm_second.environment import PROJECT
from edgm_second.unified_contract import CandidateAction,MRRegistry
from edgm_second.diagnostic_parser import parse,normalize,byte_location,VERSIONS
from edgm_second.diagnostic_comparison import compare
from edgm_second.test_feedback import pattern_signature,AnomalyHistory,make_feedback,reviewed_status,diagnostic_fingerprint


class FrameworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=PROJECT/'evidence/stage2h';pool=json.loads((root/'combined_candidate_pool.json').read_text())['valid_candidates']
        i=next(i for i,a in enumerate(pool,1) if a['enrichment_family']=='nested_two_addresses')
        cls.action=CandidateAction.from_record(pool[i-1]);cls.folder=root/'experiment'/f'action_{i:03}'
        cls.w=json.loads((cls.folder/'Oracle.json').read_text());cls.view=MRRegistry().view(cls.w)
        cls.process=json.loads((cls.folder/'P1_validation.json').read_text())['checks']['gcc']
        cls.sources={cls.w['p1_file']:Path(cls.w['p1_file']).read_bytes()}

    def observation(self,text=None,status='nonzero',rc=1):
        p=dict(self.process,status=status,returncode=rc)
        if text is not None:p['stderr']=text
        return parse(p,'gcc',VERSIONS['gcc'],'SYNTHETIC_FIXTURE',self.sources,self.view['identifiers'])

    def headers(self):return [line for line in self.process['stderr'].splitlines() if ': error: ' in line]

    def test_all_three_read_only_oracle_adapters(self):
        root=PROJECT/'evidence/stage2h';pool=json.loads((root/'combined_candidate_pool.json').read_text())['valid_candidates']
        for mr in MRRegistry.ids:
            i=next(i for i,a in enumerate(pool,1) if a['mr_id']==mr);p=root/'experiment'/f'action_{i:03}'/'Oracle.json';before=p.read_bytes();w=json.loads(before)
            with patch('subprocess.run',side_effect=AssertionError('offline compiler forbidden')):
                self.assertTrue(MRRegistry().replay(w));v=MRRegistry().view(w)
            self.assertTrue(v['targets']);self.assertEqual(before,p.read_bytes())

    def test_real_normal_and_unique_matches(self):
        result=compare(self.view,self.observation());self.assertEqual(result['status'],'NORMAL')
        self.assertEqual(len({x['target_id'] for x in result['matches']}),2)

    def test_candidate_context_must_match_immutable_provenance(self):
        from dataclasses import replace
        from edgm_second.unified_execution import checked_oracle
        self.assertTrue(checked_oracle(self.action,self.w))
        with self.assertRaises(ValueError):checked_oracle(replace(self.action,semantic_context_signature='wrong-context'),self.w)

    def test_missing_all_and_one_error(self):
        self.assertIn('MISSING_TARGET_DIAGNOSTIC',compare(self.view,self.observation('',status='ok',rc=0))['anomaly_types'])
        self.assertIn('TARGET_COVERAGE_INCOMPLETE',compare(self.view,self.observation(self.headers()[0]))['anomaly_types'])

    def test_known_category_wrong_location_unknown_and_extra(self):
        line=self.headers()[0];row=self.view['targets'][0]['anchors'][0]['line'];col=self.view['targets'][0]['anchors'][0]['column']
        changed=line.replace(f':{row}:{col}:',f':{row}:{col+1}:')
        self.assertIn('TARGET_LOCATION_MISMATCH',compare(self.view,self.observation(changed))['anomaly_types'])
        wrong=line.split('error:')[0]+"error: assignment of read-only variable 'x'"
        self.assertIn('TARGET_CATEGORY_MISMATCH',compare(self.view,self.observation(wrong))['anomaly_types'])
        unknown=line.split('error:')[0]+'error: an unmapped diagnostic'
        self.assertEqual(self.observation(unknown)['diagnostics'][0]['diagnostic_category'],'unknown')
        self.assertIn('TARGET_CATEGORY_MISMATCH',compare(self.view,self.observation(unknown))['anomaly_types'])
        self.assertIn('UNEXPECTED_ERROR',compare(self.view,self.observation(self.process['stderr']+'\n'+unknown))['anomaly_types'])

    def test_duplicate_and_ambiguous_targets_never_reused(self):
        result=compare(self.view,self.observation('\n'.join(self.headers()+self.headers())))
        self.assertIn('AMBIGUOUS_TARGET_ASSIGNMENT',result['anomaly_types']);self.assertFalse(result['matches'])
        v=copy.deepcopy(self.view);v['targets'][1]['anchors']=copy.deepcopy(v['targets'][0]['anchors'])
        result=compare(v,self.observation(self.headers()[0]));self.assertFalse(result['matches'])
        self.assertIn('AMBIGUOUS_TARGET_ASSIGNMENT',result['anomaly_types'])

    def test_missing_column_unlocated_and_unparsed_error(self):
        lines=["cc1: error: bad input",'*** error ??? ***',self.headers()[0].replace(': error:',': error:').replace(f":{self.view['targets'][0]['anchors'][0]['column']}: error:",': error:')]
        for text in lines:self.assertIn('UNPARSED_DIAGNOSTIC',compare(self.view,self.observation(text))['anomaly_types'])

    def test_auxiliary_and_multiline_no_warning_target(self):
        text='\n'.join(self.headers()).replace(': error:',': warning:')+'\n    ^~~~~\n auxiliary continuation'
        obs=self.observation(text);self.assertIn('MISSING_TARGET_DIAGNOSTIC',compare(self.view,obs)['anomaly_types'])
        self.assertIn('auxiliary continuation',obs['diagnostics'][-1]['raw_lines'][-1]['text'])

    def test_ice_timeout_execution_oracle_failure(self):
        for text,status,rc,expected in [('internal compiler error: fail','nonzero',1,'COMPILER_CRASH'),('', 'timeout',None,'COMPILER_TIMEOUT'),('', 'execution_failed',None,'EXECUTION_FAILED')]:
            self.assertIn(expected,compare(self.view,self.observation(text,status,rc))['anomaly_types'])
        self.assertEqual(compare(None,self.observation(),False)['status'],'ORACLE_INVALID')
        w=copy.deepcopy(self.w);w['p1_sha256']='invalid'
        with self.assertRaises(ValueError):MRRegistry().replay(w)

    def test_coordinate_units_tab_utf8_crlf_and_unknown_width(self):
        text='\t/*é中*/ int *p=&r.v;\r\n'.encode()
        offset=text.index(b'&');self.assertEqual(byte_location(text,1,24,'display-column')[0],offset)
        self.assertEqual(byte_location(text,1,19,'utf8-byte-column')[0],offset)
        self.assertIsNone(byte_location('🙂 x'.encode(),1,4,'display-column')[0])
        self.assertIsNone(byte_location(text,1,5,'utf8-byte-column')[0])

    def test_path_identity_relative_and_wrong_version(self):
        obs=self.observation();self.assertEqual(obs['diagnostics'][0]['file'],self.w['p1_file'])
        p=dict(self.process,stderr=self.process['stderr'].replace(self.w['p1_file'],'P1.c'))
        obs=parse(p,'gcc','15.1.0','fixture',self.sources,self.view['identifiers'],Path(self.w['p1_file']).parent)
        self.assertEqual(compare(self.view,obs)['status'],'NORMAL')
        obs=parse(self.process,'gcc','99.0','fixture',self.sources)
        self.assertIn('UNPARSED_DIAGNOSTIC',compare(self.view,obs)['anomaly_types'])

    def test_normalization_preserves_type_and_qualifier_meaning(self):
        a=normalize("passing 'abc' to parameter of incompatible type 'struct X'",{'abc':'<id:argument>'})
        b=normalize("passing 'xyz' to parameter of incompatible type 'struct X'",{'xyz':'<id:argument>'});self.assertEqual(a,b)
        self.assertNotEqual(normalize('const int'),normalize('int'))
        self.assertNotEqual(normalize("unknown identifier 'a'"),normalize("unknown identifier 'b'"))

    def test_signatures_normalized_paths_ids_but_not_anomaly_modes(self):
        obs=self.observation(self.headers()[0]);cmp=compare(self.view,obs);sig=pattern_signature(self.view,obs,cmp)['signature']
        renamed=copy.deepcopy(obs)
        for d in renamed['diagnostics']:d['file']='/tmp/other.c';d['raw_message']='irrelevant raw identifiers';d['line']=900
        self.assertEqual(sig,pattern_signature(self.view,renamed,cmp)['signature'])
        renamed_relation=copy.deepcopy(cmp)
        for item in renamed_relation['relations']:
            for relation in item['relations']:
                if relation['anchor_roles'] or relation['line_relation']!='same':relation['byte_delta']=45678
        self.assertEqual(sig,pattern_signature(self.view,renamed,renamed_relation)['signature'])
        other=compare(self.view,self.observation(''));self.assertNotEqual(sig,pattern_signature(self.view,self.observation(''),other)['signature'])
        different_type=copy.deepcopy(self.view);different_type['dependency_facts']['base_type']='unsigned int'
        self.assertNotEqual(sig,pattern_signature(different_type,obs,cmp)['signature'])

    def test_history_isolated_sequential_and_evidence_guard(self):
        from edgm_second.framework_run import new_run_ids
        first,second=new_run_ids(),new_run_ids();self.assertFalse(set(first.values())&set(second.values()));self.assertEqual(len(set(first.values())),3)
        with tempfile.TemporaryDirectory() as tmp:
            h=AnomalyHistory(Path(tmp)/'a.json','A','ONLINE_REAL');self.assertFalse(h.query('s'))
            f=dict(run_id='A',evidence_kind='ONLINE_REAL',action_id='x',anomaly_signatures=['s'])
            self.assertFalse(h.append(f,'source')['pattern_seen_before']['s']);self.assertTrue(h.append(f,'source')['source_duplicate'])
            self.assertFalse(h.query('s',reward_eligible_only=True))
            with self.assertRaises(ValueError):AnomalyHistory(Path(tmp)/'a.json','B','ONLINE_REAL')
            b=AnomalyHistory(Path(tmp)/'b.json','B','ONLINE_REAL');self.assertFalse(b.query('s'))
            with self.assertRaises(ValueError):b.append(dict(f,run_id='B',evidence_kind='SYNTHETIC_FIXTURE'),'source')

    def test_feedback_eligibility_and_three_observation_reproduction(self):
        normal=self.observation();cmp=compare(self.view,normal)
        kwargs=dict(action=self.action,run_id='test',kind='ONLINE_REAL',view=self.view,observations={'gcc':normal,'clang':normal},comparisons={'gcc':cmp,'clang':cmp},references={})
        self.assertTrue(make_feedback(**kwargs)['reward_eligible'])
        self.assertFalse(make_feedback(**dict(kwargs,kind='SYNTHETIC_FIXTURE'))['reward_eligible'])
        obs=self.observation(self.headers()[0]);bad=compare(self.view,obs)
        kwargs.update(observations={'gcc':obs,'clang':normal},comparisons={'gcc':bad,'clang':cmp})
        self.assertFalse(make_feedback(**kwargs)['reward_eligible'])
        reps=[dict(comparison=bad,diagnostic_fingerprint=diagnostic_fingerprint(obs))]*2
        f=make_feedback(**kwargs,reproductions={'gcc':reps});self.assertTrue(f['reward_eligible']);self.assertEqual(f['review_status']['gcc'],'REPRODUCIBLE_CANDIDATE')
        historical=make_feedback(**dict(kwargs,kind='HISTORICAL_DISCREPANCY_RECHECK'),reproductions={'gcc':reps})
        self.assertFalse(historical['reward_eligible']);self.assertEqual(historical['anomaly_records'][0]['evidence_status'],'HISTORICAL_DISCREPANCY_RECHECK')
        json.dumps(f)
        with self.assertRaises(ValueError):reviewed_status(f['anomaly_records'][0],'CONFIRMED_DEFECT')
        basis=dict(reviewed=True,analyst='unit-test-reviewer',analysis='controlled API test, not an actual finding',evidence_reference='SYNTHETIC_REVIEW_BASIS')
        self.assertTrue(reviewed_status(f['anomaly_records'][0],'CONFIRMED_DEFECT',basis)['confirmed_defect'])
        with self.assertRaises(ValueError):reviewed_status(dict(f['anomaly_records'][0],evidence_status='SYNTHETIC_FIXTURE'),'CONFIRMED_DEFECT',basis)

    def test_gcc_native_json_trace_units_and_children(self):
        a=self.view['targets'][0]['anchors'][0]
        raw=[dict(kind='error',message="cannot take address of bit-field 'x'",locations=[dict(caret=dict(file=a['file'],line=a['line'],**{'byte-column':a['column'],'display-column':999}))],
                  children=[dict(kind='note',message='auxiliary',locations=[])])]
        p=dict(self.process,stderr=json.dumps(raw));obs=parse(p,'gcc','15.1.0','legacy.json',self.sources)
        self.assertEqual(obs['diagnostics'][0]['byte_offset'],a['offset']);self.assertEqual(obs['diagnostics'][0]['raw_output_json_pointer'],'/0')
        self.assertEqual(obs['diagnostics'][1]['severity'],'note')
        unknown=parse(p,'gcc','UNRECORDED','legacy.json',self.sources)
        self.assertEqual(unknown['diagnostics'][0]['diagnostic_category'],'unknown')

    def test_online_repeat_schedule_and_precompile_barrier_with_injected_fixture(self):
        from edgm_second.aggregate_enrichment import plan
        from edgm_second.active_enrichment import enumerate_positions
        from edgm_second.unified_execution import online
        from edgm_second.source_edit import digest
        env=json.loads((PROJECT/'evidence/stage3/environment.json').read_text())
        with tempfile.TemporaryDirectory(dir=PROJECT) as tmp:
            root=Path(tmp);s=root/'S.c';s.write_text('int f(int x){return x+1;}')
            ctx,positions,_=enumerate_positions(s,env['runtime']['path']);r,data=plan(ctx,positions[0],'aggregate_direct')
            p0=root/'P0.c';p0.write_bytes(data);(root/'enrichment.json').write_text(json.dumps(r))
            a=CandidateAction.from_record(dict(seed_id='S',candidate_id='fixture',P0_id=digest(data),mr_id=r['mr_id'],position_id=r['position']['position_id'],
                enrichment_family='aggregate_direct',semantic_context_signature=r['semantic_context_signature'],directory=str(root),p0_file=str(p0)))
            out=root/'execution';calls=[]
            def runner(cmd,timeout):
                self.assertTrue((out/'oracle_before_compilation.json').exists());w=json.loads((out/'Oracle.json').read_text());calls.append(cmd)
                if 'gcc' in cmd[0]:return dict(command=cmd,status='ok',returncode=0,stderr='',stdout='')
                anchor=w['affected_uses'][0]['operator']['p1'];message="cannot assign to variable 'dst' with const-qualified data member 'value'"
                return dict(command=cmd,status='nonzero',returncode=1,stderr=f"{anchor['file']}:{anchor['line']}:{anchor['column']}: error: {message}\n",stdout='')
            with self.assertRaises(ValueError):online(a,out,env,{},'test',runner=runner)
            fb=online(a,out,env,{},'fixture',runner=runner,evidence_kind='SYNTHETIC_FIXTURE')
            self.assertEqual(len(calls),4);self.assertEqual(sum('gcc' in c[0] for c in calls),3)
            self.assertEqual(fb['reproduction_status']['gcc'],'STABLE_THREE_OBSERVATIONS');self.assertFalse(fb['reward_eligible'])
            self.assertEqual(fb['evidence_kind'],'SYNTHETIC_FIXTURE')


if __name__=='__main__':unittest.main()
