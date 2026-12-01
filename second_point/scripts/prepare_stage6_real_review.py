"""Package existing real responses for the user's independent semantic review.

No LLM/compilers, review conclusions, feature approval or prior fitting here.
"""
import json
from collections import Counter, defaultdict
from pathlib import Path
from edgm_second.context_run import ROOT, write
from edgm_second.llm_preparation import selected
from edgm_second.llm_semantics import SCORES, FIELDS
from edgm_second.source_edit import digest


def main():
    root=ROOT/'evidence/stage6_qwen_real'
    if (root/'frozen/bundle.json').exists():
        raise ValueError('FROZEN_REVIEW_MATERIAL_IS_READ_ONLY')
    manifest_path=root/'llm_input_manifest.json'
    index_path=root/'real_llm/response_index.json'
    manifest=json.loads(manifest_path.read_text())
    document=json.loads(index_path.read_text())
    if document['evidence_kind']!='REAL_LLM':
        raise ValueError('REAL_REVIEW_MATERIAL_REQUIRES_REAL_RESPONSES')
    index={r['action_id']:r for r in document['actions']}
    out=root/'human_review';out.mkdir(exist_ok=True)
    samples=[];table=[]
    for n,a in enumerate(selected(manifest['actions']),1):
        aid=a['action_id'];r=index[aid]['receipt'];payload=json.loads(Path(a['input_reference']).read_text())
        samples.append(dict(action_id=aid,cache_receipt_sha256=r['receipt_sha256'],verdict='',analysis=''))
        name=f'{n:02d}_{aid}.md'
        text=f'# 独立语义审查 {n}: {a["family"]}\n\n候选 `{aid}`；响应状态 `{r["status"]}`。\n\n'
        text+='请独立逐项核对五项评分与等级定义、所引节点/边的因果相关性、事实及推测是否区分，特别检查模板重复或缺乏依据的复杂度。格式检查通过不代表解释正确。\n\n'
        text+='## 模型输出（未经人工认可）\n\n```json\n'+json.dumps(r['output'],ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='## 固定重复响应（仅稳定性分析，不能替换主响应）\n\n'
        for repeat_id in (1,2):
            repeated=json.loads((root/'real_llm/cache'/f'{r["cache_key"]}.repeat_{repeat_id}.json').read_text())
            text+=f'重复 {repeat_id}：`{repeated["status"]}`\n\n```json\n'+json.dumps(repeated['output'],ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='## 完整编译前输入（包括真实源码投影、图和事实）\n\n```json\n'+json.dumps(payload,ensure_ascii=False,indent=2)+'\n```\n\n'
        text+='## 审查记录（由审查人填写）\n\n- 各项评分是否有充分依据：\n- 引用节点/关系与解释是否相关：\n- 是否有未支持的语义断言：\n- 结论及理由：\n'
        if not (out/name).exists():
            (out/name).write_text(text)
        grades=' / '.join(str((r['output'] or {}).get(k,'不可用')) for k in SCORES)
        table.append(f'| {n} | {a["family"]} | [{aid[:12]}]({name}) | {grades} | 待独立审查 |')
    template=out/'semantic_review.template.json'
    if not template.exists():
        write(template,dict(evidence_kind='REAL_LLM_SEMANTIC_REVIEW',reviewed=False,reviewer='',
              input_manifest_sha256=digest(manifest_path.read_bytes()),response_index_sha256=digest(index_path.read_bytes()),
              included_fields=[],samples=samples))
    text='# 阶段6真实响应：15项固定抽样独立审查\n\n当前未通过人审，不拟合先验、不冻结候选池、不启动C/D实验。请先阅读 [原定评分规则](../scoring_rubric.json) 和 [质量分析](../llm_feature_analysis.json)。\n\n'
    text+='评分顺序：'+', '.join(SCORES)+'。每族按action_id排序取前三项，未按模型结果挑选。\n\n'
    text+='| 序号 | 结构族 | 材料 | 五项模型分数 | 人审 |\n|---|---|---|---|---|\n'+'\n'.join(table)+'\n\n'
    text+='请复制 semantic_review.template.json 为 semantic_review.json，由你本人填写 reviewer、每项 analysis 和 verdict。仅确实支持的启发式解释可标 SUPPORTED_HEURISTIC；如不支持或无法判断，请直接记录，不要为通过门控而更改结论。全部15项支持且审查完成后才可设 reviewed=true。\n\n'
    text+='included_fields 必须由审查人明确选择，候选字段按以下固定顺序：'+', '.join(FIELDS)+'。常量或与AST精确重复的字段不能保留；相关性本身不证明语义独立。空列表故意不能通过冻结。\n\n'
    text+='此表不预填任何认可结论。优先级不进入融合向量；最终维度为44+获准字段数。若有不支持结论，先记录实质问题，当前合同拒绝冻结。\n'
    (out/'README.md').write_text(text)
    write(root/'prior_model.json',dict(status='NOT_FITTED_PENDING_INDEPENDENT_HUMAN_REVIEW',theta_prior=None,sample_count=0))
    for group in ('feature_only','feature_and_prior'):
        folder=root/group;folder.mkdir(exist_ok=True)
        write(folder/'summary.json',dict(status='NOT_EXECUTED_PENDING_INDEPENDENT_HUMAN_REVIEW',attempted_actions=0,model_update_count=0,group=group))
    receipts=[json.loads(p.read_text()) for p in (root/'real_llm/cache').glob('*.json')]
    if any(r['provider']['evidence_kind']!='REAL_LLM' for r in receipts):
        raise ValueError('MIXED_REAL_AND_TEST_EVIDENCE')
    attempts=[a for r in receipts for a in r['attempts']]
    analysis=json.loads((root/'llm_feature_analysis.json').read_text())
    stability=json.loads((root/'llm_stability_analysis.json').read_text())
    valid=[r for r in index.values() if r['receipt']['status']=='VALID']
    ast_rows={r['action_id']:r for r in map(json.loads,(ROOT/'evidence/stage4/feature_vectors.jsonl').read_text().splitlines())}
    groups=defaultdict(list)
    for r in valid:
        groups[tuple(ast_rows[r['action_id']]['vector'])].append(tuple(r['receipt']['output'][k] for k in FIELDS))
    summaries=Counter(r['receipt']['output']['reasoning_summary'] for r in valid)
    duplicates=[dict(first_field=a,second_field=b) for i,a in enumerate(FIELDS) for b in FIELDS[i+1:]
                if valid and all(r['receipt']['output'][a]==r['receipt']['output'][b] for r in valid)]
    dimensions=json.loads((ROOT/'evidence/stage4/feature_schema.json').read_text())['dimensions']
    correlations=sorted((c for c in analysis['correlations_and_exact_AST_duplicates'] if c['pearson'] is not None),
                        key=lambda c:abs(c['pearson']),reverse=True)[:10]
    write(root/'semantic_quality_addendum.json',dict(valid_primary_count=len(valid),
          distinct_AST_vectors_in_valid_pool=len(groups),
          actions_in_same_AST_groups_with_different_LLM_scores=sum(len(values) for values in groups.values() if len(set(values))>1),
          identical_LLM_feature_columns=duplicates,distinct_reasoning_summaries=len(summaries),
          largest_absolute_AST_correlations=[dict(c,ast_feature=dimensions[c['ast_index']]['name']) for c in correlations],
          repeated_reasoning_summary_group_sizes=sorted((n for n in summaries.values() if n>1),reverse=True),
          distinct_five_score_tuples=len({tuple(r['receipt']['output'][k] for k in SCORES) for r in valid}),
          automatic_semantic_explanation_approval=False,
          scope='Exact repetition statistics and schema/fact membership checks do not establish that cited edges support rubric judgments. The independent fixed15 review remains mandatory.'))
    write(root/'real_run_summary.json',dict(status='PENDING_INDEPENDENT_HUMAN_REVIEW',
          baseline_commit='3793914e7514247d62181452131a1b3c425e34cd',
          http_requests_all_invocations=len(attempts),primary_candidates=len(index),
          valid_primary_responses=sum(r['receipt']['status']=='VALID' for r in index.values()),
          primary_status_counts=dict(Counter(r['receipt']['status'] for r in index.values())),
          repeat_receipts=sum(r['repeat_id'] is not None for r in receipts),
          valid_repeat_responses=sum(r['repeat_id'] is not None and r['status']=='VALID' for r in receipts),
          valid_receipts_total=sum(r['status']=='VALID' for r in receipts),
          attempt_failure_counts=dict(Counter(a.get('validation_error',a.get('status')) for a in attempts if a.get('validation_error') or a.get('status')!='RECEIVED')),
          returned_models=sorted({a['returned_model'] for a in attempts if a.get('returned_model')}),
          reported_model_versions=sorted({a['reported_model_version'] for a in attempts if a.get('reported_model_version')}),
          draft_dimension=48,final_dimension=None,constant_scoring_fields=analysis['constant_scoring_fields'],
          exact_AST_duplicate_fields=sorted({c['llm_field'] for c in analysis['correlations_and_exact_AST_duplicates'] if c['exactly_same']}),
          distinct_draft_fused_vectors=analysis['distinct_fused_vectors'],
          same_AST_groups_with_different_LLM_scores=analysis['same_AST_groups_with_different_LLM_scores'],
          repeat_same_all_scores=sum(r['same_scores'] for r in stability['repetitions']),
          prior_status='NOT_FITTED_PENDING_INDEPENDENT_HUMAN_REVIEW',
          feature_only_online_actions=0,feature_and_prior_online_actions=0))


if __name__=='__main__':
    main()
