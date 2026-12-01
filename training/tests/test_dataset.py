import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_dataset import prepare, read_boxes


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.classes = self.root / 'classes.json'
        self.classes.write_text(json.dumps(['damage']))
        self.rows = []
        for n, split in enumerate(['train', 'val', 'test']):
            Image.new('RGB', (60, 60), (20*n, 100, 50)).save(self.root / f'{n}.png')
            (self.root / f'{n}.txt').write_text('0 0.5 0.5 0.2 0.2\n')
            self.rows.append(dict(image=f'{n}.png', label=f'{n}.txt', truck_id=f'T{n}', part_ids=f'P{n}', damage_event_ids=f'E{n}', split=split, label_status='confirmed'))
        self.manifest = self.root / 'manifest.csv'

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self):
        with self.manifest.open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(self.rows[0]))
            w.writeheader(); w.writerows(self.rows)

    def test_prepare_preserves_labels_and_writes_audit(self):
        self.write_manifest()
        dest = self.root / 'prepared'
        summary = prepare(self.manifest, self.classes, dest)
        self.assertEqual(summary['test']['objects']['damage'], 1)
        self.assertEqual(len(list((dest / 'labels').rglob('*.txt'))), 3)
        self.assertTrue((dest / 'dataset.yaml').is_file())
        audit = json.loads((dest / 'audit.json').read_text())
        self.assertEqual(len(audit['images']), 3)
        with self.assertRaisesRegex(ValueError, 'Output exists'):
            prepare(self.manifest, self.classes, dest)

    def test_rejects_related_trucks_and_events_across_splits(self):
        for key in ['truck_id', 'part_ids', 'damage_event_ids']:
            with self.subTest(key=key):
                original = self.rows[1][key]
                self.rows[1][key] = self.rows[0][key]
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, 'Split leakage'):
                    prepare(self.manifest, self.classes)
                self.rows[1][key] = original

    def test_rejects_duplicate_pixels_and_bad_boxes(self):
        Image.open(self.root / '0.png').save(self.root / '1.png')
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'Duplicate decoded image'):
            prepare(self.manifest, self.classes)
        for label in ['0 .99 .5 .4 .2', '3 .5 .5 .2 .2', '0 nan .5 .2 .2', '0 .5 .5 0 .1']:
            (self.root / 'bad.txt').write_text(label)
            with self.assertRaises(ValueError):
                read_boxes(self.root / 'bad.txt', 1)

    def test_requires_confirmed_labels_and_explicit_negative_files(self):
        self.rows[0]['label_status'] = 'uncertain'
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'confirmed'):
            prepare(self.manifest, self.classes)
        self.rows[0]['label_status'] = 'confirmed'
        self.rows[0]['label'] = ''
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'label file'):
            prepare(self.manifest, self.classes)


if __name__ == '__main__':
    unittest.main()
