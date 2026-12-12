"""Pinned, versioned diagnostic rules and explicit source-coordinate transport."""
from pathlib import Path
import re
import json

RULE_VERSION='gcc15.1-clang22.1-category-v1'
VERSIONS={'gcc':'15.1.0','clang':'22.1.0'}
RULES={
 'gcc':[(r"cannot take address of bit-field '[^']+'",'address_of_bitfield'),
        (r"incompatible type for argument 1 of .+",'incompatible_struct_argument'),
        (r"assignment of read-only variable '[^']+'",'aggregate_not_modifiable_due_to_const_member')],
 'clang':[(r'address of bit-field requested','address_of_bitfield'),
          (r'passing .+ to parameter of incompatible type .+','incompatible_struct_argument'),
          (r"cannot assign to variable '[^']+' with (?:nested )?const-qualified data member '[^']+'",'aggregate_not_modifiable_due_to_const_member')]}


def normalize(message,identifiers=None,paths=()):
    text=message
    for path in sorted(paths,key=len,reverse=True):text=text.replace(str(path),'<source>')
    for name,replacement in sorted((identifiers or {}).items(),key=lambda x:len(x[0]),reverse=True):
        text=re.sub(r'(?<!\w)'+re.escape(name)+r'(?!\w)',lambda m:replacement,text)
    return re.sub(r'\s+',' ',text).strip()


def byte_location(source,line,column,kind):
    """Exact conversion. GCC non-ASCII width support is deliberately bounded."""
    rows=source.splitlines(keepends=True)
    if not line or not column or line<1 or column<1 or line>len(rows):return None,'INVALID_COORDINATE'
    row=rows[line-1].rstrip(b'\r\n');base=sum(map(len,rows[:line-1]))
    if kind=='utf8-byte-column':
        if column>len(row)+1:return None,'INVALID_COORDINATE'
        try:row[:column-1].decode('utf-8')
        except UnicodeDecodeError:return None,'INSIDE_UTF8_CHARACTER'
        return base+column-1,'EXACT'
    if kind!='display-column':return None,'UNSUPPORTED_COORDINATE_UNIT'
    display=1;offset=0;positions=[]
    try:text=row.decode('utf-8')
    except UnicodeDecodeError:return None,'INVALID_UTF8'
    # Only these multibyte widths are independently calibrated; no guessed
    # wcwidth/emoji/locale equivalence outside this explicit subset.
    widths={'é':1,'中':2}
    for char in text:
        if display==column:positions.append(base+offset)
        if char=='\t':width=8-(display-1)%8
        elif 32<=ord(char)<127:width=1
        elif char in widths:width=widths[char]
        else:return None,'UNCALIBRATED_DISPLAY_CHARACTER'
        display+=width;offset+=len(char.encode())
    if display==column:positions.append(base+offset)
    return (positions[0],'EXACT') if len(positions)==1 else (None,'INVALID_OR_AMBIGUOUS_DISPLAY_COLUMN')


