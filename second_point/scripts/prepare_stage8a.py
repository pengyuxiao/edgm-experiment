from pathlib import Path
from collections import Counter
import json,re,os,sys,subprocess,sysconfig,hashlib,shutil
import importlib.metadata
from edgm_second.stage8a import BASE,ROOT,hashfile,read,CONTRACT
from edgm_second.stage7c import frozen
from edgm_second.environment import run_process
from edgm_second.context_run import write

TMP=Path('/tmp/stage8a-research')
for d in ('bugs','fix_patches','source_snapshots','regression_tests'):
 (BASE/d).mkdir(exist_ok=True)
repo=ROOT.parent
old=read(ROOT/'evidence/stage7d/environment_snapshot.json')
protected={p:hashfile(p) for p in old['runtime_and_toolchain_hashes'] if Path(p).is_file()}
tracked={p:hashfile(repo/p) if (repo/p).is_file() else None for p in subprocess.check_output(['git','ls-files','-z'],cwd=repo).decode().split('\0') if p}
frozen(BASE/'before_hashes.json',tracked)
write(BASE/'environment_snapshot.json',dict(commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),
 worktree=subprocess.check_output(['git','status','--short'],cwd=repo,text=True).splitlines(),python=sys.version,
 python_executable=str(Path(sys.executable).resolve()),platform=os.uname()._asdict() if hasattr(os.uname(),'_asdict') else list(os.uname()),
 protected_toolchain=protected,python_dependencies=sorted({(d.metadata['Name'],d.version) for d in importlib.metadata.distributions() if d.metadata['Name']})))
# Ubuntu APT metadata binds the exact packages to authenticated index hashes.
pkgdir=Path('/tmp/stage8a-debs')
pkgs=[]
for p in sorted(pkgdir.glob('*.deb')):
 name=subprocess.check_output(['dpkg-deb','-f',str(p),'Package'],text=True).strip()
 version=subprocess.check_output(['dpkg-deb','-f',str(p),'Version'],text=True).strip()
 meta=subprocess.check_output(['apt-cache','show',f'{name}={version}'],text=True)
 sha=hashfile(p)
 assert 'SHA256: '+sha in meta
 origin=re.search(r'^Filename: (.*)$',meta,re.M).group(1)
 pkgs.append(dict(package=name,version=version,sha256=sha,url='http://archive.ubuntu.com/ubuntu/'+origin,apt_index_hash_verified=True))
lib=pkgdir/'root/usr/lib/x86_64-linux-gnu'
exes={
 'clang18':('clang','18.1.3',str(pkgdir/'root/usr/bin/clang-18'),['/usr/bin/env','LD_LIBRARY_PATH='+str(lib)],['-resource-dir','/usr/lib/llvm-18/lib/clang/18']),
 'clang22':('clang','22.1.0','/opt/llvm-22.1.0/bin/clang-22',[],[]),
 'gcc13':('gcc','13.3.0','/usr/bin/gcc-13',[],[]),
 'gcc15':('gcc','15.1.0','/opt/gcc-15.1.0/bin/gcc',[],[])}
tools={}
for name,(comp,version,path,prefix,argv) in exes.items():
 result=run_process([*prefix,path,'--version'],10)
 assert result['status']=='ok' and version in result['stdout']
 deps={str(p):hashfile(p) for p in lib.glob('libclang-cpp.so*') if p.is_file()} if name=='clang18' else {}
 tools[name]=dict(compiler=comp,version=version,path=path,prefix=prefix,extra_args=argv,sha256=hashfile(path),
   version_observation=result,execution_dependencies=deps,release_tag=('llvmorg-' if comp=='clang' else 'releases/gcc-')+version,
   package_identity=pkgs if name=='clang18' else ('Ubuntu gcc-13 13.3.0-6ubuntu2~24.04.1' if name=='gcc13' else 'project pinned binary'),
   target=run_process([*prefix,path,'-dumpmachine'],10)['stdout'].strip())
write(BASE/'historical_toolchain_manifest.json',dict(tools=tools,isolated_packages=pkgs,
 install_rule='apt-get download clang-18 libclang-cpp18; verify SHA256 against apt-cache show; dpkg-deb -x into /tmp/stage8a-debs/root; no host install'))
