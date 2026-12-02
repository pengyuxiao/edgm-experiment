import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('evidence_bundle',Path(__file__).resolve().parents[1]/'tools/evidence_bundle.py')
bundle=importlib.util.module_from_spec(spec);spec.loader.exec_module(bundle)


class Stage7BArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.exp=self.root/'evidence/stage7b';self.exp.mkdir(parents=True)
        self.source=self.exp/'seeds/new/S.c';self.source.parent.mkdir(parents=True);self.source.write_bytes(b'int x;\n')
    def tearDown(self):self.tmp.cleanup()

    def test_byte_exact_check_and_restore_without_deleting_originals(self):
        manifest=bundle.pack(self.root,self.exp);self.assertTrue(self.source.exists());bundle.restore(self.root,manifest,True)
        self.source.unlink();bundle.restore(self.root,manifest,True);self.assertFalse(self.source.exists())
        bundle.restore(self.root,manifest);self.assertEqual(self.source.read_bytes(),b'int x;\n')

    def test_changed_existing_evidence_never_overwritten(self):
        manifest=bundle.pack(self.root,self.exp);self.source.write_bytes(b'user edit')
        with self.assertRaises(ValueError):bundle.restore(self.root,manifest)
        self.assertEqual(self.source.read_bytes(),b'user edit')

    def test_corrupted_archive_rejected_before_restore(self):
        manifest=bundle.pack(self.root,self.exp);archive=self.root/manifest['files'][0]['archive'];archive.write_bytes(archive.read_bytes()+b'x');self.source.unlink()
        with self.assertRaises(ValueError):bundle.restore(self.root,manifest)
        self.assertFalse(self.source.exists())

    def test_manifest_and_member_counts_are_bound(self):
        manifest=bundle.pack(self.root,self.exp);manifest['files'][0]['members']+=1
        with self.assertRaises(ValueError):bundle.restore(self.root,manifest)

    def test_path_traversal_absolute_and_symlink_escapes_rejected(self):
        for p in ('../outside','/tmp/x','evidence/../../x','other/a'):
            with self.assertRaises(ValueError):bundle.confined(self.root,p)
        (self.root/'evidence/link').symlink_to('/tmp')
        with self.assertRaises(ValueError):bundle.confined(self.root,'evidence/link/escape')

    def test_deterministic_packing(self):
        first=bundle.pack(self.root,self.exp);raw=(self.root/first['files'][0]['archive']).read_bytes()
        (self.exp/'archive_manifest.json').unlink()
        for p in (self.exp/'archives').iterdir():p.unlink()
        second=bundle.pack(self.root,self.exp)
        self.assertEqual(raw,(self.root/second['files'][0]['archive']).read_bytes())

    def test_segmented_transport_restores_without_unsplit_local_archive(self):
        original=bundle.pack(self.root,self.exp);manifest=bundle.segment(self.root,self.exp,segment_bytes=31)
        (self.root/original['files'][0]['archive']).unlink();self.source.unlink()
        bundle.restore(self.root,manifest);self.assertEqual(self.source.read_bytes(),b'int x;\n')
        self.assertTrue((self.exp/'archive_manifest_before_segments.json').exists())

    def test_corrupted_segment_rejected_before_any_original_restore(self):
        bundle.pack(self.root,self.exp);manifest=bundle.segment(self.root,self.exp,segment_bytes=31)
        segment=self.root/manifest['files'][0]['archive_segments'][0]['archive'];segment.write_bytes(b'forged');self.source.unlink()
        with self.assertRaises(ValueError):bundle.restore(self.root,manifest)
        self.assertFalse(self.source.exists())
