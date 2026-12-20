"""Layer boundaries, source restoration and invariants for one public example."""
import gzip
import json
import unittest

from reproduce import DOCS, reproduce, restore_strokes


class LayeredReplay(unittest.TestCase):
    def test_100_strokes(self):
        result = reproduce('tree', '100')
        self.assertEqual(result['draws'], 100)
        self.assertEqual(result['mass'], 25)
        self.assertEqual([p['drawEnd'] for p in result['layers']], [45, 81, 100])
        self.assertEqual([p['id'] for p in result['layers']], ['outline','tone','detail'])
        self.assertEqual(len(set((g['cluster'], g['layer']) for g in result['groups'])), result['visits'])

    def test_invalid_source_mapping(self):
        path = DOCS/'results-v12.5/tree/3d/ink-100.bin'
        with gzip.open(path, 'rt', encoding='utf8') as f:
            doc = json.load(f)
        doc['events'][1]['sourceIndex'] = doc['events'][0]['sourceIndex']
        with self.assertRaises(ValueError):
            restore_strokes(doc)