write(BASE/'toolchain_inventory.json',tools)
write(BASE/'toolchain_availability.json',dict(available=list(tools),unavailable_exact_report_builds=['Clang 3.7','Clang 16.0.0','Clang 17.0.4','Clang 19 development snapshot','Clang 20.1.0','LLVM historical trunk hashes','GCC releases prior to GCC 13'],
 reason='only isolated Ubuntu Clang18 and local GCC13 were prepared for historical trials; specific earlier/development packages or source builds were not prepared'))
issues={}
for p in sorted(TMP.glob('clang-*.json')):
 d=json.loads(p.read_text())
 for x in d['items']:issues[x['number']]=x

# report subset: mode, expected disposition, matching reported symptom, rule, family, MR, coverage
clang={
 179403:('c11','accept','invalid operands to binary expression','6.5.9p2; 6.3.2.1p2','atomic_function_rvalue','MR52','PARTIALLY_COVERED'),
 60171:('gnu11','accept','invalid argument type','6.5.3.3; GNU statement expressions','atomic_statement_expression','MR52','PARTIALLY_COVERED'),
 53804:('c11','accept','illegal initializer|incompatible|compile-time constant','6.7.9p11','atomic_initialization','MR52','PARTIALLY_COVERED'),
 49563:('c11','accept','initializer element is not a compile-time constant','6.3.2.3p3; 6.7.9p4','atomic_function_pointer_initialization','MR52','PARTIALLY_COVERED'),
 48742:('c17','accept','initializing.*incompatible type','6.5.16p3','atomic_assignment_value','MR52','PARTIALLY_COVERED'),
 39596:('c11','accept','where arithmetic or pointer type is required','6.5.4p2','atomic_scalar_cast','MR52','PARTIALLY_COVERED'),
 39494:('c11','accept','typedef redefinition with different types','WG14 DR423; C11 baseline interpretation disputed','qualified_function_return_redeclaration','MR50','PARTIALLY_COVERED'),
 39491:('c11','accept','typedef redefinition with different types','6.7p3; 6.7.6.2p4','prototype_star_array_typedef','MR42','PARTIALLY_COVERED'),
 28814:('c11','accept','illegal initializer type','6.7.9p11','atomic_brace_initialization','MR52','PARTIALLY_COVERED'),
 39276:('c11','accept','undeclared identifier','6.2.1p4; 6.9.1','old_style_parameter_scope',None,'NOT_COVERED'),
 39272:('c11','accept','redefinition of','6.2.1p4; 6.7.2.3','nested_tag_prototype_scope','MR07','PARTIALLY_COVERED'),
 207357:('c23','accept','unnamed enumeration must be a definition|expected expression','C23 fixed enum specifier; generic association','fixed_enum_generic','MR21','CONSTRAINT_ONLY_COVERED'),
 81472:('gnu2x','accept','alignas.*attribute cannot be applied to types|expected','C23 6.7.5p2','member_alignment_parser','MR38','CONSTRAINT_ONLY_COVERED'),
 69167:('c2x','accept','thread.local|thread-local|declared','C23 thread-local storage specifier','thread_local_synonym','MR58','CONSTRAINT_ONLY_COVERED'),
 92847:('c23','accept','restrict requires a pointer','C23 qualifier constraints; N3220 6.7.4','restrict_array_typedef',None,'NOT_COVERED'),
 146351:('c23','accept','undeclared identifier','C23 6.7.3.6p4','fixed_enum_typeof','MR21','PARTIALLY_COVERED')}