def parse(process,compiler,version,reference,sources=None,identifiers=None,cwd=None,rule_set=None,semantic_context=None):
    if rule_set is not None:
        if rule_set not in {'stage7a-c11-v1', 'c11-diagnostic-quality-v2'}:
            raise ValueError('UNKNOWN_DIAGNOSTIC_RULE_SET')
        from .stage7_diagnostics import extend
        return extend(parse(process,compiler,version,reference,sources,identifiers,cwd),semantic_context,
                      quality_v2=rule_set=='c11-diagnostic-quality-v2')
    sources=sources or {};cwd=Path(cwd or Path.cwd());kind='display-column' if compiler=='gcc' else 'utf8-byte-column'
    diagnostics=[];preamble=[];supported=version==VERSIONS.get(compiler)
    # Legacy EDGM also saved GCC's native JSON diagnostics in *.stderr.txt.
    # Preserve JSON pointers rather than fabricating textual headers/columns.
    try:structured=json.loads(process.get('stderr',''))
    except (ValueError,TypeError):structured=None
    if compiler=='gcc' and isinstance(structured,list) and structured and all(isinstance(x,dict) and 'kind' in x and 'message' in x for x in structured):
        def visit(items,prefix=''):
            for i,d in enumerate(items):
                pointer=f'{prefix}/{i}';locations=d.get('locations',[]);caret=locations[0].get('caret',{}) if locations else {}
                file=caret.get('file');file=str((cwd/file).resolve()) if file else None;row=caret.get('line');origin=d.get('column-origin',1)
                unit='utf8-byte-column' if 'byte-column' in caret else 'display-column';col=caret.get('byte-column',caret.get('display-column'))
                offset=None;coordinate='MISSING_LOCATION'
                if file in sources and row and col is not None and origin in (0,1):offset,coordinate=byte_location(sources[file],row,col+1-origin,unit)
                category='unknown'
                for pattern,label in RULES['gcc'] if supported else []:
                    if re.fullmatch(pattern,d['message']):category=label;break
                diagnostics.append(dict(diagnostic_id='gcc:json:'+pointer,compiler_id=compiler,compiler_version=version,severity=d['kind'],file=file,reported_file=caret.get('file'),line=row,column=col,
                    coordinate_kind=unit,coordinate_origin=origin,byte_offset=offset,coordinate_status=coordinate,raw_message=d['message'],normalized_message=normalize(d['message'],identifiers,list(sources)),
                    diagnostic_category=category,raw_output_reference=reference,raw_output_line=None,raw_output_json_pointer=pointer,
                    parse_status=('LOCATED' if file and row and col is not None else 'MISSING_LOCATION') if supported else 'UNSUPPORTED_COMPILER_VERSION',
                    category_rule_version=RULE_VERSION,raw_lines=[]))
                visit(d.get('children',[]),pointer+'/children')
        visit(structured)
        return dict(schema_version='diagnostics-v1',compiler_id=compiler,compiler_version=version,coordinate_kind='per-json-caret',diagnostics=diagnostics,preamble=[],
            driver_ice=bool(re.search('internal compiler error:',process.get('stderr',''),re.I)),process_status=process['status'],returncode=process.get('returncode'),raw_output_reference=reference,rule_version=RULE_VERSION)
    for number,line in enumerate(process.get('stderr','').splitlines(),1):
        header=None
        for pattern,status in [(r'^(.*):(\d+):(\d+):\s*(fatal error|error|warning|note):\s*(.*)$','LOCATED'),
                               (r'^(.*):(\d+):\s*(fatal error|error|warning|note):\s*(.*)$','MISSING_COLUMN'),
                               (r'^(?:[^:]+:\s*)?(fatal error|error|warning|note):\s*(.*)$','MISSING_LOCATION')]:
            m=re.match(pattern,line)
            if m:header=(m.groups(),status);break
        if header:
            groups,status=header
            if status=='LOCATED':file,row,col,severity,message=groups;row=int(row);col=int(col)
            elif status=='MISSING_COLUMN':file,row,severity,message=groups;row=int(row);col=None
            else:severity,message=groups;file=None;row=col=None
        elif re.search(r'\b(?:error|fatal error)\b',line,re.I) and not re.match(r'^\s*(?:\d+\s*\||\||\d+ errors? generated\.)',line):
            file=None;row=col=None;severity='error';message=line;status='UNPARSED_ERROR'
        else:
            if diagnostics:diagnostics[-1]['raw_lines'].append(dict(line=number,text=line))
            else:preamble.append(dict(line=number,text=line))
            continue
        resolved=str((cwd/file).resolve()) if file and not Path(file).is_absolute() else str(Path(file).resolve()) if file else None
        category='unknown'
        if supported:
            for pattern,label in RULES[compiler]:
                if re.fullmatch(pattern,message):category=label;break
        offset=None;coordinate_status='MISSING_LOCATION'
        if resolved in sources and row and col:offset,coordinate_status=byte_location(sources[resolved],row,col,kind)
        elif resolved and row and col:coordinate_status='SOURCE_UNAVAILABLE'
        diagnostics.append(dict(diagnostic_id=f'{compiler}:{number}',compiler_id=compiler,compiler_version=version,
            severity=severity,file=resolved,reported_file=file,line=row,column=col,coordinate_kind=kind,
            byte_offset=offset,coordinate_status=coordinate_status,raw_message=message,
            normalized_message=normalize(message,identifiers,list(sources)),diagnostic_category=category,
            raw_output_reference=reference,raw_output_line=number,parse_status=status if supported else 'UNSUPPORTED_COMPILER_VERSION',
            category_rule_version=RULE_VERSION,raw_lines=[dict(line=number,text=line)]))
    crash=bool(re.search(r'internal compiler error:|PLEASE submit a bug report|LLVM ERROR:',process.get('stderr',''),re.I))
    return dict(schema_version='diagnostics-v1',compiler_id=compiler,compiler_version=version,coordinate_kind=kind,
        diagnostics=diagnostics,preamble=preamble,driver_ice=crash,process_status=process['status'],returncode=process.get('returncode'),
        raw_output_reference=reference,rule_version=RULE_VERSION)
