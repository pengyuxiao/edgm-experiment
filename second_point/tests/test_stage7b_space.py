import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from edgm_second.context_run import ROOT
from edgm_second.environment import load_config,inspect_environment
from edgm_second.active_enrichment import enumerate_positions
from edgm_second.stage7b_seeds import KINDS,normalized_hash
from edgm_second.stage7b_registry import configuration,Stage7BRegistry,ISOLATED,LEGACY
from edgm_second.stage7b_transform import plan,build,replay,render,scan,verify,FORMS
from edgm_second.stage7b_features import fit_schema,encode,analyze,extract_new
from edgm_second.stage7b_pool import choose_positions
from edgm_second.unified_contract import MRRegistry,CandidateAction
from edgm_second.unified_execution import online,checked_oracle
from edgm_second.reward_history import RewardHistory,canonical
from edgm_second.source_edit import digest
from edgm_second.seeds import validate_seed
from edgm_second.linucb import LinUCB


class Stage7BSpaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
        cls.env=json.loads((ROOT/'evidence/stage7a/environment.json').read_text());cls.runtime=cls.env['runtime']['path']
        cls.config=configuration(ROOT/'evidence/stage7a/mr_registry.json');cls.registry=Stage7BRegistry(cls.config)
        cls.source=cls.root/'source.c';cls.source.write_text('int identity(int x){return x+0;}\nint main(void){return identity(7);}\n')
        cls.ctx,positions,_=enumerate_positions(cls.source,cls.runtime,allowed_kinds=KINDS);cls.position=positions[0]
        cls.serial=0

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def case(self,number=4,depth=1,form='direct',ctx=None,position=None):
        type(self).serial+=1;folder=self.root/f'case_{self.serial}';folder.mkdir()
        ctx=ctx or self.ctx;position=position or self.position
        e,data=plan(ctx,position,number,depth,form);p0=folder/'P0.c';p0.write_bytes(data);e['p0_file']=str(p0)
        (folder/'enrichment.json').write_text(json.dumps(e));p1=folder/'P1.c'
        # Unit-only admission stub, deliberately never written as production evidence.
        admission=dict(status='valid',sha256=digest(data),source_unchanged=True,checks={c:dict(status='ok',returncode=0) for c in ('gcc','clang')})
        w,out=build(p0,p1,self.runtime,admission,e);p1.write_bytes(out)
        return folder,e,w

    def test_52_enabled_distinct_from_all_60_installed(self):
        self.assertEqual(len(self.registry.ids),52);self.assertEqual(len(MRRegistry().ids),3)
        self.assertEqual(len(MRRegistry(include_stage7a=True).ids),60)
        self.assertFalse(set(ISOLATED)&set(self.registry.ids));self.assertEqual(set(LEGACY.values()),set(MRRegistry().ids))

    def test_configuration_rejects_quarantined_strategy(self):
        c=copy.deepcopy(self.config);c['entries'][13]['enabled']=True
        with self.assertRaises(ValueError):Stage7BRegistry(c)

    def test_configuration_rejects_number_and_internal_mapping_changes(self):
        for field in ('number','internal_id'):
            c=copy.deepcopy(self.config);c['entries'][4][field]='MR99'
            with self.assertRaises(ValueError):Stage7BRegistry(c)

    def test_normalized_source_dedup_ignores_comments_not_tokens(self):
        self.assertEqual(normalized_hash(b'int x; /* 1 */'),normalized_hash(b'int  x; // two\n'))
        self.assertNotEqual(normalized_hash(b'char *s="/*x*/";'),normalized_hash(b'char *s="";'))
        self.assertNotEqual(normalized_hash(b'int x=1;'),normalized_hash(b'int x=2;'))

    def test_all_49_new_enabled_cores_construct_and_replay_without_compiler(self):
        with patch('subprocess.run',side_effect=AssertionError('Oracle may not compile')):
            for mr in self.config['enabled_numbers']:
                if int(mr[2:])<=3:continue
                with self.subTest(mr=mr):
                    folder,e,w=self.case(int(mr[2:]),1,'direct')
                    self.assertTrue(self.registry.replay(w));self.assertEqual(w['mr_id'],mr)
                    self.assertTrue((folder/'P1.c').exists());self.assertTrue(w['proof']['original_computation_link'])

    def test_all_typed_adapters_preserve_AST_return_and_parameter_kind(self):
        for typ,kind in [('unsigned int','UINT'),('short','SHORT'),('unsigned short','USHORT'),('signed char','SCHAR'),('unsigned char','UCHAR')]:
            path=self.root/(kind+'.c');path.write_text(f'{typ} f({typ} x){{return x;}}\n')
            ctx,positions,_=enumerate_positions(path,self.runtime,allowed_kinds=KINDS)
            folder,e,w=self.case(7,2,'nested_record',ctx,positions[0])
            self.assertTrue(self.registry.replay(w));self.assertEqual(w['proof']['p0_ast']['flow']['input_kind'],kind)
            self.assertEqual(w['proof']['original_computation_link']['actual_input_read']['source_text'],'x')

    def test_unsigned_limb_model_full_domain_boundaries(self):
        for v in (0,1,65535,65536,2147483647,2147483648,4294967295):
            low=v&65535;high=v>>16
            self.assertLessEqual(max(low,high),2147483647)
            self.assertEqual(low|(high<<16),v)

    def test_wrapper_forms_have_real_AST_dependencies(self):
        for form in FORMS:
            _,e,w=self.case(7,3,form)
            kinds=[n['anchor']['kind'] for n in w['proof']['p0_ast']['nodes']]
            self.assertGreater(kinds.count('CALL_EXPR'),3)
            if form in ('record','nested_record'):self.assertIn('MEMBER_REF_EXPR',kinds)
            if form=='control':self.assertIn('IF_STMT',kinds)
            if form=='callback':self.assertTrue(any(n['type']['pointee_kind']=='FUNCTIONPROTO' for n in w['proof']['p0_ast']['nodes'] if n['type'].get('pointee_kind')))

    def test_unproved_depth_and_wrapper_fail_closed(self):
        for depth,form in [(4,'direct'),(1,'arbitrary')]:
            with self.assertRaises(ValueError):self.case(4,depth,form)

    def test_value_proof_and_signature_cannot_be_forged(self):
        folder,e,w=self.case();data=(folder/'P0.c').read_bytes()
        for key in ('semantic_context_signature','value_preservation'):
            bad=copy.deepcopy(e)
            if key=='semantic_context_signature':bad[key]='0'*64
            else:bad[key]['original_read_evaluated_once']=False
            with self.assertRaises(ValueError):verify(bad,self.ctx.data,data,self.runtime)

    def test_wrong_original_identity_or_extra_edit_is_rejected(self):
        folder,e,w=self.case();data=(folder/'P0.c').read_bytes()
        bad=copy.deepcopy(e);bad['position']['declaration']['usr']='unrelated'
        with self.assertRaises(ValueError):verify(bad,self.ctx.data,data,self.runtime)
        bad=copy.deepcopy(e);bad['edits'].append(dict(start=len(self.ctx.data),end=len(self.ctx.data),before='',after=';'))
        with self.assertRaises(ValueError):verify(bad,self.ctx.data,data,self.runtime)

    def test_admission_requires_actual_two_compiler_success_and_source_hash(self):
        folder,e,w=self.case();p0=folder/'P0.c'
        for admission in [dict(status='valid',sha256='wrong',source_unchanged=True),dict(status='valid',sha256=digest(p0.read_bytes()),source_unchanged=True,checks={'gcc':dict(status='ok',returncode=0)})]:
            with self.assertRaises(ValueError):build(p0,folder/'other.c',self.runtime,admission,e)

    def test_P1_and_oracle_target_tampering_rejected(self):
        folder,e,w=self.case(59);self.assertEqual(len(w['targets']),2)
        self.assertEqual(e['semantic_context']['constraint_relation'],'multiple_rules_shared_declaration')
        changed=copy.deepcopy(w);changed['targets'][0]['category']='invented'
        with self.assertRaises(ValueError):self.registry.replay(changed)
        p1=folder/'P1.c';p1.write_bytes(p1.read_bytes()+b'\n')
        with self.assertRaises(ValueError):self.registry.replay(w)

    def test_precompile_feature_extraction_never_reads_outcomes(self):
        _,e,w=self.case(7,2,'record');facts=extract_new(self.ctx,e,w['proof']['p0_ast'],'MR07')
        self.assertEqual(facts['input_kind'],'INT');self.assertEqual(facts['expression_kind'],'BINARY_OPERATOR')
        self.assertNotIn('returncode',facts);self.assertNotIn('defect_reward',facts)
        self.assertEqual(facts['record_depth'],1)

    def test_frozen_encoder_drops_constants_duplicates_with_explicit_missing_contract(self):
        rows=[dict(facts=dict(mr_number='MR04',input_kind='INT',original_ast_depth=i,related_declarations=None)) for i in (2,4,8)]
        schema=fit_schema(rows);vectors=[encode(r['facts'],schema) for r in rows]
        self.assertEqual(len({tuple(v) for v in vectors}),3)
        self.assertTrue(schema['excluded']);self.assertTrue(schema['dimension']>0)
        bad=copy.deepcopy(rows[0]['facts']);bad['input_kind']='UINT'
        with self.assertRaises(ValueError):encode(bad,schema)
        bad=copy.deepcopy(rows[0]['facts']);bad['related_declarations']=0
        with self.assertRaises(ValueError):encode(bad,schema)
        for r,v in zip(rows,vectors):r['vector']=v;r['facts']['mr_number']='MR04'
        report=analyze(rows,schema);self.assertFalse(report['constants']);self.assertFalse(report['exact_duplicate_columns'])

    def test_selection_has_no_diagnostic_inputs_and_no_rename_padding(self):
        p=copy.deepcopy(self.position);q=copy.deepcopy(p);q['position_id']='other';q['function_usr']='different';q['read']['start_offset']+=1
        selected=choose_positions([p,q],4,1)
        self.assertEqual(len(selected),2);self.assertNotEqual(selected[0]['position_id'],selected[1]['position_id'])
        self.assertEqual(len(choose_positions([p],2,1)),1)

    def test_shared_model_accepts_new_schema_dimension_and_multiple_new_MRs(self):
        from types import SimpleNamespace
        features={'a':[1.,0.,.2],'b':[0.,1.,.8]};schema=dict(schema_version='ast-context-stage7b-v2',dimension=3)
        model=LinUCB(20261130,features,schema,'unit',.8,1.)
        actions=[SimpleNamespace(action_id=k,semantic_context_signature=k,mr_id='MR04' if k=='a' else 'MR60') for k in features]
        self.assertIn(model.choose(actions),actions);self.assertEqual(model.model.dimension,3)
        self.assertEqual(model.model.update_count,0)

    def test_real_new_action_unified_reward_and_recovery_without_recompile(self):
        folder,e,_=self.case(7,2,'callback');p0=folder/'P0.c';admission=validate_seed(p0,self.env)
        self.assertEqual(admission['status'],'valid')
        seed_id=self.source.stem;identity=dict(seed_id=seed_id,P0_id=e['p0_sha256'],mr_id=e['mr_id'],position_id=e['position']['position_id'],enrichment_family=e['enrichment_family'],semantic_context_signature=e['semantic_context_signature'])
        aid=digest(canonical(identity));identity['candidate_id']=aid
        action=CandidateAction(aid,seed_id,e['p0_sha256'],e['p0_sha256'],e['mr_id'],e['position']['position_id'],e['enrichment_family'],e['semantic_context_signature'],identity,str(folder/'admission.json'),str(folder/'enrichment.json'),str(p0))
        (folder/'admission.json').write_text(json.dumps(admission));history=RewardHistory(folder/'journal.jsonl','real-unit',registry=self.registry)
        history.begin(action,dict(round_id=1));f=online(action,folder/'execution',self.env,{},'real-unit',registry=self.registry)
        self.assertTrue(f['oracle_valid']);self.assertEqual({o['comparison']['status'] for o in f['compiler_observations'].values()},{'NORMAL'})
        reward=history.consume(action,folder/'execution/TestFeedback.json');self.assertEqual(reward['defect_reward'],0)
        with patch('subprocess.run',side_effect=AssertionError('recovery must not compile')):
            recovered=RewardHistory(folder/'journal.jsonl','real-unit',registry=self.registry)
        self.assertEqual(history.snapshot(),recovered.snapshot())
        (folder/'execution/P1.c').write_text('int changed;')
        with self.assertRaises(ValueError):RewardHistory(folder/'journal.jsonl','real-unit',registry=self.registry)

    def fixture_pool(self):
        from edgm_second.stage7b_pool import read
        type(self).serial+=1;root=self.root/f'fixture_pool_{self.serial}';root.mkdir()
        records=[];rows=[]
        for number in (4,7):
            folder,e,w=self.case(number,2,'record');ast=w['proof']['p0_ast'];facts=extract_new(self.ctx,e,ast,f'MR{number:02d}')
            identity=dict(seed_id=self.source.stem,P0_id=e['p0_sha256'],mr_id=e['mr_id'],position_id=e['position']['position_id'],enrichment_family=e['enrichment_family'],semantic_context_signature=e['semantic_context_signature'])
            aid=digest(canonical(identity));record=dict(candidate_id=aid,**identity,mr_number=e['mr_id'],directory=str(folder),p0_file=str(folder/'P0.c'),s_sha256=e['s_sha256'],source_kind='Enriched',
                preconditions=dict(P0_dual_accepted=True,independent_oracle_constructed=True,oracle_replayed=True,P1_compiled=False))
            records.append(record);rows.append(dict(action_id=aid,seed_id=self.source.stem,p0_id=e['p0_sha256'],semantic_context_signature=e['semantic_context_signature'],schema_version='ast-context-stage7b-v2',facts=facts))
            admission=validate_seed(folder/'P0.c',self.env);(folder/'P0_validation.json').write_text(json.dumps(admission))
        schema=fit_schema(rows)
        for row in rows:row['vector']=encode(row['facts'],schema)
        (root/'feature_schema.json').write_text(json.dumps(schema));(root/'feature_vectors.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows))
        (root/'candidate_pool.json').write_text(json.dumps(dict(schema_version='stage7b-candidate-pool-v1',valid_candidates=records)))
        (root/'enabled_mr_registry.json').write_text(json.dumps(self.config))
        (root/'seed_pool_partition.json').write_text(json.dumps(dict(groups=dict(engineering=[dict(seed_id=self.source.stem,sha256=digest(self.source.read_bytes()))],preexperiment=[],formal_reserve=[]))))
        (root/'candidate_generation_plan.json').write_text(json.dumps(dict(partition_sha256=digest((root/'seed_pool_partition.json').read_bytes()),enabled_config_sha256=digest((root/'enabled_mr_registry.json').read_bytes()))))
        self.rebind_fixture(root);return root

    def rebind_fixture(self,root):
        plan_sha=digest((root/'candidate_generation_plan.json').read_bytes())
        pool=json.loads((root/'candidate_pool.json').read_text());pool['generation_plan_sha256']=plan_sha;(root/'candidate_pool.json').write_text(json.dumps(pool))
        (root/'feature_predecision_boundary.json').write_text(json.dumps(dict(created_ns=1,plan_sha256=plan_sha,pool_sha256=digest((root/'candidate_pool.json').read_bytes()),schema_sha256=digest((root/'feature_schema.json').read_bytes()),vectors_sha256=digest((root/'feature_vectors.jsonl').read_bytes()))))

    def test_new_pool_loader_and_reserve_isolation(self):
        from edgm_second.stage7b_integration import inputs
        root=self.fixture_pool();actions,schema,features,hashes,registry=inputs(root)
        self.assertEqual(len(actions),2);self.assertEqual(len(features),2)
        pool=json.loads((root/'candidate_pool.json').read_text());pool['valid_candidates'][0]['seed_id']='sealed_reserve'
        (root/'candidate_pool.json').write_text(json.dumps(pool));self.rebind_fixture(root)
        with self.assertRaises(ValueError):inputs(root)

    def test_frozen_features_cannot_be_replaced_by_rehashed_forged_vector(self):
        from edgm_second.stage7b_integration import inputs
        root=self.fixture_pool();rows=[json.loads(x) for x in (root/'feature_vectors.jsonl').read_text().splitlines()]
        rows[0]['vector'][0]=.34567;(root/'feature_vectors.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows));self.rebind_fixture(root)
        with self.assertRaisesRegex(ValueError,'ENCODER'):inputs(root)

    def test_both_real_policy_drivers_new_schema_and_no_compile_recovery(self):
        from edgm_second import bandit_run,random_baseline
        root=self.fixture_pool()
        for name,driver in [('random',random_baseline),('linucb',bandit_run)]:
            kwargs=dict(root=root/name,budget=2,pool_path=root/'candidate_pool.json',registry=self.registry)
            if name=='linucb':kwargs['feature_root']=root
            first=driver.run(**kwargs);self.assertEqual(first['completed_actions'],2);self.assertEqual(set(first['mr_distribution']),{'MR04','MR07'})
            with patch.object(driver,'online',side_effect=AssertionError('recovery cannot compile')):second=driver.run(**kwargs)
            self.assertEqual(first,second)
            if name=='linucb':self.assertEqual(first['model_update_count'],2)

    def test_new_pool_without_formal_eligibility_registry_fails_before_execution(self):
        from edgm_second import bandit_run,random_baseline
        root=self.fixture_pool()
        for name,driver in [('random',random_baseline),('linucb',bandit_run)]:
            kwargs=dict(root=root/('unconfigured_'+name),budget=1,pool_path=root/'candidate_pool.json')
            if name=='linucb':kwargs['feature_root']=root
            with patch.object(driver,'online',side_effect=AssertionError('must reject before execution')):
                with self.assertRaisesRegex(ValueError,'ELIGIBILITY_REGISTRY'):driver.run(**kwargs)

    def test_mutated_parameter_not_accepted_as_pure_original_read(self):
        path=self.root/'mutated_parameter.c';path.write_text('int f(int x){x++;return x+1;}\n')
        _,positions,_=enumerate_positions(path,self.runtime,allowed_kinds=KINDS);self.assertFalse(positions)

    def test_function_argument_and_return_original_contexts(self):
        path=self.root/'calls.c';path.write_text('int f(int x){return x;} int g(int y){return f(y);}\n')
        ctx,positions,_=enumerate_positions(path,self.runtime,allowed_kinds=KINDS)
        self.assertEqual({p['operation']['kind'] for p in positions},{'CALL_EXPR','RETURN_STMT'})
        for p in positions:
            _,e,w=self.case(7,2,'callback',ctx,p)
            self.assertTrue(self.registry.replay(w));self.assertEqual(w['proof']['original_computation_link']['actual_operation_P0']['kind'],p['operation']['kind'])

    def test_cache_rechecks_original_source_bytes(self):
        path=self.root/'cache_source.c';path.write_text('int f(int x){return x+0;}\n')
        ctx,positions,_=enumerate_positions(path,self.runtime,allowed_kinds=KINDS);folder,e,w=self.case(7,1,'direct',ctx,positions[0])
        scan(folder/'P0.c',self.runtime,e);path.write_text('int f(int x){return x+1;}\n')
        with self.assertRaises(ValueError):scan(folder/'P0.c',self.runtime,e)

    def test_witness_summary_metadata_cannot_change_without_proof(self):
        _,e,w=self.case(7)
        for key,value in [('depth',3),('prefix','forged'),('mr_id','MR08'),('flow_model','forged')]:
            bad=copy.deepcopy(w);bad[key]=value
            with self.assertRaises(ValueError):self.registry.replay(bad)

    def test_missing_admission_evidence_prevents_reward_commit(self):
        root=self.fixture_pool();records=json.loads((root/'candidate_pool.json').read_text())['valid_candidates'];action=CandidateAction.from_record(records[0])
        folder=self.root/'missing_admission';folder.mkdir();h=RewardHistory(folder/'journal.jsonl','missing-evidence',registry=self.registry);h.begin(action,dict(round_id=1))
        f=online(action,folder/'execution',self.env,{},'missing-evidence',registry=self.registry);self.assertTrue(f['oracle_valid'])
        Path(action.admission_reference).unlink()
        with self.assertRaises(FileNotFoundError):h.consume(action,folder/'execution/TestFeedback.json')
        self.assertFalse(h.records);self.assertFalse(h.consumed)

    def test_sampling_freeze_uses_static_facts_and_preserves_selection(self):
        from edgm_second.stage7b_integration import freeze_smoke_selection
        root=self.fixture_pool();(root/'smoke_sampling_policy.json').write_text(json.dumps(dict(schema_version='stage7b-static-coverage-sampling-v1')))
        (root/'untrusted_P1_diagnostics.json').write_text('{"force_selection":"forged"}')
        first=freeze_smoke_selection(root);second=freeze_smoke_selection(root)
        self.assertEqual(first,second);self.assertEqual(len(first['action_ids']),2)
        (root/'smoke_sampling_policy.json').write_text(json.dumps(dict(schema_version='wrong')))
        with self.assertRaises(ValueError):freeze_smoke_selection(root)

    def test_MR_derived_label_columns_are_not_duplicated_as_independent_features(self):
        rows=[dict(facts=dict(mr_number=mr,constraint_category=category,original_ast_depth=n)) for mr,category,n in [('MR04','one',2),('MR04','one',3),('MR07','two',4),('MR07','two',5)]]
        schema=fit_schema(rows)
        self.assertFalse(any(d['field']=='constraint_category' for d in schema['dimensions']))
        self.assertTrue(any(e['reason']=='exactly_derived_from_MR_basis_in_frozen_pool' for e in schema['excluded']))
        for r in rows:self.assertEqual(len(encode(r['facts'],schema)),schema['dimension'])
        bad=dict(rows[0]['facts'],constraint_category='two')
        with self.assertRaises(ValueError):encode(bad,schema)

    def test_LLM_extension_is_pure_separate_and_dimension_checked(self):
        from edgm_second.stage7b_features import append_block
        with patch('subprocess.run',side_effect=AssertionError('no provider')):
            out=append_block([.2,.8],[.4],base_schema=dict(dimension=2,schema_version='unit-v2'),block_schema='future-unit',declared_dimension=1)
        self.assertEqual(out['dimension'],3)
        with self.assertRaises(ValueError):append_block([.2,.8],[float('nan')],base_schema=dict(dimension=2,schema_version='unit-v2'),block_schema='future-unit',declared_dimension=1)

    def test_pool_and_schema_cannot_be_reexported_after_online_selection(self):
        from edgm_second.stage7b_pool import aggregate
        root=self.fixture_pool();(root/'smoke_selection.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'FROZEN_FOR_ONLINE'):aggregate(root)

    def test_generic_selection_and_constant_switch_are_not_runtime_input_control(self):
        from edgm_second.stage7b_features import dependency_flags
        for mr in (21,32):
            _,e,w=self.case(mr,1,'direct');flags=dependency_flags(w['proof']['p0_ast'],e['value_preservation']['model'])
            self.assertFalse(flags['control_dependency'])
            if mr==21:self.assertTrue(flags['compile_time_type_dependency'])
        _,e,w=self.case(10,1,'direct');self.assertTrue(dependency_flags(w['proof']['p0_ast'],e['value_preservation']['model'])['control_dependency'])

    def test_wrapper_value_control_and_static_asserts_have_distinct_AST_evidence(self):
        from edgm_second.stage7b_features import dependency_flags
        _,e,w=self.case(7,1,'control');self.assertTrue(dependency_flags(w['proof']['p0_ast'],e['value_preservation']['model'])['control_dependency'])
        _,e,w=self.case(29,1,'direct');self.assertTrue(dependency_flags(w['proof']['p0_ast'],e['value_preservation']['model'])['compile_time_type_dependency'])