# GCC test snapshots come from the actual added sections of the fixed commits.
gcc={
 96377:('pr96377-2.c','gnu11',['-flax-vector-conversions'],'accept','incompatible types','GNU vector conversions','vector_initializer_conversion',None,'NOT_COVERED'),
 119001:('pr119001-2.c','gnu11',[],'reject','initialization of.*flexible array member','GNU flexible array in union extension','union_flexible_array_initializer','MR48','PARTIALLY_COVERED'),
 111708:('pr111708-1.c','gnu11',[],'diagnostic_difference',"function previously declared.*static.*redeclared.*extern",'6.2.2p7 undefined behavior; compiler policy','shadowed_function_linkage','MR42','PARTIALLY_COVERED'),
 107164:('c99-tag-4.c','c99',['-pedantic-errors'],'diagnostic_difference',"empty declaration of .*enum.* type does not redeclare tag",'C99 enumeration tag redeclaration; GNU extension by default','empty_enum_tag',None,'NOT_COVERED'),
 32122:('comp-goto-6.c','gnu11',[],'reject','computed goto must be pointer type','GCC labels-as-values extension','computed_goto_non_pointer','MR13','PARTIALLY_COVERED'),
 105149:('pr105149.c','gnu11',['-O2'],'reject',"second argument to .*va_arg.* is a function type",'7.16.1.1p2 object type premise; diagnostic is compiler policy','va_arg_function_type','MR51','PARTIALLY_COVERED'),
 63543:('pr63543.c','gnu11',[],'reject','dereferencing pointer to incomplete type','6.5.2.3; diagnostic deduplication','incomplete_member_duplicate','MR09','PARTIALLY_COVERED')}
# Probe a 16-record fixed subset. Remaining admitted records remain documented.
picked_clang=[179403,60171,49563,48742,39596,39491,39276,39272,207357,81472,69167]
picked_gcc=[96377,111708,107164,32122,105149]
records=[]
jobs=[]
log=[]
sources=[]
standard='https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf'
recipe_sources={int(a['mr_number'][2:]):a['oracle_reference'] for a in read(ROOT/'evidence/stage7b/candidate_pool.json')['valid_candidates']}

def base(comp,num,url,title,status,mode,rule,family,mr,coverage):
 return dict(schema_version='historical-diagnostic-bug-v1',record_id=f'{comp}-{num}',compiler=comp,official_bug_id=str(num),
   official_bug_url=url,report_title=title,report_date=None,official_status=status,confirmation_evidence=None,
   developer_confirmation_status='UNKNOWN',duplicate_of=None,root_cause_group=f'{comp}-{num}',affected_versions=None,fixed_versions=None,
   affected_commit=None,fix_commit=None,language_standard=mode,original_compiler_arguments=None,required_target_architecture=None,
   required_abi=None,required_headers=[],required_extensions=['GNU'] if mode.startswith('gnu') else [],environment_constraints='x86_64 Linux execution; other targets untested',
   diagnostic_defect_category=None,expected_diagnostic=None,reported_actual_diagnostic=None,language_constraint=rule,
   standard_clause=rule,independent_semantic_evidence=None,diagnostic_severity='error',expected_location_evidence=None,
   implementation_specific_behavior=None,extension_or_warning_boundary='normative diagnostic need not be severity error',
   original_trigger_file=None,original_trigger_sha256=None,minimized_trigger_file=None,minimized_trigger_sha256=None,
   regression_test_reference=None,regression_test_commit=None,fix_patch_reference=None,relevant_source_files=[],
   root_cause_description=None,root_cause_evidence_level='UNESTABLISHED',source_references=[url,standard] if mode in ('c11','gnu11') else [url],
   semantic_constraint_family=family,involved_declaration_kinds=None,involved_expression_kinds=None,
   type_dependency=None,declaration_use_dependency=None,scope_dependency=None,value_dependency=None,control_dependency=None,
   diagnostic_recovery_dependency=None,source_location_dependency=None,known_trigger_conditions='observed structure only: '+family,
   unknown_trigger_conditions='necessity of individual source features untested',in_scope=True,current_mr=mr,
   current_mr_compatibility=coverage,current_oracle_compatibility='no directly witnessed historical executable/diagnostic contract',
   matching_stage7b_reference=recipe_sources.get(int(mr[2:])) if mr else None,
   eligibility_reason='historical relevance and exact candidate mechanism have not both been verified',
   unresolved_questions='affected/fixed lineage or additional dependence may require independent review')

def trigger(rec,code,origin):
 folder=BASE/'bugs'/rec['compiler']/rec['record_id']
 folder.mkdir(parents=True,exist_ok=True)
 p=folder/'trigger.c'
 p.write_bytes(code.encode())
 rec.update(original_trigger_file=str(p.relative_to(BASE)),original_trigger_sha256=hashfile(p),trigger_origin=origin)

