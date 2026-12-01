import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from edgm_second.context_run import ROOT
from edgm_second.llm_categories import (CategoryContract,project,validate,expected_checks,causal_baseline,
                                       TARGETS,ENUMS,candidate_vector,encoding_spec)
from edgm_second.llm_provider import ChatProvider,FeatureCache,DOUBLE,config_from_env,config_from_local_file
from edgm_second.llm_frozen import checked_receipt
from edgm_second.reward_history import canonical
from edgm_second.unified_contract import CONST,BITFIELD,TYPEDEF


class CategoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old=ROOT/'evidence/stage6_qwen_real'
        manifest=json.loads((cls.old/'llm_input_manifest.json').read_text())['actions']
        cls.payloads={a['family']:json.loads(Path(a['input_reference']).read_text()) for a in manifest
                      if a['action_id'] in {s['action_id'] for s in json.loads((cls.old/'human_review/semantic_review.template.json').read_text())['samples']}}

    def value(self,p):
        cause,sites=causal_baseline(p)
        return dict(target_constraint=TARGETS[p['mr_id']],causal_structure=cause,use_site_relation=sites,
                    additional_constraint_interaction='none_supported_in_projection',original_context_interaction='single_operation_value_route',
                    recovery_hypothesis='unsupported_precompile',prior_priority='basic_control',semantic_checks=expected_checks(p['mr_id']),
                    evidence_node_ids=[n['node_id'] for n in p['nodes']],evidence_relation_ids=[e['relation_id'] for e in p['relations']],
                    verified_claims=[p['facts'][0]],reasoning_summary='HEURISTIC: Isolated synthetic contract exercise, not a real model semantic judgment.')

    def test_projection_keeps_graph_and_separates_versions_without_proxy_counts(self):
        for old in self.payloads.values():
            before=canonical(old)
            with patch.object(Path,'read_text',side_effect=AssertionError('projection cannot read diagnostics')):
                p=project(old)
            self.assertEqual(canonical(old),before);self.assertEqual(old['nodes'],p['nodes']);self.assertEqual(old['relations'],p['relations'])
            self.assertNotIn('family',p);self.assertFalse({'family','target_count','type_path_depth','original_ast_depth'} & {f['fact_id'] for f in p['facts']})
            self.assertIn('planned',p['version_scope']['P1'])

    def test_five_families_known_relations_are_locally_checked(self):
        for old in self.payloads.values():
            p=project(old);v=self.value(p);self.assertEqual(validate(json.dumps(v),p)['status'],'VALID')
            self.assertEqual(v['causal_structure'],'single_declaration_use_edge' if p['mr_id']==BITFIELD else 'single_multilevel_type_chain')
        p=project(self.payloads['nested_two_addresses']);self.assertEqual(causal_baseline(p)[1],'multiple_targets_same_root')

    def test_five_substantive_semantic_contradictions_are_rejected(self):
        cases=[('aggregate_direct','whole_assignment_itself_is_target','no'),('aggregate_nested','later_member_write_required','yes'),
               ('nested_two_addresses','pointer_equality_is_extra_violation','yes'),('split_pointer','S_to_P0_control_semantics_change_proven','yes'),
               ('typedef_callback','layout_or_qualifier_conflict_evidenced','yes'),('aggregate_nested','outer_type_itself_must_be_const','yes'),
               ('typedef_callback','typedef_alias_itself_is_new_type','yes')]
        for family,key,bad in cases:
            p=project(self.payloads[family]);v=self.value(p);v['semantic_checks'][key]=bad
            with self.assertRaisesRegex(ValueError,'V2_SEMANTIC_CONTRADICTION'):validate(json.dumps(v),p)

    def test_one_chain_many_sites_are_not_independent_or_competing_causes(self):
        for family in ('aggregate_nested','nested_two_addresses','typedef_callback'):
            p=project(self.payloads[family]);v=self.value(p)
            for cause in ('multiple_independent_causes','competing_causes'):
                with self.assertRaisesRegex(ValueError,'UNSUPPORTED_CAUSAL'):validate(json.dumps(dict(v,causal_structure=cause)),p)
            with self.assertRaises(ValueError):validate(json.dumps(dict(v,use_site_relation='independent_targets')),p)

    def test_supported_extra_categories_and_priority_require_new_verified_witnesses(self):
        p=project(self.payloads['split_pointer']);v=self.value(p)
        for key,bad in [('additional_constraint_interaction','independent_rule_supported'),('original_context_interaction','additional_value_control_coupling_supported'),
                        ('recovery_hypothesis','downstream_check_hypothesis_supported'),('prior_priority','evidence_backed_interaction')]:
            with self.assertRaises(ValueError):validate(json.dumps(dict(v,**{key:bad})),p)
        # Merely writing an arbitrary witness is not a verifier or new MR.
        p['additional_constraint_witnesses']=[{'unverified':'fiction'}]
        with self.assertRaises(ValueError):validate(json.dumps(dict(v,additional_constraint_interaction='independent_rule_supported')),p)

    def test_unknown_is_explicit_and_not_imputed_as_low_priority(self):
        p=project(self.payloads['aggregate_direct']);v=self.value(p)
        for k in ENUMS:v[k]='unknown'
        v['semantic_checks']={k:'unknown' for k in v['semantic_checks']}
        self.assertEqual(validate(json.dumps(v),p)['status'],'VALID')
        self.assertIsNone(encoding_spec()['prior_encoding']['unknown'])
        vec=candidate_vector([0.]*44,v)['vector'];self.assertEqual(sum(vec[44:]),2)

    def test_grounding_complete_targets_and_phase_edges_required(self):
        p=project(self.payloads['nested_two_addresses']);base=self.value(p)
        for mutate in [lambda v:v['evidence_node_ids'].append('fiction'),lambda v:v.update(evidence_relation_ids=['r0']),
                       lambda v:v['verified_claims'][0].update(value='fiction'),lambda v:v.update(evidence_node_ids=['n2','n3','n4'])]:
            v=copy.deepcopy(base);mutate(v)
            with self.assertRaises(ValueError):validate(json.dumps(v),p)

    def test_exact_enum_shape_explanation_bound_and_duplicate_json_keys(self):
        p=project(self.payloads['split_pointer']);v=self.value(p)
        for bad in [dict(v,target_constraint='layout_bug'),dict(v,reasoning_summary='HEURISTIC: '+('x'*701)),dict(v,diagnostic_recovery_complexity=4)]:
            with self.assertRaises(ValueError):validate(json.dumps(bad),p)
        with self.assertRaisesRegex(ValueError,'DUPLICATE_JSON_KEY'):validate('{"x":1,"x":2}',p)

    def test_one_hot_preserves_ast_and_does_not_append_priority(self):
        p=project(self.payloads['split_pointer']);v=self.value(p);ast=[.25]*44
        out=candidate_vector(ast,v)['vector'];self.assertEqual(out[:44],ast);self.assertEqual(len(out),51)
        self.assertTrue(set(out[44:])<={0,1});self.assertEqual(sum(out[44:]),2)
        self.assertEqual(out,candidate_vector(ast,dict(v,prior_priority='unknown'))['vector'])
        self.assertEqual(encoding_spec()['approved_fields'],[])

    def test_wire_and_cache_use_v2_contract_and_never_old_freeze(self):
        p=project(self.payloads['aggregate_direct']);v=self.value(p);sent=[]
        def transport(url,body,key,timeout):
            sent.append(json.loads(body));return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(v)))]))
        config=config_from_env(dict(LLM_BASE_URL='https://fixture.invalid/v1',LLM_API_KEY='TEST_ONLY',LLM_MODEL='NOT_REAL',LLM_OUTPUT_MODE='json_object'))
        provider=ChatProvider(config,'TEST_ONLY',transport=transport,evidence_kind=DOUBLE,contract=CategoryContract())
        with tempfile.TemporaryDirectory() as tmp:
            cache=FeatureCache(tmp,provider);receipt=cache.obtain(p);cache.obtain(p)
            self.assertEqual(cache.requests,1);self.assertEqual(receipt['status'],'VALID')
            self.assertEqual(receipt['prompt_version'],'c11-evidence-relations-prompt-v2')
            self.assertNotEqual(cache.key(p),FeatureCache(tmp,ChatProvider(config,'TEST_ONLY',transport=transport,evidence_kind=DOUBLE)).key(p))
            with self.assertRaises(ValueError):checked_receipt(Path(tmp)/(receipt['cache_key']+'.json'),p)
        self.assertIn('CONST: initialization',sent[0]['messages'][0]['content'])

    def test_legacy_real_cache_keys_and_receipts_remain_read_only_compatible(self):
        plan=json.loads((self.old/'real_request_plan.json').read_text());provider=ChatProvider(plan['provider'],'READ_ONLY_NO_CREDENTIAL')
        cache=FeatureCache(self.old/'real_llm/cache',provider)
        manifest=json.loads((self.old/'llm_input_manifest.json').read_text())['actions']
        chosen=json.loads((self.old/'human_review/semantic_review.template.json').read_text())['samples']
        with patch.object(ChatProvider,'generate',side_effect=AssertionError('network forbidden')):
            for s in chosen:
                a=next(a for a in manifest if a['action_id']==s['action_id']);p=json.loads(Path(a['input_reference']).read_text())
                r=cache.obtain(p);self.assertEqual(r['receipt_sha256'],s['cache_receipt_sha256'])
        self.assertEqual(cache.requests,0);self.assertEqual(cache.hits,15)

    def test_dotenv_is_literal_not_shell_execution_and_not_logged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'.env';path.write_text('LLM_API_KEY="$(NOT_EXECUTED)"\nLLM_MODEL=qwen-plus\nLLM_BASE_URL=https://fixture.invalid/v1\n')
            config,key=config_from_local_file(path);self.assertEqual(key,'$(NOT_EXECUTED)');self.assertTrue(config['ready']);self.assertNotIn(key,json.dumps(config))

    def test_format_success_is_not_semantic_success(self):
        from edgm_second.llm_category_review import schema_accepts
        p=project(self.payloads['aggregate_direct']);v=self.value(p);schema=CategoryContract().output_schema()
        self.assertTrue(schema_accepts(v,schema))
        v['semantic_checks']['whole_assignment_itself_is_target']='no'
        self.assertTrue(schema_accepts(v,schema))
        with self.assertRaises(ValueError):validate(json.dumps(v),p)
        self.assertFalse(schema_accepts(dict(v,evidence_node_ids=[]),schema))
        self.assertFalse(schema_accepts(dict(v,prior_priority=2),schema))

    def test_prose_remains_explicitly_unapproved_by_structured_validation(self):
        p=project(self.payloads['typedef_callback']);v=self.value(p)
        v['reasoning_summary']='HEURISTIC: Synthetic opaque prose is not certified by enum and graph validation.'
        result=validate(json.dumps(v),p)
        self.assertEqual(result['semantic_review_status'],'HUMAN_REVIEW_REQUIRED')
        self.assertIn('prose causal correctness',result['validation_scope'])

    def test_bounded_redundancy_reconstruction_from_original_ast44(self):
        from edgm_second.llm_category_review import ast_baseline
        rows={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())}
        dims=json.loads((ROOT/'evidence/stage4/feature_schema.json').read_text())['dimensions']
        manifest=json.loads((self.old/'llm_input_manifest.json').read_text())['actions']
        ids={s['action_id'] for s in json.loads((self.old/'human_review/semantic_review.template.json').read_text())['samples']}
        for a in manifest:
            if a['action_id'] not in ids:continue
            p=project(json.loads(Path(a['input_reference']).read_text()));baseline=ast_baseline(rows[a['action_id']]['vector'],dims)
            self.assertEqual((baseline['causal_structure'],baseline['use_site_relation']),causal_baseline(p))
            self.assertEqual(baseline['target_constraint'],TARGETS[p['mr_id']])


if __name__=='__main__':unittest.main()
