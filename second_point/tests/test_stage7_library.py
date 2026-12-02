import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from edgm_second.context_run import ROOT
from edgm_second.active_enrichment import enumerate_positions,apply_edits
from edgm_second.stage7_recipes import RECIPES,render
from edgm_second.stage7_run import prepare_case
from edgm_second.stage7_mr import build,replay,scan,make_view,verify_enrichment,computation_link
from edgm_second.mr_library_sheet import load_sheet,updated_sheet
from edgm_second.unified_contract import MRRegistry
from edgm_second.unified_execution import online
from edgm_second.diagnostic_parser import parse
from edgm_second.source_edit import digest


class Stage7Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
        cls.env=json.loads((ROOT/'evidence/stage7a/environment.json').read_text());cls.runtime=cls.env['runtime']['path']
        cls.source=cls.root/'original.c';cls.source.write_text('int main(int argc,char **argv){return argc;}\n')
        cls.ctx,positions,_=enumerate_positions(cls.source,cls.runtime);cls.position=next(p for p in positions if p['kind']=='INT')
        cls.cases={}
        # Synthetic admission fixture for no-compiler Oracle units only. All
        # production dual admissions are independently recorded in evidence.
        cls.admission=dict(status='valid',checks={c:dict(returncode=0,status='ok') for c in ('gcc','clang')})
        for n in RECIPES:
            folder=cls.root/f'MR{n:02d}';a,e=prepare_case(folder,cls.source,cls.ctx,cls.position,n,1,cls.runtime)
            cls.cases[n]=(folder,a,e)

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def witness(self,n):
        folder,a,e=self.cases[n];p1=folder/'P1.c';w,data=build(a.p0_file,p1,self.runtime,self.admitted(a),e);p1.write_bytes(data)
        return w,data

    def admitted(self,action):
        return dict(self.admission,sha256=digest(Path(action.p0_file).read_bytes()),source_unchanged=True)

    def test_workbook_is_complete_unique_design_inventory(self):
        rows=load_sheet(ROOT/'evidence/stage7a/source_workbook.xlsx')
        self.assertEqual([r['number'] for r in rows],list(range(1,61)))
        self.assertEqual(set(RECIPES),set(range(4,61)))
        for n,r in RECIPES.items():
            self.assertEqual(r.mr_id,rows[n-1]['mr_id']);self.assertTrue(r.clause and r.reason and r.category)

    def test_updated_workbook_preserves_all_original_design_cells(self):
        source=ROOT/'evidence/stage7a/source_workbook.xlsx';before=source.read_bytes();rows=load_sheet(source)
        statuses={r['mr_id']:dict(completed=False,status='SYNTHETIC_PENDING',reason='unit fixture') for r in rows}
        path=self.root/'updated.xlsx';updated_sheet(source,path,statuses);after=load_sheet(path)
        self.assertEqual(source.read_bytes(),before)
        for x,y in zip(rows,after):
            for k in ('number','mr_id','name','transformation','expected_diagnostic','source'):self.assertEqual(x[k],y[k])

    def test_every_MR_has_AST_candidate_independent_oracle_and_replay(self):
        with patch('subprocess.run',side_effect=AssertionError('Oracle cannot invoke compilers')):
            for n in RECIPES:
                with self.subTest(mr=n):
                    folder,a,e=self.cases[n];w,p1=self.witness(n)
                    self.assertTrue(replay(w,self.source.read_bytes(),Path(a.p0_file).read_bytes(),p1))
                    self.assertTrue(w['proof']['p0_ast']['changed_declaration']['usr'])
                    self.assertEqual(w['constraint_id'],'C11:'+RECIPES[n].clause)
                    self.assertEqual(len(make_view(w,p1)['targets']),2 if n==59 else 1)

    def test_generation_reads_no_P1_or_diagnostic_evidence(self):
        original=Path.read_bytes
        def guarded(p,*args,**kw):
            if p.name=='P1.c' or 'stderr' in p.name or p.name in ('TestFeedback.json','compilation.json'):raise AssertionError('outcome read forbidden')
            return original(p,*args,**kw)
        with patch.object(Path,'read_bytes',guarded),patch('subprocess.run',side_effect=AssertionError('compiler forbidden')):
            for n in (4,13,21,34,38,46,52,59,60):
                folder,a,e=self.cases[n];w,_=build(a.p0_file,folder/'never_read/P1.c',self.runtime,self.admitted(a),e)
                self.assertEqual(w['mr_id'],f'MR{n:02d}')

    def test_all_legal_controls_are_rejected_as_illegal_witness_outputs(self):
        for n in RECIPES:
            with self.subTest(mr=n):
                folder,a,e=self.cases[n];w,_=self.witness(n)
                with self.assertRaises(ValueError):replay(w,self.source.read_bytes(),Path(a.p0_file).read_bytes(),(folder/'LegalControl.c').read_bytes())

    def test_negative_uncontrolled_capsule_references_rejected(self):
        folder,a,e=self.cases[4];data=Path(a.p0_file).read_bytes()
        other=self.root/'extra.c';other.write_bytes(data+f'\nint escaped(void){{return {e["prefix"]}_core(1);}}\n'.encode())
        changed=dict(e,p0_sha256=digest(other.read_bytes()))
        with self.assertRaisesRegex(ValueError,'UNCONTROLLED_EXTERNAL'):scan(other,self.runtime,changed)

    def test_negative_changed_body_is_not_accepted_by_names_or_hash_alone(self):
        folder,a,e=self.cases[11];data=Path(a.p0_file).read_bytes();other=self.root/'altered.c'
        other.write_bytes(data.replace(b'int out=0;',b'int out=1;'))
        changed=dict(e,p0_sha256=digest(other.read_bytes()))
        with self.assertRaisesRegex(ValueError,'CAPSULE'):scan(other,self.runtime,changed)

    def test_cached_AST_is_hash_bound_and_not_mutable_by_callers(self):
        folder,a,e=self.cases[7];x=scan(a.p0_file,self.runtime,e);x['nodes'].clear()
        self.assertTrue(scan(a.p0_file,self.runtime,e)['nodes'])
        with self.assertRaises(ValueError):scan(a.p0_file,self.runtime,dict(e,p0_sha256='0'*64))

    def test_declaration_identity_not_fixed_generated_name(self):
        source=self.root/'renamed.c';source.write_text('int forward(int completely_different){return completely_different;}\n')
        ctx,positions,_=enumerate_positions(source,self.runtime);pos=next(p for p in positions if p['kind']=='INT')
        a,e=prepare_case(self.root/'renamed_case',source,ctx,pos,9,2,self.runtime)
        ast=scan(a.p0_file,self.runtime,e)
        self.assertEqual(ast['original_parameter_read']['source_text'],'completely_different')
        self.assertNotEqual(ast['changed_declaration']['usr'],scan(self.cases[9][1].p0_file,self.runtime,self.cases[9][2])['changed_declaration']['usr'])

    def test_rule_anchor_and_mapping_tamper_rejected(self):
        w,p1=self.witness(59);p0=Path(w['p0_file']).read_bytes();s=self.source.read_bytes()
        for mutation in [lambda x:x.update(constraint_id='C11:wrong'),lambda x:x['targets'][0]['p1_range'].__setitem__(0,0),
                         lambda x:x.update(proof_sha256='x'),lambda x:x['source_map']['edits'][0].update(after=''),
                         lambda x:x['expected_error'].update(warning_satisfies=True)]:
            bad=copy.deepcopy(w);mutation(bad)
            with self.assertRaises(ValueError):replay(bad,s,p0,p1)

    def test_boundary_semantics_and_unique_multi_constraint_MR(self):
        self.assertIn('33',RECIPES[35].bad);self.assertEqual(RECIPES[35].good,'32')
        self.assertEqual(RECIPES[33].bad,'-1');self.assertIn('2147483648LL',RECIPES[34].bad)
        self.assertIn('_Atomic(int)',RECIPES[52].bad)
        self.assertIn('typedef _Atomic($T)',RECIPES[52].declaration)
        w,_=self.witness(59);self.assertEqual({x['category'] for x in w['targets']},{'address_of_bitfield','sizeof_bitfield'})

    def test_default_registry_and_existing_MR_views_are_unchanged(self):
        old=MRRegistry();expanded=MRRegistry(include_stage7a=True)
        self.assertEqual(len(old.ids),3);self.assertEqual(len(expanded.ids),60);self.assertEqual(len(MRRegistry.ids),3)
        path=next((ROOT/'evidence/stage3').rglob('Oracle.json'));w=json.loads(path.read_text())
        self.assertEqual(old.view(w),expanded.view(w))

    def test_oracle_barrier_precedes_every_injected_P1_call(self):
        folder,a,e=self.cases[12];out=folder/'unit_execution';seen=[]
        def runner(cmd,timeout):
            self.assertTrue((out/'Oracle.json').exists());self.assertTrue((out/'oracle_before_compilation.json').exists());seen.append(cmd)
            return dict(command=cmd,returncode=1,status='nonzero',stdout='',stderr='',elapsed_seconds=0)
        with patch('edgm_second.unified_execution.validate_seed',return_value=self.admitted(a)):
            f=online(a,out,self.env,{},'SYNTHETIC_BARRIER',runner=runner,evidence_kind='SYNTHETIC_FIXTURE',registry=MRRegistry(include_stage7a=True))
        self.assertTrue(seen);self.assertFalse(f['reward_eligible'])

    def test_unknown_diagnostics_do_not_become_target_categories(self):
        process=dict(status='nonzero',returncode=1,stderr='p.c:1:1: error: an unfamiliar message\n')
        x=parse(process,'gcc','15.1.0','fixture',rule_set='stage7a-c11-v1')
        self.assertEqual(x['diagnostics'][0]['diagnostic_category'],'unknown')
        with self.assertRaises(ValueError):parse(process,'gcc','15.1.0','fixture',rule_set='guess_target')

    def test_rejected_P0_admission_cannot_build_oracle(self):
        folder,a,e=self.cases[20]
        with self.assertRaisesRegex(ValueError,'P0_NOT_DUAL'):build(a.p0_file,folder/'rejected.c',self.runtime,dict(status='rejected'),e)

    def test_real_enhancement_smoke_is_linked_to_original_computation(self):
        for n in (4,11):
            folder=ROOT/f'evidence/stage7a/enriched/MR{n:02d}/r1';e=json.loads((folder/'enrichment.json').read_text())
            p0=(folder/'P0.c').read_bytes();s=Path(e['s_file']).read_bytes()
            self.assertEqual(apply_edits(s,e['edits']),(p0,e['source_map']))
            ast=scan(folder/'P0.c',self.runtime,e)
            self.assertEqual(ast['original_call']['start_offset'],e['replacement_p0'][0]);self.assertTrue(ast['outside_references'])
            self.assertEqual(ast['original_parameter_read']['referenced_usr'],ast['original_parameter_usr'])
            link=computation_link(folder/'P0.c',self.runtime,e)
            self.assertEqual(link['original_operation_S']['kind'],link['actual_operation_P0']['kind'])
            self.assertLessEqual(link['actual_operation_P0']['start_offset'],link['actual_route_call']['start_offset'])
            self.assertGreaterEqual(link['actual_operation_P0']['end_offset'],link['actual_route_call']['end_offset'])

    def test_enrichment_permissions_and_actual_original_identity_are_replayed(self):
        folder,a,e=self.cases[11];s=self.source.read_bytes();p0=Path(a.p0_file).read_bytes()
        self.assertTrue(verify_enrichment(e,s,p0,self.runtime))
        wrong=copy.deepcopy(e);wrong['position']['parameter']='invented_parameter'
        with self.assertRaisesRegex(ValueError,'ORIGINAL_READ'):verify_enrichment(wrong,s,p0,self.runtime)
        wrong=copy.deepcopy(e);wrong['edits'].append(dict(start=len(s),end=len(s),before='',after='int unrelated;'))
        with self.assertRaisesRegex(ValueError,'UNAUTHORIZED'):verify_enrichment(wrong,s,p0,self.runtime)

    def test_real_call_depth_variants_and_rejected_depth_boundary(self):
        for depth in (2,3):
            a,e=prepare_case(self.root/f'depth{depth}',self.source,self.ctx,self.position,25,depth,self.runtime)
            ast=scan(a.p0_file,self.runtime,e)
            functions=[n for n in ast['nodes'] if n['anchor']['kind']=='FUNCTION_DECL']
            self.assertGreaterEqual(len(functions),depth+2)
            self.assertEqual(ast['flow']['call_depth'],depth+2)
        a,e=prepare_case(self.root/'depth4',self.source,self.ctx,self.position,25,4,self.runtime)
        with self.assertRaisesRegex(ValueError,'UNPROVEN_CALL_DEPTH'):scan(a.p0_file,self.runtime,e)

    def test_dual_admission_is_complete_and_bound_to_current_P0(self):
        folder,a,e=self.cases[4]
        for bad in [dict(self.admitted(a),sha256='wrong'),dict(self.admitted(a),checks={}),
                    dict(self.admitted(a),checks={'gcc':dict(returncode=0,status='ok')})]:
            with self.assertRaises(ValueError):build(a.p0_file,folder/'bad.c',self.runtime,bad,e)

    def test_historical_closure_revisions_still_replay(self):
        registry=MRRegistry(include_stage7a=True)
        for n in (21,33):
            path=ROOT/f'evidence/stage7a/minimal/MR{n:02d}/r1/execution/Oracle.json'
            self.assertTrue(registry.replay(json.loads(path.read_text())))

    def test_generic_ICE_diagnostic_needs_exact_independent_AST_role(self):
        for number,role,category in [(36,'bitfield_width','nonconstant_bitfield_width'),(32,'case_label','nonconstant_case')]:
            w,data=self.witness(number);view=make_view(w,data);ctx=next(x for x in view['diagnostic_contexts'] if x['role']==role);off=ctx['exact_offsets'][0]
            line=data[:off].count(b'\n')+1;col=len(data[:off].rsplit(b'\n',1)[-1])+1
            process=dict(status='nonzero',returncode=1,stderr=f'{w["p1_file"]}:{line}:{col}: error: expression is not an integer constant expression\n')
            args=[process,'clang','22.1.0','fixture',{w['p1_file']:data}]
            plain=parse(*args,rule_set='stage7a-c11-v1')
            self.assertEqual(plain['diagnostics'][0]['diagnostic_category'],'non_integer_constant_expression')
            exact=parse(*args,rule_set='stage7a-c11-v1',semantic_context=[ctx])
            self.assertEqual(exact['diagnostics'][0]['diagnostic_category'],category)
            wrong=dict(ctx,exact_offsets=[off+1])
            self.assertEqual(parse(*args,rule_set='stage7a-c11-v1',semantic_context=[wrong])['diagnostics'][0]['diagnostic_category'],'non_integer_constant_expression')

    def test_classifier_replay_reuses_only_hash_certified_sources(self):
        import shutil
        from edgm_second.stage7_audit import audit_case
        original=ROOT/'evidence/stage7a/minimal/MR04/r1';folder=self.root/'classifier_copy'
        shutil.copytree(original,folder);cert=json.loads((folder/'replay_final_rules.json').read_text())
        with patch.object(MRRegistry,'replay',side_effect=AssertionError('classifier-only replay cannot rerun or alter source proof')):
            result=audit_case(folder/'case_summary.json',self.env,cert)
        self.assertTrue(result['source_replay_reused_for_classifier_only'])
        bad=copy.deepcopy(cert);bad['source_hashes']['p0']='bad'
        with self.assertRaisesRegex(ValueError,'CERTIFIED_SOURCE_CHANGED'):audit_case(folder/'case_summary.json',self.env,bad)


if __name__=='__main__':unittest.main()