def observations(rec, current_only=False):
 mode=rec['language_standard']
 native=rec['native_probe_arguments']
 comp=rec['compiler']
 hist='clang18' if comp=='clang' else 'gcc13'
 current='clang22' if comp=='clang' else 'gcc15'
 for key in (hist,current):
  argv=[*tools[key]['extra_args'],*native]
  if key=='clang18' and argv.count('-std=c23'):
   argv[argv.index('-std=c23')]='-std=c2x'
  jobs.append(dict(record_id=rec['record_id'],tool=key,mode='source_native',argv=argv,
    role='historical' if key==hist else 'fixed' if rec.get('current_release_has_fix') else 'current',
    version_binding_verified=key==hist and rec.get('historical_version_binding_verified',False),
    mode_note='sanitize build action to syntax-only; C23 spelled c2x on older driver when needed'))
 if mode in ('c11','c17','gnu11','c99') and rec.get('strict_c11_comparable',False):
  for key in ('gcc15','clang22'):
   jobs.append(dict(record_id=rec['record_id'],tool=key,mode='strict_c11',argv=CONTRACT,role='current',version_binding_verified=False))

# Indented/mixed markdown cases transcribed from the issue text.
manual={
 39596:'int main()\n{\n  (_Atomic int)0;\n}\n',
 39491:'int main()\n{\n  typedef void t(int (*)[*]);\n  typedef void t(int (*)[*]);\n}\n',
 39276:'void f(e)\n  enum { x } e;\n{\n  x;\n}\n\nint main()\n{\n}\n',
 39272:'struct T;\n\nvoid f(\n  struct S {\n    struct T {\n      int a;\n    } *b;\n  }\n);\n\nstruct T {\n  int c;\n};\n\nint main()\n{\n}\n',
 49563:'typedef void (*fp)(void);\n_Atomic fp ptr1 = ((void(*)(void))0);\n_Atomic fp ptr2 = ((void*)0);\n',
 48742:'void foo() {\n  _Atomic int x;\n  int y = (x = 2);\n}\n',
 28814:'static _Atomic(unsigned long long) i = {0};\n',
 53804:None}
affected={60171:['16.0.0'],81472:['17.0.4'],92847:['19.0.0 development a2692ac23f14'],146351:['20.1.0'],
          69167:['17, patch level unspecified'],28814:['3.7'],48742:['493f1407927cdf6db2e08f150ed9f9b8abe4ac45']}
prose={
 39596:'A cast to atomic scalar int is expressly permitted by C11 6.5.4p2.',
 39276:'The enumerator is introduced in the declaration list of an old-style definition and is used in that definition.',
 39272:'The nested tag is introduced within a prototype scope; file scope has an independent definition.',
 60171:'The atomic variable is read in a GNU statement expression; contrast the direct atomic lvalue read in the same report. GNU semantics require separate interpretation.',
 49563:'The cast of integer constant zero to void pointer is a null pointer constant. Static initialization of the atomic function pointer does not require a runtime value.',
 39491:'The two function prototypes use unspecified VLA bounds in prototype scope. The question is compatibility of redeclared typedef, not evaluation of the bound.',
 48742:'The type of the assignment value follows the lvalue conversion description in 6.5.16p3, which is relevant to dropping the atomic qualification.',
 179403:'Direct atomic lvalue and atomic function result differ in value category. Acceptance claim depends on how qualification of the return value is interpreted.',
 207357:'A C23 fixed underlying enum specification is part of a type name in a generic association. C11 has no such syntax.',
 81472:'C23 permits the alignment specifier in a member specifier-qualifier list. This does not establish the same rule for C11.',
 69167:'C23 treats the two storage-class keyword spellings as synonyms. Extern and defining declarations must refer to the same thread-local object.'}
