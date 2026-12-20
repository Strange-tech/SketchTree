"""Offline regression tests for photo-specific light and projected shadows."""
import hashlib
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from pipeline.engine import vision_reader as vision


INPUT = Path(__file__).resolve().parents[2] / 'docs' / 'input'


class LightingProfiles(unittest.TestCase):
    @patch.object(vision.subprocess, 'run', side_effect=AssertionError('Network not allowed'))
    def test_gallery_cache(self, run):
        photos = [p for p in INPUT.iterdir() if p.suffix.lower() in ('.jpeg', '.jpg')]
        self.assertEqual(len(photos), 15)
        for photo in photos:
            with self.subTest(photo=photo.name):
                record = vision.read_profile(photo)
                self.assertEqual(record['sha256'], hashlib.sha256(photo.read_bytes()).hexdigest())
                self.assertEqual(np.shape(record['grid']), (4, 5))
        run.assert_not_called()

    @patch.object(vision.subprocess, 'run', side_effect=AssertionError('Invalid cache must fail'))
    def test_reject_invalid_profiles(self, run):
        photo = INPUT / 'tree.jpg'
        record = vision.read_profile(photo)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'profile.json'
            for key, value in [('sha256', 'bad'), ('grid', [[0.5] * 5] * 3),
                               ('grid', [[1.1] * 5] * 4), ('confidence', -0.1),
                               ('direction', [0, 0]), ('backlit', 1)]:
                with self.subTest(field=key):
                    path.write_text(json.dumps({**record, key: value}), encoding='utf8')
                    with self.assertRaises(ValueError):
                        vision.read_profile(photo, path)
        run.assert_not_called()

    @patch.object(vision.subprocess, 'run')
    def test_changed_bytes_trigger_new_inference(self, run):
        # Same filename as a cached gallery image, entirely different contents.
        with TemporaryDirectory() as folder:
            photo = Path(folder) / 'tree.jpg'
            Image.new('RGB', (20, 20), 'green').save(photo)

            def fake_codex(cmd, **options):
                self.assertFalse(options['shell'])
                self.assertEqual(cmd[cmd.index('--sandbox') + 1], 'read-only')
                self.assertEqual(Path(cmd[cmd.index('--image') + 1]).read_bytes(), photo.read_bytes())
                response = dict(direction=[1, 0], contrast=.5, confidence=.8, backlit=False,
                                grid=[[.9, .7, .5, .3, .1]] * 4, observation='Light from the right.')
                out = Path(cmd[cmd.index('--output-last-message') + 1])
                out.write_text(json.dumps(response), encoding='utf8')
                return SimpleNamespace(returncode=0)

            run.side_effect = fake_codex
            record = vision.read_profile(photo)
            run.assert_called_once()
            self.assertEqual(record['sha256'], hashlib.sha256(photo.read_bytes()).hexdigest())
            self.assertEqual(record['direction'], [1, 0])


@unittest.skipUnless(importlib.util.find_spec('cv2'), 'Photo registration requires OpenCV')
class MirroredLighting(unittest.TestCase):
    def test_reflecting_photo_and_scene_reflects_shading(self):
        from pipeline.engine import photo_light

        h, w = photo_light.H, photo_light.W
        ids = np.zeros((h, w), np.uint16)
        ids[80:420, 70:470] = 501
        ids[160:200, 140:175] = 0  # asymmetric opening in the foliage
        ids[420:600, 259:281] = 1  # trunk
        image = np.where(ids, np.linspace(35, 240, w), 255).astype('uint8')
        nx = np.broadcast_to(.6 * np.sin(np.arange(w) / 6), ids.shape).astype('f')

        def render(folder, flip):
            def orient(a):
                return np.fliplr(a) if flip else a

            def high(a):
                return a.repeat(2, axis=0).repeat(2, axis=1)

            photo, mask = Path(folder) / 'photo.png', Path(folder) / 'mask.png'
            Image.fromarray(orient(image)).save(photo)
            Image.fromarray(orient(ids > 0)).save(mask)
            sign = -1 if flip else 1
            grid = np.tile([.9, .7, .5, .3, .1], (4, 1))
            profile = dict(direction=[.8 * sign, -.6], grid=orient(grid).tolist(),
                           confidence=.9, contrast=.8, backlit=False, observation='Synthetic',
                           sha256=hashlib.sha256(photo.read_bytes()).hexdigest())
            plate = SimpleNamespace(oid=high(orient(ids)), wood=orient(ids == 1).astype('f'),
                                    mat=np.eye(4), scale=1.)
            normal = high(sign * orient(nx))
            raw = {'Normal.X': normal, 'Normal.Y': np.zeros_like(normal),
                   'Normal.Z': np.sqrt(1 - normal**2), 'Combined.A': (plate.oid > 0).astype('f')}
            field = SimpleNamespace()
            photo_light.apply(field, plate, raw,
                              dict(photo=photo, mask=mask, fit=None, profile=profile))
            return field

        with TemporaryDirectory() as folder:
            original, mirrored = render(folder, False), render(folder, True)
        # A flat field could pass a reflection check, so verify a marked slope.
        self.assertGreater(original.value[240:300, 100:180].mean(),
                           original.value[240:300, 360:440].mean() + .3)
        self.assertGreater(original.projected_sun[0], 0)
        np.testing.assert_allclose(mirrored.projected_sun, original.projected_sun * [-1, 1])
        for key in ('global_dark', 'local', 'fine', 'value', 'wood_dark', 'high'):
            with self.subTest(field=key):
                np.testing.assert_allclose(getattr(mirrored, key),
                                           np.fliplr(getattr(original, key)), atol=1e-4)


if __name__ == '__main__':
    unittest.main()
