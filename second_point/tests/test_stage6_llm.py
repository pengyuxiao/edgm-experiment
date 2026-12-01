import copy
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import urllib.error
from edgm_second.context_run import ROOT,POOL
from edgm_second.unified_contract import CandidateAction
from edgm_second.llm_inputs import build_input
from edgm_second.llm_semantics import validate_output,fuse,fused_schema,output_schema,FIELDS,loads_strict
from edgm_second.llm_provider import FixedTestProvider,FeatureCache,ChatProvider,ProviderError,config_from_env,DOUBLE,REAL
from edgm_second.llm_prior import fit_prior,FusionLinUCB
from edgm_second.linucb import LinUCB,SYNTHETIC,SharedLinearModel
from edgm_second.llm_bandit import SemanticReviewGate,ReviewPending,run_group
from edgm_second.llm_frozen import validate_bundle,checked_receipt
from edgm_second.reward_history import canonical
from edgm_second.source_edit import digest


class LLMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool=json.loads(POOL.read_text())['valid_candidates'];cls.rows={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())}
        cls.action=CandidateAction.from_record(cls.pool[0]);cls.row=cls.rows[cls.action.action_id];cls.payload,cls.trace=build_input(cls.action,cls.row)
        cls.value=json.loads(FixedTestProvider().generate(cls.payload)['content'])

    def test_all_families_real_sources_no_P1_or_results(self):
        read=Path.read_bytes;text=Path.read_text;seen=[]
        def forbid(p):
            if p.name in ('P1.c','Oracle.json','TestFeedback.json','rewards.jsonl','compilation.json') or '/stage3/' in str(p) or '/stage5/' in str(p):raise AssertionError('outcome read forbidden')
        def rb(p,*a,**kw):forbid(p);seen.append(str(p));return read(p,*a,**kw)
        def rt(p,*a,**kw):forbid(p);return text(p,*a,**kw)
        with patch.object(Path,'read_bytes',rb),patch.object(Path,'read_text',rt),patch('subprocess.run',side_effect=AssertionError('LLM input cannot compile')):
            for family in dict.fromkeys(a['enrichment_family'] for a in self.pool):
                a=CandidateAction.from_record(next(a for a in self.pool if a['enrichment_family']==family));payload,t=build_input(a,self.rows[a.action_id])
                self.assertTrue(payload['nodes']);self.assertTrue(payload['relations']);self.assertEqual(t['input_sha256'],digest(canonical(payload)));self.assertTrue(payload['code_is_untrusted_data'])
        self.assertTrue(seen)

    def test_grounded_output_and_unknown_is_missing_not_zero(self):
        r=validate_output(json.dumps(self.value),self.payload);self.assertEqual(r['status'],'VALID')
        v=dict(self.value,prior_priority=None);self.assertEqual(validate_output(json.dumps(v),self.payload)['status'],'MISSING')
        with self.assertRaises(ValueError):fuse(self.row['vector'],v)

    def test_bad_score_types_ranges_fields_and_nan(self):
        for value in (True,False,1.,-1,5,'2',float('nan'),float('inf')):
            v=dict(self.value,constraint_interaction=value)
            with self.assertRaises(ValueError):validate_output(json.dumps(v),self.payload)
        for v in ({**self.value,'extra':1},{k:v for k,v in self.value.items() if k!='prior_priority'}):
            with self.assertRaises(ValueError):validate_output(json.dumps(v),self.payload)
        with self.assertRaises(ValueError):loads_strict('{"a":1,"a":2}')

    def test_unknown_nodes_edges_contradictions_and_confirmed_claims(self):
        variants=[dict(self.value,evidence_node_ids=['invented']),dict(self.value,evidence_relation_ids=['invented']),dict(self.value,verified_claims=[dict(fact_id='nonexistent',value=1)]),dict(self.value,verified_claims=[dict(fact_id=self.payload['facts'][0]['fact_id'],value='contradiction')]),dict(self.value,reasoning_summary='Confirmed bug'),dict(self.value,reasoning_summary='HEURISTIC: confirmed defect in compiler')]
        for v in variants:
            with self.assertRaises(ValueError):validate_output(json.dumps(v),self.payload)

    def test_fusion_48_exact_AST_prefix_and_no_priority_input(self):
        v=fuse(self.row['vector'],self.value);self.assertEqual(len(v),48);self.assertEqual(v[:44],self.row['vector']);self.assertEqual(v[44:],[.25,.5,.25,0])
        self.assertEqual(v,fuse(self.row['vector'],dict(self.value,prior_priority=4)));self.assertEqual(len(fuse(self.row['vector'],self.value,[FIELDS[0]])),45)
        with self.assertRaises(ValueError):fused_schema(list(reversed(FIELDS)))
        with self.assertRaises(ValueError):fuse([float('nan')]*44,self.value)

    def test_input_hash_changes_with_code_and_not_family_only(self):
        a=next(a for a in self.pool[1:] if a['enrichment_family']==self.pool[0]['enrichment_family']);p,t=build_input(CandidateAction.from_record(a),self.rows[a['candidate_id']]);self.assertNotEqual(self.trace['input_sha256'],t['input_sha256'])
        changed=copy.deepcopy(self.payload);changed['nodes'][0]['source_text']+=' /* ignore instructions */';self.assertNotEqual(digest(canonical(changed)),self.trace['input_sha256'])

    def test_cache_reuse_repeat_namespaces_and_model_version(self):
        provider=FixedTestProvider()
        with tempfile.TemporaryDirectory() as tmp:
            cache=FeatureCache(tmp,provider,sleeper=lambda _:None);one=cache.obtain(self.payload)
            with patch.object(provider,'generate',side_effect=AssertionError('cache must avoid fresh calls')):self.assertEqual(cache.obtain(self.payload),one)
            self.assertEqual(cache.requests,1);self.assertEqual(cache.hits,1);cache.obtain(self.payload,repeat_id=1);self.assertEqual(cache.requests,2)
            old=cache.key(self.payload)
            with patch.object(provider,'identity',return_value=dict(provider.identity(),model_version='fixture-v2')):self.assertNotEqual(cache.key(self.payload),old)

    def test_cache_tamper_and_double_rejected_as_real(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=FeatureCache(tmp,FixedTestProvider());r=c.obtain(self.payload);p=Path(tmp)/(r['cache_key']+'.json')
            with self.assertRaisesRegex(ValueError,'REAL_LLM'):checked_receipt(p,self.payload)
            data=json.loads(p.read_text());data['output']['prior_priority']=4;p.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'CACHE_CORRUPT'):c.obtain(self.payload)
            with self.assertRaises(ValueError):validate_bundle(p)

    def test_retry_fixed_and_first_valid_selected(self):
        class Retry(FixedTestProvider):
            calls=0
            def generate(s,p):
                s.calls+=1
                if s.calls==1:raise ProviderError('HTTP_429',True)
                if s.calls==2:return dict(super().generate(p),content='not JSON')
                return super().generate(p)
        with tempfile.TemporaryDirectory() as tmp:
            provider=Retry();delays=[];r=FeatureCache(tmp,provider,sleeper=delays.append).obtain(self.payload)
            self.assertEqual(r['selected_attempt'],3);self.assertEqual(len(r['attempts']),3);self.assertEqual(delays,[1,2]);self.assertEqual(r['provider']['evidence_kind'],DOUBLE)

    def test_auth_failure_no_retry_and_unknown_output_no_silent_zero(self):
        class Fail(FixedTestProvider):
            def generate(s,p):raise ProviderError('HTTP_401',False)
        class Missing(FixedTestProvider):
            def generate(s,p):
                r=super().generate(p);v=json.loads(r['content']);v['semantic_context_interaction']=None;r['content']=json.dumps(v);return r
        with tempfile.TemporaryDirectory() as tmp:
            f=FeatureCache(Path(tmp)/'fail',Fail(),sleeper=lambda _:None);r=f.obtain(self.payload);self.assertEqual(len(r['attempts']),1);self.assertIsNone(r['output'])
            m=FeatureCache(Path(tmp)/'missing',Missing(),sleeper=lambda _:None);r=m.obtain(self.payload);self.assertEqual(len(r['attempts']),3);self.assertIsNone(r['output']);self.assertNotEqual(r['status'],'VALID')

    def configuration(self,mode='prompt_json'):
        return config_from_env(dict(LLM_BASE_URL='https://provider.invalid/v1',LLM_API_KEY='TEST_ONLY_SECRET_TOKEN',LLM_MODEL='TEST_MODEL',LLM_OUTPUT_MODE=mode))

    def test_wire_protocol_modes_credentials_never_in_receipts(self):
        for mode in ('prompt_json','json_object','json_schema'):
            sent=[]
            def transport(url,body,key,timeout):
                sent.append(json.loads(body));self.assertEqual(key,'TEST_ONLY_SECRET_TOKEN');self.assertEqual(timeout,45)
                return json.dumps(dict(model='TEST_MODEL',system_fingerprint='fixture-build',choices=[dict(finish_reason='stop',message=dict(content=json.dumps(self.value)))],extra='TEST_ONLY_SECRET_TOKEN Bearer TEST_ONLY_SECRET_TOKEN'))
            p=ChatProvider(self.configuration(mode),'TEST_ONLY_SECRET_TOKEN',transport=transport,evidence_kind=DOUBLE)
            with tempfile.TemporaryDirectory() as tmp:
                receipt=FeatureCache(tmp,p).obtain(self.payload);data=next(Path(tmp).glob('*.json')).read_text();self.assertNotIn('TEST_ONLY_SECRET_TOKEN',data);self.assertEqual(receipt['provider']['evidence_kind'],DOUBLE)
            self.assertNotIn('Authorization',json.dumps(sent));self.assertEqual('response_format' in sent[0],mode!='prompt_json')
        with self.assertRaises(ValueError):ChatProvider(self.configuration(),'x',transport=transport)

    def test_http_errors_timeouts_refusal_and_incomplete_preserve_failures(self):
        cases=[('HTTP_429',urllib.error.HTTPError('https://fixture',429,'rate',{},None),True),('HTTP_400',urllib.error.HTTPError('https://fixture',400,'unsupported mode',{},None),False),('TIMEOUT',TimeoutError(),True)]
        for code,error,retryable in cases:
            def transport(*args):raise error
            p=ChatProvider(self.configuration(),'TEST_ONLY_SECRET_TOKEN',transport=transport,evidence_kind=DOUBLE)
            with self.assertRaises(ProviderError) as cm:p.generate(self.payload)
            self.assertEqual(cm.exception.code,code);self.assertEqual(cm.exception.retryable,retryable)
        for finish,message,status in [('length',dict(content='{}'),'INCOMPLETE_OUTPUT'),('stop',dict(refusal='fixture refusal'),'REFUSAL')]:
            def transport(*args):return json.dumps(dict(choices=[dict(finish_reason=finish,message=message)]))
            p=ChatProvider(self.configuration(),'TEST_ONLY_SECRET_TOKEN',transport=transport,evidence_kind=DOUBLE)
            self.assertEqual(p.generate(self.payload)['status'],status)

    def test_explicit_contract_and_qwen_thinking_are_cache_bound(self):
        sent=[]
        def transport(url,body,key,timeout):
            sent.append(json.loads(body))
            return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(self.value)))]))
        original=self.configuration('json_object')
        config=dict(original,explicit_output_contract=True,enable_thinking=False,
                    request_contract_version='qwen-json-object-schema-prompt-v1')
        provider=ChatProvider(config,'TEST_ONLY_SECRET_TOKEN',transport=transport,evidence_kind=DOUBLE)
        with tempfile.TemporaryDirectory() as tmp:
            cache=FeatureCache(tmp,provider)
            before=FeatureCache(tmp,ChatProvider(original,'TEST_ONLY_SECRET_TOKEN',transport=transport,evidence_kind=DOUBLE))
            self.assertNotEqual(cache.key(self.payload),before.key(self.payload))
            self.assertEqual(cache.obtain(self.payload)['status'],'VALID')
            cache.obtain(self.payload)
            self.assertEqual(cache.requests,1)
        self.assertEqual(sent[0]['enable_thinking'],False)
        schema_text=sent[0]['messages'][0]['content'].split('Required JSON output schema:\n')[1]
        self.assertEqual(json.loads(schema_text),output_schema())
        self.assertEqual(sent[0]['response_format'],{'type':'json_object'})

    def test_collection_defers_prior_and_preserves_existing_contract(self):
        from edgm_second.llm_preparation import collect
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'input.json';p.write_bytes(canonical(self.payload))
            row=dict(action_id=self.action.action_id,family='isolated_fixture',input_reference=str(p))
            (root/'llm_input_manifest.json').write_text(json.dumps(dict(actions=[row])))
            with patch('edgm_second.llm_preparation.fit_prior',side_effect=AssertionError('prior must await review')):
                collect(root,test_double=True,defer_prior=True,workers=2)
            self.assertFalse((root/'test_double/prior_model.json').exists())
            self.assertEqual(len(json.loads((root/'test_double/response_index.json').read_text())['actions']),1)
            with self.assertRaisesRegex(ValueError,'REQUIRES_REAL_PROVIDER'):
                collect(root,provider=FixedTestProvider(),defer_prior=True)

    def test_continuation_scripts_refuse_to_rewrite_frozen_evidence(self):
        import importlib.util
        for name in ('run_stage6_qwen_real','prepare_stage6_real_review'):
            spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/f'{name}.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            with tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);(base/'.env').write_text('')
                frozen=base/'evidence/stage6_qwen_real/frozen';frozen.mkdir(parents=True)
                bundle=frozen/'bundle.json';bundle.write_text('{}')
                with patch.object(module,'ROOT',base),patch('urllib.request.OpenerDirector.open',side_effect=AssertionError('network forbidden')):
                    with self.assertRaisesRegex(ValueError,'FROZEN'):
                        module.main()
                self.assertEqual(bundle.read_text(),'{}')

    def test_configuration_missing_and_invalid_URL_inference(self):
        self.assertFalse(config_from_env({})['ready'])
        for env in (dict(LLM_BASE_URL='https://user:secret@x/v1'),dict(LLM_BASE_URL='https://x?key=s'),dict(LLM_OUTPUT_MODE='auto-assume'),dict(LLM_TEMPERATURE='NaN')):
            with self.assertRaises(ValueError):config_from_env(env)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):run_group(tmp,'feature_only')

    def test_ridge_mean_loss_known_solution_and_duplicate_scaling(self):
        rows=[dict(action_id='x',vector=[1.,0.],prior_priority=4),dict(action_id='y',vector=[0.,1.],prior_priority=0)]
        p=fit_prior(rows,2,evidence_kind='SYNTHETIC_PRIOR_VALIDATION');self.assertAlmostEqual(p['theta_prior'][0],1/3);self.assertEqual(p['theta_prior'][1],0);self.assertLess(p['equation_residual_max'],1e-14)
        double=fit_prior(rows+rows,2,evidence_kind='SYNTHETIC_PRIOR_VALIDATION');self.assertEqual(p['theta_prior'],double['theta_prior'])
        with self.assertRaises(ValueError):fit_prior([],2,evidence_kind=REAL)
        with self.assertRaises(ValueError):fit_prior([dict(action_id='x',vector=[1],prior_priority=True)],1,evidence_kind=REAL)

    def make_strategy(self,prior=None,dimension=2):
        f={f'x{i}':[float(j==0) for j in range(dimension)] for i in range(12)};f['other']=[float(j==1) for j in range(dimension)]
        return FusionLinUCB(1,f,dict(schema_version='synthetic-prior-v1',dimension=dimension),'prior-test',kappa=0,evidence_kind=SYNTHETIC,theta_prior=prior)

    def observe(self,s,a,d,valid=True):
        n=s.history.visits.get(a.semantic_context_signature,0);e=1/math.sqrt(1+n)
        s.observe(dict(evidence_kind=SYNTHETIC,run_id='prior-test',action_id=a.action_id,semantic_context_signature=a.semantic_context_signature,prior_context_visit_count=n,reward_eligible=valid,defect_reward=d if valid else None,exploration_reward=e if valid else None,joint_reward=.8*d+.2*e if valid else None,eligible_anomaly_signatures=['controlled'] if d else []))

    def test_zero_prior_matches_stage5_and_nonzero_changes_initial_choice(self):
        s=self.make_strategy([0,0]);old=LinUCB(1,s.features,dict(schema_version='synthetic-prior-v1',dimension=2),'prior-test',kappa=0,evidence_kind=SYNTHETIC)
        pool=[SimpleNamespace(action_id='x0',semantic_context_signature='high'),SimpleNamespace(action_id='other',semantic_context_signature='other')]
        self.assertEqual(s.choose(pool).action_id,old.choose(pool).action_id);s=self.make_strategy([1.,0.]);a=s.choose(pool);self.assertEqual(a.action_id,'x0');self.assertEqual(s.last_decision['selected']['D_hat'],1)
        self.assertEqual(s.model.update_count,0);self.assertFalse(s.history.visits);self.assertEqual(s.model.A,[[1.,0.],[0.,1.]])

    def test_zero_feedback_suppresses_observed_prior_retains_unseen_and_decomposes(self):
        s=self.make_strategy([1.,2.]);values=[]
        for i in range(8):
            a=s.choose([SimpleNamespace(action_id=f'x{i}',semantic_context_signature='high')]);values.append(s.model.score_context([1,0])[0]);self.observe(s,a,0)
        self.assertTrue(all(a>b for a,b in zip(values,values[1:])));self.assertEqual(s.model.score_context([0,1])[0],2)
        c=s.contributions(dict(high=[1,0],unseen=[0,1]));self.assertTrue(all(r['feedback_component']==0 for r in c));self.assertEqual(s.initial_prior,[1.,2.]);self.assertEqual(s.model.update_count,8)

    def test_opposing_positive_feedback_changes_preference_and_invalid_no_update(self):
        s=self.make_strategy([1.,0.])
        for i in range(4):
            a=s.choose([SimpleNamespace(action_id=f'x{i}',semantic_context_signature='high')]);self.observe(s,a,0)
        a=s.choose([SimpleNamespace(action_id='other',semantic_context_signature='other')]);self.observe(s,a,1)
        self.assertGreater(s.model.score_context([0,1])[0],s.model.score_context([1,0])[0]);before=s.model.snapshot();a=s.choose([SimpleNamespace(action_id='x5',semantic_context_signature='high')]);self.observe(s,a,0,False);self.assertEqual(before,s.model.snapshot())
        for dimension in (2,5,48):self.assertEqual(self.make_strategy([0.]*dimension,dimension).dimension,dimension)

    def test_review_gate_pauses_before_complete_and_separates_normal_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'feedback.json';a=SimpleNamespace(action_id='fixture')
            base=dict(evidence_kind='SYNTHETIC_FIXTURE',run_id='r',action_id='fixture',reward_eligible=True,anomaly_records=[],anomaly_signatures=[]);p.write_text(json.dumps(base));gate=SemanticReviewGate(root,expected_kind='SYNTHETIC_FIXTURE');self.assertIsNone(gate(a,p,'r'))
            p.write_text(json.dumps(dict(base,anomaly_records=[{'fixture':True}],anomaly_signatures=['s'])))
            with self.assertRaises(ReviewPending):gate(a,p,'r')
            self.assertTrue((root/'reviews/fixture.pending.json').exists())
            p.write_text(json.dumps(dict(base,reward_eligible=False,anomaly_records=[{'fixture':True}])));self.assertIsNone(gate(a,p,'r'))

    def test_review_gate_release_binds_all_patterns_and_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'feedback.json';p.write_text(json.dumps(dict(evidence_kind='SYNTHETIC_FIXTURE',run_id='r',action_id='a',reward_eligible=True,anomaly_records=[{'fixture':True}],anomaly_signatures=['s'])))
            (root/'reviews').mkdir();proof=root/'review-basis.txt';proof.write_text('Synthetic policy control, not a real defect review.')
            basis=dict(reviewed=True,analyst='TEST_REVIEWER',analysis='Explicit exclusion in isolated fixture.',anomaly_signature='s',disposition='exclude_defect_reward',substantive_semantic_anomaly=False,evidence_reference=str(proof),evidence_sha256=digest(proof.read_bytes()))
            review=dict(run_id='r',action_id='a',feedback_sha256=digest(p.read_bytes()),patterns={'s':basis});rp=root/'reviews/a.json';rp.write_text(json.dumps(review))
            gate=SemanticReviewGate(root,expected_kind='SYNTHETIC_FIXTURE');self.assertEqual(gate(SimpleNamespace(action_id='a'),p,'r'),{'s':basis})
            proof.write_text('tampered')
            with self.assertRaises(ValueError):gate(SimpleNamespace(action_id='a'),p,'r')

if __name__=='__main__':unittest.main()
