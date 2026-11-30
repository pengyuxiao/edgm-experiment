"""Conservative exact matching, retaining multiple reasons and ambiguity."""
EXECUTION_FAILURES={'COMPILER_TIMEOUT','COMPILER_CRASH','EXECUTION_FAILED','ORACLE_INVALID','UNPARSED_DIAGNOSTIC'}


def compare(view,observation,oracle_valid=True):
    codes=set();matches=[];edges=[];relations=[]
    if not oracle_valid or view is None:return dict(status='ORACLE_INVALID',anomaly_types=['ORACLE_INVALID'],matches=[],edges=[],relations=[],execution_valid=False)
    if observation['process_status']=='timeout':codes.add('COMPILER_TIMEOUT')
    elif observation['driver_ice'] or observation['process_status']=='crashed' or (observation.get('returncode') or 0)<0:codes.add('COMPILER_CRASH')
    elif observation['process_status']=='execution_failed' or observation.get('returncode') is None:codes.add('EXECUTION_FAILED')
    errors=[d for d in observation['diagnostics'] if d['severity'] in ('error','fatal error')]
    if any(d['parse_status']!='LOCATED' or d['coordinate_status']!='EXACT' for d in errors):codes.add('UNPARSED_DIAGNOSTIC')
    if codes & {'COMPILER_TIMEOUT','COMPILER_CRASH','EXECUTION_FAILED'}:
        return dict(status='INVALID_EXECUTION',anomaly_types=sorted(codes),matches=[],edges=[],relations=[],execution_valid=False)
    targets=view['targets'];reverse={t['target_id']:[] for t in targets}
    for d in errors:
        location=[];compatible=[];rel=[]
        for t in targets:
            roles=[a['role'] for a in t['anchors'] if d['file']==a['file'] and d['byte_offset'] is not None and d['byte_offset']==a['offset']]
            if roles:location.append(t['target_id'])
            if roles and d['diagnostic_category']==t['category']:compatible.append(t['target_id'])
            a=t['anchors'][0];same=d['file']==a['file'];expr=t['expression'];offset=d['byte_offset']
            rel.append(dict(target_id=t['target_id'],anchor_roles=roles,expected_roles=[x['role'] for x in t['anchors']],
                file_relation='same_source' if same else 'other_or_missing_source',
                line_relation='unknown' if d['line'] is None else 'same' if d['line']==a['line'] else 'before' if d['line']<a['line'] else 'after',
                byte_delta=offset-a['offset'] if same and offset is not None else None,
                within_target_expression=bool(same and offset is not None and expr['start_offset']<=offset<expr['end_offset'])))
        edges.append(dict(diagnostic_id=d['diagnostic_id'],location_targets=location,compatible_targets=compatible))
        relations.append(dict(diagnostic_id=d['diagnostic_id'],relations=rel))
        for target in compatible:reverse[target].append(d['diagnostic_id'])
        if not compatible:
            if location:codes.add('TARGET_CATEGORY_MISMATCH')
            elif d['diagnostic_category']==view['category']:codes.add('TARGET_LOCATION_MISMATCH')
            else:codes.add('UNEXPECTED_ERROR')
    ambiguity=[]
    for edge in edges:
        eligible=edge['compatible_targets']
        if len(eligible)==1 and len(reverse[eligible[0]])==1:matches.append(dict(diagnostic_id=edge['diagnostic_id'],target_id=eligible[0]))
        elif eligible:ambiguity.append(edge)
    if ambiguity:
        codes.update(('TARGET_COVERAGE_INCOMPLETE','AMBIGUOUS_TARGET_ASSIGNMENT'))
        if any(len(v)>1 for v in reverse.values()):codes.add('UNEXPECTED_ERROR')
    covered={m['target_id'] for m in matches};missing=[t['target_id'] for t in targets if t['target_id'] not in covered]
    if len(errors)>len(targets):codes.add('UNEXPECTED_ERROR')
    if missing:
        codes.add('MISSING_TARGET_DIAGNOSTIC' if not covered else 'TARGET_COVERAGE_INCOMPLETE')
    if observation.get('returncode')==0 and errors:codes.add('EXECUTION_FAILED')
    return dict(schema_version='comparison-v1',status='NORMAL' if not codes else 'REVIEW_REQUIRED',
        anomaly_types=sorted(codes),matches=matches,edges=edges,relations=relations,ambiguity=ambiguity,
        missing_targets=missing,expected_target_count=len(targets),observed_error_count=len(errors),
        unknown_categories=sum(d['diagnostic_category']=='unknown' for d in errors),
        execution_valid=not bool(codes & {'COMPILER_TIMEOUT','COMPILER_CRASH','EXECUTION_FAILED'}),
        policy='strict experiment contract; neither exact caret nor per-violation error count is mandated by C11')
