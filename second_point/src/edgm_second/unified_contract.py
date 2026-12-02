"""Read-only adapters for frozen actions and three independent Oracle schemas."""
from dataclasses import dataclass,asdict
from pathlib import Path
from .source_edit import digest
from .active_oracle import build_oracle,verify_active_oracle
from .mr_member_const_aggregate_write import MR_ID as CONST,build,verify

BITFIELD='MR_MEMBER_BITFIELD_ADDRESSABILITY'
TYPEDEF='MR_TYPEDEF_INDIRECT_STRUCT_ARG'


@dataclass(frozen=True)
class CandidateAction:
    action_id:str
    seed_id:str
    p0_id:str
    p0_sha256:str
    mr_id:str
    position_id:str
    enrichment_family:str
    semantic_context_signature:str
    candidate_identity:dict
    admission_reference:str
    provenance_reference:str
    p0_file:str

    @classmethod
    def from_record(cls,a):
        identity={k:a[k] for k in ('seed_id','P0_id','mr_id','position_id','enrichment_family','semantic_context_signature','candidate_id')}
        return cls(a['candidate_id'],a['seed_id'],a['P0_id'],a['P0_id'],a['mr_id'],a['position_id'],a['enrichment_family'],
            a['semantic_context_signature'],identity,str(Path(a['directory'])/'P0_validation.json'),str(Path(a['directory'])/'enrichment.json'),a['p0_file'])

    def to_dict(self):return asdict(self)


class MRRegistry:
    """Frozen three-entry registry: no MR or historical Oracle rewriting."""
    ids=(BITFIELD,TYPEDEF,CONST)

    def __init__(self,include_stage7a=False):
        if include_stage7a:
            from .stage7_mr import IDS
            self.ids=type(self).ids+IDS

    def bind_provenance(self,action,enrichment):
        expected=(action.mr_id,action.p0_sha256,action.position_id,action.semantic_context_signature,action.enrichment_family)
        actual=(enrichment['mr_id'],enrichment['p0_sha256'],enrichment['position']['position_id'],enrichment['semantic_context_signature'],enrichment['enrichment_family'])
        if expected!=actual or action.p0_id!=action.p0_sha256:raise ValueError('CANDIDATE_METADATA_BINDING')
        mapping={'candidate_id':action.action_id,'seed_id':action.seed_id,'P0_id':action.p0_id,'mr_id':action.mr_id,
            'position_id':action.position_id,'enrichment_family':action.enrichment_family,'semantic_context_signature':action.semantic_context_signature}
        if action.candidate_identity!=mapping:raise ValueError('CANDIDATE_IDENTITY_BINDING')

    def generate(self,action,p1_path,runtime,profile,admission,enrichment):
        if action.mr_id not in self.ids:raise ValueError('UNREGISTERED_MR')
        self.bind_provenance(action,enrichment)
        if digest(Path(action.p0_file).read_bytes())!=action.p0_sha256:raise ValueError('ACTION_P0_HASH')
        if action.mr_id.startswith('MR') and action.mr_id[2:].isdigit():
            from .stage7_mr import build as stage7_build
            return stage7_build(action.p0_file,p1_path,runtime,admission,enrichment)
        if action.mr_id==CONST:return build(action.p0_file,p1_path,runtime,admission,enrichment)
        return build_oracle(action.p0_file,p1_path,enrichment,runtime,profile,admission)

    def replay(self,w):
        if w['mr_id'] not in self.ids:raise ValueError('UNREGISTERED_MR')
        args=[Path(w[k]).read_bytes() for k in ('s_file','p0_file','p1_file')]
        if w.get('schema_version')=='stage7a-constraint-witness-v1':
            from .stage7_mr import replay
            return replay(w,*args)
        return verify(w,*args) if w['mr_id']==CONST else verify_active_oracle(w,*args)

    def view(self,w):
        """Only call after replay. Targets have independent identity, not caret ID."""
        if w.get('schema_version')=='stage7a-constraint-witness-v1':
            if w['mr_id'] not in self.ids:raise ValueError('UNREGISTERED_MR')
            from .stage7_mr import make_view
            return make_view(w,Path(w['p1_file']).read_bytes())
        f=w if w['mr_id']==CONST else w['formal_witness'];targets=[]
        if w['mr_id']==TYPEDEF:
            a=f['source_anchors']['argument']['p1'];uses=[dict(argument=dict(p1=a))];roles=('argument',)
        elif w['mr_id']==BITFIELD:uses=f['affected_uses'];roles=('address','member')
        elif w['mr_id']==CONST:uses=f['affected_uses'];roles=('lhs','operator')
        else:raise ValueError('UNREGISTERED_MR')
        for i,use in enumerate(uses):
            anchors=[dict(role=r,**use[r]['p1']) for r in roles]
            expression=(use.get('expression') or use.get('address') or use.get('argument'))['p1']
            targets.append(dict(target_id=f"{w['mr_id']}:{i}:{anchors[0]['node_identity']}",
                category=f['expected_error']['category'],anchors=anchors,expression=expression))
        enrichment=w.get('active_enrichment') or {}
        names={v:f'<id:{k}>' for k,v in enrichment.get('names',{}).items()}
        parameter=enrichment.get('position',{}).get('parameter')
        if parameter:names[parameter]='<id:original_parameter>'
        if w['mr_id']==BITFIELD:
            facts={k:f['width_proof'][k] for k in ('base_type','width')}
        elif w['mr_id']==TYPEDEF:
            facts=dict(expected_fields=[x['kind'] for x in f['expected_parameter_type']['fields']],
                actual_fields=[x['kind'] for x in f['actual_argument_type']['p1']['fields']],
                record_identity_relation='distinct_incompatible',typedef_depth=len(f['call_expression']['p0_argument_chain']))
        else:
            facts=dict(canonical_kind=f['proof']['canonical_kind'],containment_depth=len(f['proof']['containment']),
                qualifiers_before=f['proof']['qualifiers_before'],qualifiers_after=f['proof']['qualifiers_after'])
        return dict(schema_version='oracle-view-v1',mr_id=w['mr_id'],constraint_id=f['constraint_id'],dependency_facts=facts,
            category=f['expected_error']['category'],targets=targets,p1_file=w['p1_file'],p1_sha256=w['p1_sha256'],
            identifiers=names,dependency_type=enrichment.get('enrichment_family',w['mr_id']),
            standard_policy='at least one diagnostic under C11; exact per-target error coverage is the stricter experiment contract')