for n,(mode,expect,symptom,rule,family,mr,cover) in clang.items():
 x=issues[n];label=[l['name'] for l in x['labels']]
 rec=base('clang',n,x['html_url'],x['title'],x['state'],mode,rule,family,mr,cover)
 rec.update(report_date=x['created_at'],affected_versions=affected.get(n),diagnostic_defect_category='false_rejection',
   developer_confirmation_status='official_second_party_label' if 'confirmed' in label else 'UNKNOWN',
   confirmation_evidence={'kind':'official issue confirmed label','source':x['html_url']} if 'confirmed' in label else None,
   expected_diagnostic=dict(normal=expect,symptom_regex=symptom),reported_actual_diagnostic='Report describes erroneous rejection; source linked. Local classifier uses explicitly listed symptom pattern.',
   independent_semantic_evidence=prose.get(n),
   strict_c11_comparable=n in (39596,39491,39276,39272,49563,48742,179403),
   source_labels=label)
 if n in (39494,179403):
  rec['eligibility_reason']='atomic/qualified function return interpretation needs independent review and isolated version binding'
  rec['in_scope']=False
 raw=x['body']
 code=manual.get(n)
 if n not in manual:
  m=re.search(r'```(?:c|C|cpp|C\+\+)?\s*\r?\n([\s\S]*?)```',raw)
  if not m and n==92847:
   code='typedef int *t[1];\nrestrict t x;\n'
  elif n==92847:
   code='typedef int *t[1];\nrestrict t x;\n'
  elif m:code=m[1].replace('\r\n','\n')
 if code:trigger(rec,code,'official report source snippet; newline/layout transcription noted; no semantic transformation')
 if n in (39596,39491,39494):original=['-Wall','-Wextra','-std=c11','-pedantic-errors']
 elif n in (39272,39276):original=['-std=c11','-pedantic-errors','-w']
 elif n==60171:original=['-std=gnu11']
 elif n==48742:original=['-std=c17','-c']
 elif n==49563:original=['-c']
 elif n in (81472,92847):original=['-std='+mode,'-c']
 else:original=None
 rec['original_compiler_arguments']=original
 native=[a for a in (original or []) if a!='-c']
 if not any(a.startswith('-std=') for a in native):native.insert(0,'-std='+mode)
 rec['native_probe_arguments']=[*native,'-fsyntax-only']
 if n in picked_clang:observations(rec)
 records.append(rec)
for n,(test,mode,extra,expect,match,rule,family,mr,cover) in gcc.items():
 x=json.loads((TMP/f'gcc-{n}.json').read_text())['items'][0]
 patch=(TMP/f'patch-{n}.diff').read_text(); sha=x['sha']; patchfile=BASE/'fix_patches'/f'gcc-{n}.diff'
 patchfile.write_bytes((TMP/f'patch-{n}.diff').read_bytes())
 url=f'https://gcc.gnu.org/bugzilla/show_bug.cgi?id={n}'
 rec=base('gcc',n,url,x['commit']['message'].splitlines()[0],None,mode,rule,family,mr,cover)
 test_section=next(s for s in patch.split('diff --git ') if s.splitlines() and s.splitlines()[0].endswith('/'+test))
 code='\n'.join(l[1:] for l in test_section.splitlines() if l.startswith('+') and not l.startswith('+++'))+'\n'
 assert code.strip()
 trigger(rec,code,'exact added upstream GCC regression source, not asserted original issue attachment')
 reference=f'https://github.com/gcc-mirror/gcc/blob/{sha}/gcc/testsuite/gcc.dg/{test}'
 rec.update(fix_commit=sha,report_date=None,fix_date=x['commit']['author']['date'],
   confirmation_evidence={'kind':'merged upstream fix and regression','source':x['html_url']},
   developer_confirmation_status='upstream_fix_and_regression',root_cause_evidence_level='PATCH_STATIC',
   relevant_source_files=[l.split(' b/')[1] for l in patch.splitlines() if l.startswith('diff --git') and l.split(' b/')[1].startswith('gcc/c/')],
   regression_test_reference=reference,regression_test_commit=sha,fix_patch_reference=str(patchfile.relative_to(BASE)),
   root_cause_description=x['commit']['message'].splitlines()[0],
   source_references=[url,x['html_url'],reference],
   expected_diagnostic=dict(normal=expect,normal_regex=match if expect!='accept' else None,
     symptom_regex=match if expect=='accept' else "static declaration of .* follows non-static|ISO C forbids forward references" if expect=='diagnostic_difference' else None),
   diagnostic_defect_category='false_rejection' if expect=='accept' else 'missing_or_incomplete_error',
   independent_semantic_evidence='Applicable language or GNU implementation premise recorded before execution: '+rule,
   original_compiler_arguments=extra,native_probe_arguments=['-std='+mode,*extra,'-fsyntax-only'],
   current_release_has_fix=True,
   historical_version_binding_verified=False,strict_c11_comparable=False)
 if n in (111708,105149,107164):
  rec['extension_or_warning_boundary']='compiler policy or pedantic severity; keep outside default C11 error-only label eligibility'
 if n in picked_gcc:observations(rec)
 records.append(rec)
