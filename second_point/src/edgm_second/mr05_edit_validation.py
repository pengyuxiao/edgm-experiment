"""Conservative source qualification and pre-observation MR05 witnesses."""
import re

from clang.cindex import CursorKind as K

from .active_enrichment import apply_edits
from .c11_type_queries import array_bounds
from .mr05_v2_semantics import MR05StaticAnalysis
from .source_edit import anchor, digest

VERSION = 'stage9a5-mr05-v1'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def tokens(cursor, path):
    result = []
    for token in cursor.get_tokens():
        a, b = token.extent.start, token.extent.end
        require(a.file and b.file and a.file.name == b.file.name == path,
                'TOKEN_OUTSIDE_MAIN_FILE')
        result.append((token.spelling, a.offset, b.offset))
    return result


def edit(data, start, end, after):
    require(0 <= start < end <= len(data), 'INVALID_EDIT_RANGE')
    return dict(start=start, end=end, before=data[start:end].decode(), after=after)


def map_offset(mapping, offset):
    for segment in mapping:
        a, b = segment['s']
        if segment['kind'] == 'identity' and a <= offset < b:
            return segment['p0'][0] + offset-a
    raise ValueError('USE_OVERLAPS_EDIT')


class QualifiedSource:
    def __init__(self, path, runtime):
        self.static = MR05StaticAnalysis(path, runtime)
        self.ast = self.static.queries.analysis
        self.graph = self.static.queries.graph
        self.data = self.ast.data
        self.path = str(self.ast.path)
        self.includes = [n.location.offset for n in self.ast.nodes if n.kind == K.INCLUSION_DIRECTIVE]
        self.line_directives = bool(re.search(rb'(?m)^\s*#\s*(?:line\b|[0-9])', self.data))

    def declarator(self, node_id, bounds):
        node = self.ast.nodes[node_id]
        parent = self.ast.parents[node_id]
        require(parent is not None and self.ast.nodes[parent].kind in {K.TRANSLATION_UNIT,K.DECL_STMT},
                'UNSUPPORTED_DECLARATION_SCOPE')
        if self.ast.nodes[parent].kind == K.DECL_STMT:
            require(self.ast.children[parent] == [node_id] and
                    self.ast.nodes[self.ast.parents[parent]].kind == K.COMPOUND_STMT,
                    'SHARED_OR_NONBLOCK_DECLARATOR')
        start, end = self.ast.extent(node_id)
        require(node.location.file.name == self.path and self.data[end:].lstrip().startswith(b';'),
                'SHARED_OR_NONPHYSICAL_DECLARATOR')
        require(not self.line_directives and not any(p >= start for p in self.includes),
                'UNKNOWN_HEADER_OR_LINE_MAPPING')
        lexical = tokens(node, self.path)
        name = next((i for i, (s, a, _) in enumerate(lexical)
                     if a == node.location.offset and s == node.spelling), None)
        require(name is not None and name > 0, 'DECLARATOR_IDENTIFIER_UNPROVED')
        # Ordinary decl-specifier tokens only. This retains any scalar typedef
        # unchanged. An array typedef would not supply all the written bounds.
        require(all(re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', t[0]) for t in lexical[:name]),
                'COMPLEX_TYPE_SPECIFIER')
        dims = []
        for i, bound in enumerate(bounds):
            part = lexical[name+1+3*i:name+4+3*i]
            require(len(part)==3 and part[0][0]=='[' and part[2][0]==']'
                    and part[1][0] == str(bound), 'NONLITERAL_OR_TYPEDEF_ARRAY_BOUND')
            dims.append((part[0][1],part[-1][2]))
        tail = lexical[name+1+3*len(bounds):]
        require(not tail or tail[0][0]=='=', 'DECLARATOR_TAIL_UNPROVED')
        return dims, bool(tail)

    def initializer_edits(self, node_id, bounds, merge_axis, initialized):
        lists = [i for i in self.ast.children[node_id] if self.ast.nodes[i].kind == K.INIT_LIST_EXPR]
        if not initialized:
            require(not lists, 'INITIALIZER_MISMATCH')
            return []
        require(len(lists)==1, 'NONBRACED_INITIALIZER')
        changes = []
        pending = [(lists[0],0)]
        while pending:
            current, depth = pending.pop()
            ts = tokens(self.ast.nodes[current], self.path)
            children = self.ast.children[current]
            require(len(ts)>=3 and ts[0][0]=='{' and ts[-1][0]=='}'
                    and len(children)==bounds[depth], 'PARTIAL_OR_UNBRACED_INITIALIZER')
            if depth == merge_axis+1:
                require(ts[-2][0]!=',', 'TRAILING_COMMA_AT_REMOVED_BRACE')
                changes.extend([edit(self.data,*ts[0][1:],''),edit(self.data,*ts[-1][1:],'')])
            if depth < len(bounds)-1:
                require(all(self.ast.nodes[c].kind==K.INIT_LIST_EXPR for c in children),
                        'DESIGNATED_OR_ELIDED_INITIALIZER')
                pending.extend((c,depth+1) for c in children)
            else:
                # Leaves are kept literally, but nested initialization,
                # designators, and statement expressions are outside scope.
                require(not any(t[0] in {'=', '{', '}'} for t in ts[1:-1]),
                        'COMPLEX_SCALAR_INITIALIZER')
        return changes

    def plan(self, node_id, axis):
        proof = self.static.mode_a(node_id, axis=axis)
        require(proof['status']=='PROVED_LOCAL', proof['reason'])
        bounds = [b['value'] for b in array_bounds(proof['before'])]
        dims, initialized = self.declarator(node_id, bounds)
        a, b = dims[axis][0], dims[axis+1][1]
        changes = [edit(self.data,a,b,f'[{bounds[axis]*bounds[axis+1]}]')]
        changes += self.initializer_edits(node_id,bounds,axis,initialized)
        proposed, mapping = apply_edits(self.data,changes)
        control_edits = {
            'equivalent_bound': edit(self.data,*dims[0],f'[( {bounds[0]} )]'),
            'larger_outer_bound': edit(self.data,*dims[0],f'[{bounds[0]+1}]'),
        }
        controls = {}
        for key, change in control_edits.items():
            content, transport = apply_edits(self.data,[change])
            controls[key] = dict(sha256=digest(content), mapping=transport, edit=change)
        return proof, changes, proposed, mapping, controls

    def witness(self, node_id, axis, output_path):
        proof, changes, proposed, mapping, controls = self.plan(node_id,axis)
        targets = []
        identity = proof['declaration']['identity']
        for index, use in enumerate(proof['paths']):
            terminal = use[-1]
            a, b = terminal['site']['range']
            use_id = terminal['node_id']
            left, right = (self.ast.extent(i) for i in self.ast.children[use_id])
            brackets = [start for s,start,_ in tokens(self.ast.nodes[use_id],self.path)
                        if s=='[' and left[1] <= start < right[0]]
            require(len(brackets)==1,'SUBSCRIPT_TOKEN_UNPROVED')
            start, end = map_offset(mapping,a), map_offset(mapping,b-1)+1
            require(self.data[a:b]==proposed[start:end], 'USE_BYTES_CHANGED')
            require(terminal['hypothetical']['status']=='INVALID', 'UNPROVED_CONSTRAINT')
            anchors = [dict(anchor(output_path,proposed,map_offset(mapping,point),start,end,identity['usr']),
                            role=role)
                       for role,point in [('subscript_operator',brackets[0]),('base_start',left[0])]]
            targets.append(dict(target_id=f'MR05:{index}', root='array-shape', category='invalid_subscript',
                 clause=proof['rule'], expression=dict(start_offset=start,end_offset=end), anchors=anchors))
        return dict(version=VERSION, source=self.path, source_sha256=digest(self.data),
                    parser_cache='DISABLED', p0_sha256=digest(self.data), p1_sha256=digest(proposed),
                    declaration_offset=identity['declaration_offset'], axis=axis, eligibility='QUALIFIED',
                    s_to_p0=[dict(kind='identity',s=[0,len(self.data)],p0=[0,len(self.data)])],
                    mapping=mapping, edits=sorted(changes,key=lambda x:x['start']), proof=proof,
                    targets=targets, controls=controls, category='invalid_subscript',
                    root=dict(id='array-shape', declaration=identity, target_count=len(targets)),
                    boundaries=['direct main-file syntax', 'runtime effect closure not proved',
                                'dependent parent-expression diagnostics not predicted',
                                'exact error/fatal anchors are an experimental contract']), proposed


def replay(source, runtime, witness, path, p1_bytes):
    planner=QualifiedSource(source,runtime)
    require(planner.path == witness['source'], 'SOURCE_PATH_MISMATCH')
    choices = [i for i,d in planner.graph['declarations'].items()
               if d['identity']['kind']=='VAR_DECL'
               and d['identity']['declaration_offset']==witness['declaration_offset']]
    require(len(choices)==1,'DECLARATION_IDENTITY_NOT_FOUND')
    current,data=planner.witness(choices[0],witness['axis'],path)
    return current==witness and data==p1_bytes
