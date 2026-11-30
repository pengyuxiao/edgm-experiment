"""Bounded read-only EDGM investigation; parser fixtures are not defect proof."""
import argparse
from collections import Counter
import json
from pathlib import Path
from edgm_second.environment import PROJECT
from edgm_second.active_run import save
from edgm_second.source_edit import digest
from edgm_second.diagnostic_parser import parse


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out-dir',type=Path,required=True)
    root=parser.parse_args().out_dir.resolve();assert root.is_relative_to(PROJECT);out=root/'historical_defects';out.mkdir()
    repo=PROJECT.parent;records=[];hashes={};regressions=[]
    # Fixed small samples; do not trawl embedding caches or install compilers.
    groups=[(repo/'data/diff_round1',None),(repo/'data/opt_diff_clean300_round1/gcc_O0_vs_O3','gcc')]
    for base,family in groups:
        for meta in sorted((base/'meta').glob('*.json'))[:4]:
            data=json.loads(meta.read_text());ident=data['id'];source=Path(data['src']);snapshot=base/'compiled'/f'{ident}.c'
            chosen=snapshot if snapshot.exists() else source
            refs=[('gcc',base/'diagnostics/gcc'/f'{ident}.stderr.txt'),('clang',base/'diagnostics/clang'/f'{ident}.stderr.txt')] if family is None else [('gcc',base/'diagnostics/gcc/O0/stderr'/f'{ident}.stderr.txt'),('gcc',base/'diagnostics/gcc/O3/stderr'/f'{ident}.stderr.txt')]
            parsed_counts=[];raw_refs=[]
            for c,p in refs:
                if not p.exists():continue
                text=p.read_text();hashes[str(p)]=digest(p.read_bytes());raw_refs.append(str(p))
                source_map={str(source.resolve()):chosen.read_bytes()} if chosen.exists() else {}
                # No historic compiler version was recorded in these receipts.
                # Syntax parsing is allowed, but pinned category mapping disabled.
                process=dict(status='nonzero',returncode=None,stderr=text,stdout='')
                result=parse(process,c,'UNRECORDED_HISTORICAL_VERSION',str(p),source_map)
                structural=sum(d['file'] is not None and d['line'] is not None for d in result['diagnostics'])
                parsed_counts.append(structural)
                target=out/f'parser_{len(regressions)+1:03}.json';save(target,dict(evidence_kind='HISTORICAL_PARSER_REGRESSION',result=result,
                    semantic_oracle_available=False,reward_eligible=False,confirmed_defect=False))
                regressions.append(dict(raw_reference=str(p),parsed_reference=str(target),located_records=structural,compiler_version_known=False))
            for p in (meta,chosen):
                if p.exists():hashes[str(p)]=digest(p.read_bytes())
            records.append(dict(historical_id=ident,metadata_reference=str(meta),original_program=str(chosen) if chosen.exists() else None,
                source_snapshot_available=snapshot.exists(),current_source_sha256=digest(chosen.read_bytes()) if chosen.exists() else None,
                historical_program_output_binding='not independently established by a recorded original SHA',
                compiler_version=None,full_compile_command=None,optimization_labels=[data.get('opt_a'),data.get('opt_b')] if family else None,
                raw_diagnostic_references=raw_refs,bug_report_link=None,developer_confirmation=None,
                classification='A' if any(parsed_counts) else 'C',
                classification_reason='usable syntax/coordinate-format regression only; missing version/full argv/independent Oracle/confirmation',
                independent_error_diagnostic_defect_basis=False,confirmed_defect=False))
    archive=repo/'backup_keep/archive/archive_store.jsonl'
    with archive.open() as f:first=json.loads(next(f))
    findings=dict(archive_keys=sorted(first),archive_is_defect_registry=False,
        compiler_error_confirmed_interpretation='scripts/93_summarize_corrected_run.py counts reports_error, not confirmed compiler defects',
        crashes_directory_files=len(list((repo/'results/crashes').glob('*'))),
        report_links_found_in_sample=False,downloaded_or_installed_compilers=False,unavailable_independent_semantic_defect_cases=True)
    save(root/'historical_defect_index.json',dict(evidence_kind='HISTORICAL_INDEX',bounded_selection='first 4 sorted metadata records in each of two named legacy result groups',
        records=records,class_counts=dict(Counter(r['classification'] for r in records)),parser_regressions=regressions,findings=findings,
        protected_file_hashes=hashes,newly_discovered_defects=0,historical_confirmed_defects=0,
        caveat='A is parser reuse only, B needs sufficient independent semantic proof, C is index only; differential candidates are not confirmed bugs'))
    print(f'Indexed {len(records)} legacy candidates; {len(regressions)} parser regressions; no confirmed defect evidence or class B Oracle.')


if __name__=='__main__':main()