# Transparent bounded screen of additional official issues with documented exclusions.
excluded={241289:'code generation',232751:'pure crash',190227:'pure crash',189643:'pure crash',
 162322:'pure crash',154312:'pure crash',153916:'pure crash',109095:'pure crash',
 102798:'preprocessing output',72017:'warning only',57102:'warning enhancement',
 56800:'warning only',33210:'runtime behavior',188719:'official duplicate of 39494',
 53692:'declaration after case label is a later-standard feature; default extension mismatch',
 25764:'scope overlaps warning/reachability, no isolated error evidence',129631:'provided reproducer is C++',
 141659:'report allows extension; precise severity obligation unresolved',162694:'array type inference support/version qualification outside reproducible subset',
 95032:'attribute dropped; not an observed error diagnostic defect',70068:'C23 storage alias root grouped with 69167; standalone source not in issue body'}
for n,why in excluded.items():
 if n in issues:
  x=issues[n]
  log.append(dict(id=f'clang-{n}',url=x['html_url'],title=x['title'],disposition='SCREENED_OUT',reason=why))
for n,why in {117145:'primary report covers ICE; added goto regression is separable but original relation not verified',117245:'ICE lineage',100420:'patch test covers warning only',109409:'reported error already exists; ICE-only recovery repair',109412:'error already issued; ICE-only recovery repair',118112:'diagnostic UX enhancements without verified wrong primary attribution',116060:'type spelling fidelity; no independently wrong primary diagnosis demonstrated'}.items():
 log.append(dict(id=f'gcc-{n}',url=f'https://gcc.gnu.org/bugzilla/show_bug.cgi?id={n}',disposition='SCREENED_OUT',reason=why))
for r in records:
 log.append(dict(id=r['record_id'],url=r['official_bug_url'],disposition='IN_SCOPE' if r['in_scope'] else 'RETAINED_UNRESOLVED',reason=r['semantic_constraint_family']))
internal=read(ROOT/'evidence/stage3/historical_defect_index.json')['records']
write(BASE/'internal_edgm_inventory.json',[dict(historical_id=x['historical_id'],metadata=x['metadata_reference'],source=x['original_program'],
 source_present=Path(x['original_program']).is_file(),sha256=x['current_source_sha256'],official_report=x['bug_report_link'],
 developer_confirmation=x['developer_confirmation'],eligible=False,reason=x['classification_reason']) for x in internal])
write(BASE/'search_queries.json',dict(llvm_api=['label:c11 label:confirmed','label:c23 label:confirmed','label:c label:rejects-valid'],
 gcc='gcc/c/ChangeLog at releases/gcc-15.1.0, PR-specific GitHub commit searches and GCC CVS mailing list',
 selection='bounded purposive review of atomic/non-lvalue conversions, scopes, generic, alignment, linkage, VLA and diagnostic recovery'))
write(BASE/'source_inventory.json',dict(source_url=['https://api.github.com/search/issues','https://gcc.gnu.org/bugzilla/',
 'https://github.com/gcc-mirror/gcc/blob/releases/gcc-15.1.0/gcc/c/ChangeLog','https://gcc.gnu.org/pipermail/gcc-cvs/'],
 access_limit='LLVM timeline API quota exceeded; official list metadata and report source used. GCC tracker issue status not inferred from a commit.',
 screened=len(log),internal=len(internal)))
(BASE/'inclusion_exclusion_log.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in log))
frozen(BASE/'catalog_preexecution.json',records)
frozen(BASE/'reproduction_plan.json',dict(catalog_sha256=hashfile(BASE/'catalog_preexecution.json'),jobs=jobs,
 protocol='frozen before compilation; exact source bytes per stored artifact; historical native flags and current strict flags separate; triplicate only signature hits',
 toolchain_manifest_sha256=hashfile(BASE/'historical_toolchain_manifest.json')))
write(BASE/'research_plan.json',dict(scope='C error diagnostics only, exploratory scope; separate source version semantics; no learning',selected_cases=len(set(j['record_id'] for j in jobs)),catalog_count=len(records)))
print('records',len(records),'planned jobs',len(jobs),'screened',len(log))
