"""Predetermined static expectations, with no P1 compilation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from edgm_second.active_enrichment import apply_edits
from edgm_second.c11_type_queries import array_bounds, structural_equality
from edgm_second.mr05_edit_validation import QualifiedSource, replay
from edgm_second.native_array_analysis import ArrayQueries


class EditValidationTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory=Path(temp.name)
        self.source=self.directory/'S.c'
        self.p1=self.directory/'P1.c'

    def fixture(self, text, name='a'):
        self.source.write_text(text)
        q=QualifiedSource(self.source,self.directory)
        i=next(i for i,d in q.graph['declarations'].items()
               if d['name']==name and d['identity']['kind']=='VAR_DECL')
        return q,i

    def test_identity_and_multiuse_anchors(self):
        q,i=self.fixture('static const int a[2][3]; int f(void){return 1[a][2]+a[0][1];}'
                         'int g(void){int a[2][3]={{0}};return a[0][0];}')
        w,p1=q.witness(i,0,self.p1)
        self.assertIn(b'const int a[6]',p1)
        self.assertIn(b'int a[2][3]={{0}}',p1)
        self.assertEqual(w['root']['target_count'],2)
        self.assertEqual({a['anchors'][0]['source_text'] for a in w['targets']},{'1[a][2]','a[0][1]'})
        self.assertTrue(all(p1[t['anchors'][0]['offset']:][:1]==b'[' for t in w['targets']))
        self.assertEqual(w['proof']['hypothetical']['levels'][-1]['const'],True)

    def test_merge_preserves_written_scalar_typedef_and_values(self):
        q,i=self.fixture('typedef const int Elem; static Elem a[2][2][2]='
                         '{{{1,2},{3,4}},{{5,6},{7,8}}}; int f(void){return a[0][0][0];}')
        w,p1=q.witness(i,0,self.p1)
        self.assertIn(b'Elem a[4][2]={{1,2},{3,4},{5,6},{7,8}}',p1)
        self.assertEqual([b['value'] for b in array_bounds(w['proof']['hypothetical'])],[4,2])

    def test_qualified_controls_match_the_declared_type_rule(self):
        q,i=self.fixture('static int a[2][3]; int f(void){return a[1][1];}')
        w,_=q.witness(i,0,self.p1)
        for name, expected in [('equivalent_bound',[2,3]),('larger_outer_bound',[3,3])]:
            content,_=apply_edits(q.data,[w['controls'][name]['edit']])
            path=self.directory/(name+'.c')
            path.write_bytes(content)
            parsed=ArrayQueries(path,self.directory).graph
            self.assertEqual(parsed['status'],'OK')
            actual=next(d['type'] for d in parsed['declarations'].values() if d['name']=='a')
            self.assertEqual([b['value'] for b in array_bounds(actual)],expected)
            old=dict(w['proof']['before'],translation_unit=None)
            self.assertEqual(structural_equality(old,actual).status,
                             'EQUAL' if name=='equivalent_bound' else 'DIFFERENT')

    def test_proved_local_does_not_admit_array_typedef_or_partial_initializer(self):
        for src,reason in [
            ('typedef int Row[3]; static Row a[2]; int f(void){return a[0][1];}',
             'NONLITERAL_OR_TYPEDEF_ARRAY_BOUND'),
            ('static int a[2][3]={{7}}; int f(void){return a[0][1];}',
             'PARTIAL_OR_UNBRACED_INITIALIZER'),
        ]:
            with self.subTest(reason=reason):
                q,i=self.fixture(src)
                self.assertEqual(q.static.mode_a(i)['status'],'PROVED_LOCAL')
                with self.assertRaisesRegex(ValueError,reason):
                    q.witness(i,0,self.p1)

    def test_unsupported_uses_and_shared_declarators_are_rejected(self):
        for src,reason in [
            ('static int a[2][3]; int f(void){int (*p)[3]=a; return p[0][0];}',
             'PARTIAL_OR_INDIRECT_USE'),
            ('int f(void){int a[2][3], b[1]; return a[0][0]+b[0];}',
             'SHARED_OR_NONBLOCK_DECLARATOR'),
            ('int a[2][3]; int f(void){return a[0][0];}', 'UNSUPPORTED_OBJECT_STORAGE_OR_LINKAGE'),
            ('#define W 3\nstatic int a[2][W]; int f(void){return a[1][1];}', 'MACRO_USE_OR_DECLARATION'),
            ('static int *a[2][3]; int f(void){return a[0][0][0];}', 'LEGACY_ARRAY_SHAPE_RESTRICTION'),
        ]:
            with self.subTest(reason=reason):
                q,i=self.fixture(src)
                with self.assertRaisesRegex(ValueError,reason):
                    q.witness(i,0,self.p1)

    def test_replay_runs_without_compiler_or_p1_and_rejects_changes(self):
        with patch('subprocess.Popen',side_effect=AssertionError('compiler forbidden')):
            q,i=self.fixture('static int a[2][3]; int f(void){return a[0][1];}')
            w,data=q.witness(i,0,self.p1)
            self.assertFalse(self.p1.exists())
            self.assertTrue(replay(self.source,self.directory,w,self.p1,data))
            self.assertFalse(replay(self.source,self.directory,w,self.p1,data+b' '))
            self.assertFalse(replay(self.source,self.directory,dict(w,root={}),self.p1,data))
            self.source.write_bytes(q.data+b'\n')
            self.assertFalse(replay(self.source,self.directory,w,self.p1,data))
