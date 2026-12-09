"""Synthetic import tests. These labels are never written into the real holdout."""
import csv
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgm_second.source_edit import digest


class ReviewImportTests(unittest.TestCase):
    def setUp(self):
        module = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/stage13_holdout.py'))
        self.score = module['score_reviews']
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.out = Path(directory.name)
        self.score.__globals__['OUT'] = self.out
        self.sheet = ['id','source_sha256','label','rationale','reviewer']
        self.write('blind_review.csv', ['H01','sha','','',''])
        reference = self.out/'blind_review.csv'
        self.manifest = dict(review_ids=['H01'],blind_sheet={'sha256':digest(reference.read_bytes())})
        self.results = dict(rows=[dict(id='H01',proposed_content_label='UNKNOWN')])

    def write(self, filename, row):
        path = self.out/filename
        with path.open('w',encoding='utf-8',newline='') as f:
            writer=csv.writer(f)
            writer.writerow(self.sheet)
            writer.writerow(row)
        return path

    def test_unreviewed_has_no_accuracy(self):
        report=self.score(self.out/'blind_review.csv',self.results,manifest=self.manifest)
        self.assertIsNone(report['accuracy'])
        self.assertEqual(report['pending'],1)

    def test_signed_synthetic_label_scores_and_immutable_fields_are_checked(self):
        accepted=self.write('signed.csv',['H01','sha','UNKNOWN','rule evidence','synthetic'])
        self.assertEqual(self.score(accepted,self.results,manifest=self.manifest)['accuracy'],1)
        tampered=self.write('changed.csv',['H01','different','UNKNOWN','rule evidence','synthetic'])
        with self.assertRaisesRegex(ValueError,'Frozen review row'):
            self.score(tampered,self.results,manifest=self.manifest)

    def test_missing_reviewer_is_rejected(self):
        path=self.write('unsigned.csv',['H01','sha','CORRECT','rule evidence',''])
        with self.assertRaisesRegex(ValueError,'reviewer'):
            self.score(path,self.results,manifest=self.manifest)
