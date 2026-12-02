"""Versioned experiment eligibility, separate from installed MR code."""
import json
from pathlib import Path
from .unified_contract import MRRegistry,BITFIELD,TYPEDEF,CONST
from .source_edit import digest

VERSION='stage7b-enabled-mrs-v1'
LEGACY={'MR01':BITFIELD,'MR02':TYPEDEF,'MR03':CONST}
ISOLATED={'MR14':'exact_location_review','MR41':'exact_location_review','MR45':'exact_location_review',
          'MR55':'exact_location_review','MR56':'exact_location_review',
          'MR23':'error_only_extension','MR34':'error_only_extension','MR46':'error_only_extension'}


def configuration(path):
    path=Path(path);rows=json.loads(path.read_text())['mrs']
    if [r['mr_id'] for r in rows]!=[f'MR{i:02d}' for i in range(1,61)]:raise ValueError('MR_INVENTORY_ORDER')
    enabled=[r['mr_id'] for r in rows if r['status'] in ('REUSED_EXISTING_IMPLEMENTATION','IMPLEMENTED_STRICT_VALIDATED')]
    if len(enabled)!=52 or set(ISOLATED)&set(enabled):raise ValueError('STAGE7A_ELIGIBILITY_CHANGED')
    return dict(schema_version=VERSION,source_registry_sha256=digest(path.read_bytes()),
                entries=[dict(number=r['mr_id'],internal_id=LEGACY.get(r['mr_id'],r['mr_id']),
                              enabled=r['mr_id'] in enabled,reason=ISOLATED.get(r['mr_id'],'strictly_validated_or_reused')) for r in rows],
                enabled_numbers=enabled,default_legacy_registry_unchanged=True)


class Stage7BRegistry(MRRegistry):
    def __init__(self,config):
        if config.get('schema_version')!=VERSION:raise ValueError('ENABLED_CONFIG_VERSION')
        entries=config['entries'];numbers=[e['number'] for e in entries if e['enabled']]
        if [e['number'] for e in entries]!=[f'MR{i:02d}' for i in range(1,61)] or len(numbers)!=52 or set(numbers)&set(ISOLATED):raise ValueError('MR_ELIGIBILITY')
        if numbers!=config['enabled_numbers'] or any(e['internal_id']!=LEGACY.get(e['number'],e['number']) for e in entries):raise ValueError('MR_NUMBER_MAPPING')
        self.ids=tuple(e['internal_id'] for e in entries if e['enabled']);self.config=config

    def generate(self,action,p1_path,runtime,profile,admission,enrichment):
        if action.mr_id not in self.ids:raise ValueError('INELIGIBLE_STAGE7B_MR')
        if enrichment.get('schema_version')=='stage7b-enrichment-v1':
            from .stage7b_transform import build
            self.bind_provenance(action,enrichment)
            return build(action.p0_file,p1_path,runtime,admission,enrichment)
        return super().generate(action,p1_path,runtime,profile,admission,enrichment)

    def replay(self,w):
        if w['mr_id'] not in self.ids:raise ValueError('INELIGIBLE_STAGE7B_MR')
        if w.get('schema_version')=='stage7b-constraint-witness-v1':
            from .stage7b_transform import replay
            return replay(w,*[Path(w[k]).read_bytes() for k in ('s_file','p0_file','p1_file')])
        return super().replay(w)

    def view(self,w):
        if w['mr_id'] not in self.ids:raise ValueError('INELIGIBLE_STAGE7B_MR')
        if w.get('schema_version')=='stage7b-constraint-witness-v1':
            from .stage7_mr import make_view
            return make_view(w,Path(w['p1_file']).read_bytes())
        return super().view(w)
