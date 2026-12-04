"""Export the Stage 8A catalog and evidence-based compatibility decisions."""
from collections import Counter
import csv
import json

from edgm_second.stage8a import BASE, KIND, REQUIRED, merge, read, write


def lines(name):
    return [json.loads(line) for line in (BASE / name).read_text().splitlines()]


def export():
    catalog = lines('historical_bug_catalog.jsonl')
    screening = lines('inclusion_exclusion_log.jsonl')
    logs = lines('diagnostic_evidence.jsonl')
    scoped = [row for row in catalog if row['in_scope']]
    groups = merge(catalog)
    write(BASE / 'duplicate_root_cause_analysis.json', dict(groups=groups,
          excluded_links=[row for row in screening if 'duplicate' in row['reason'] or 'root grouped' in row['reason']],
          interpretation='Catalog groups are bounded hypotheses unless supported by upstream patch or explicit duplicate linkage.'))
    write(BASE / 'historical_bug_schema.json', {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        'type': 'object', 'required': ['schema_version', *REQUIRED],
        'properties': {
            'schema_version': {'const': 'historical-diagnostic-bug-v1'},
            'compiler': {'enum': ['gcc', 'clang', 'edgm']},
            'record_id': {'type': 'string', 'minLength': 1},
            'root_cause_group': {'type': 'string', 'minLength': 1},
            'original_trigger_file': {'type': ['string', 'null']},
            'original_trigger_sha256': {'type': ['string', 'null'], 'pattern': '^[0-9a-f]{64}$'},
        },
    })
    fields = ['record_id', 'compiler', 'report_title', 'official_bug_url', 'in_scope',
              'diagnostic_defect_category', 'semantic_constraint_family', 'current_mr_compatibility',
              'reproduction_status', 'fixed_version_verified', 'historical_training_eligibility']
    with (BASE / 'historical_bug_catalog.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(catalog)
    table = ['# 历史诊断记录', '', '| 公开来源 | 范围 | 本地状态 | MR 关联 |',
             '| --- | --- | --- | --- |']
    for row in catalog:
        table.append(f"| [{row['record_id']}]({row['official_bug_url']}) | "
                     f"{row['in_scope']} | {row['reproduction_status']} | {row['current_mr_compatibility']} |")
    (BASE / 'historical_bug_catalog.md').write_text('\n'.join(table) + '\n')
    matrix_fields = ('record_id', 'in_scope', 'semantic_constraint_family', 'current_mr', 'current_mr_compatibility',
                     'matching_stage7b_reference', 'current_oracle_compatibility', 'known_trigger_conditions')
    matrix = [{key: row[key] for key in matrix_fields} for row in catalog]
    write(BASE / 'mr_coverage_matrix.json', matrix)
    write(BASE / 'semantic_constraint_distribution.json', dict(
        by_family=Counter(row['semantic_constraint_family'] for row in scoped),
        by_diagnostic=Counter(row['diagnostic_defect_category'] for row in scoped),
        by_compiler=Counter(row['compiler'] for row in scoped),
        by_coverage=Counter(row['current_mr_compatibility'] for row in scoped)))
    write(BASE / 'historical_positive_eligibility.json', [
        dict(record_id=row['record_id'], evidence_kind=KIND, eligible=row['historical_training_eligibility'],
             reasons=[reason for condition, reason in (
                 (not row['in_scope'], 'SCOPE_UNRESOLVED'),
                 (not row['affected_version_reproduced'], 'AFFECTED_VERSION_UNBOUND_OR_NOT_REPRODUCED'),
                 (not row['fix_commit'], 'FIX_NOT_BOUND'),
                 (row['current_mr_compatibility'] != 'EXACT_MECHANISM_COVERED', 'MECHANISM_NOT_COVERED'))
                      if condition], production_reward_eligible=False) for row in catalog])
    write(BASE / 'proposed_dataset_partition.json', dict(
        split_unit='root_cause_group', train=[], validation=[], test=[],
        quarantined_root_cause_groups=sorted(groups), production_reward_eligible=False))
    paths = {
        'gcc-96377': 'GNU vector conversion checks and lax-vector option',
        'gcc-119001': 'process_init_element and flexible array initializer context',
        'gcc-111708': 'grokdeclarator identifies prior file-scope linkage across nested extern declarations',
        'gcc-107164': 'shadow_tag_warned checks tags under pedantic mode',
        'gcc-32122': 'c_finish_goto_ptr checks computed-goto operand type',
        'gcc-105149': 'c_build_va_arg rejects function types',
        'gcc-63543': 'build_indirect_ref; check error suppression and type provenance',
    }
    write(BASE / 'compiler_diagnostic_path_analysis.json', [
        dict(record_id=row['record_id'], patch=row['fix_patch_reference'], commit=row['fix_commit'],
             files=row['relevant_source_files'], source_analysis=paths[row['record_id']],
             evidence='Upstream patch inspection; runtime diagnostic call stack not instrumented.')
        for row in catalog if row['record_id'] in paths])
    counts = dict(screened=len(screening), retained=len(catalog), scoped=len(scoped),
                  confirmed_scoped=sum(bool(row['confirmation_evidence']) for row in scoped),
                  unique_scoped_groups=len({row['root_cause_group'] for row in scoped}),
                  scoped_trigger_sources=sum(bool(row['original_trigger_file']) for row in scoped),
                  scoped_reported_affected_versions=sum(bool(row['affected_versions']) for row in scoped),
                  internal_restored=sum(row['source_present'] for row in read(BASE / 'internal_edgm_inventory.json')),
                  runs_by_result=Counter(row['result'] for row in logs))
    write(BASE / 'catalog_statistics.json', counts)


if __name__ == '__main__':
    export()
