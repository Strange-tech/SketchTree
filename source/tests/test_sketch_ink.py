"""Pressure ribbon geometry, antialiasing, draft round trips and XML safety."""
from pathlib import Path
import tempfile
import unittest

from pipeline.engine.sketch_ink import contour, rasterize, read_draft, write_svg


class PressureInk(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name, "练习.svg")
        self.line = contour([[0, 1, 2], [4, 1, 2]])

    def test_pressure(self):
        self.assertEqual(self.line, "M0 2L4 2L4 0L0 0Z")
        self.assertEqual(contour([(0, 2, 0), (3, 2, 2), (6, 2, 0)]),
                         "M0 2Q3 3 6 2L6 2Q3 1 0 2Z")
        for bad in [[(0, 0, 0)], [(1, 1, -1), (1, 3, 0)]]:
            with self.assertRaises(ValueError):
                contour(bad)

    def test_composite(self):
        s = {"d": self.line, "a": .5}
        image = rasterize([s, s], [-1, -1, 6, 4], scale=1)
        self.assertEqual(image.mode, "L")
        self.assertEqual(image.size, (6, 4))
        self.assertEqual(image.getpixel((0, 0)), 255)
        self.assertEqual(image.getpixel((2, 2)), 64)
        image = rasterize([{"d": contour([[0, .5, .5], [3, .5, .5]]), "a": 1}],
                          [0, 0, 3, 2], scale=1)
        self.assertEqual(image.getpixel((1, 0)), 128)
        self.assertEqual(image.getpixel((1, 1)), 255)

    def test_roundtrip(self):
        self.path.write_text('<svg viewBox="-1 -1 8 8">' +
                             f'<path opacity="0.45" d="{self.line}"/>'*60 + '</svg>', encoding="utf8")
        box, strokes = read_draft(self.path)
        self.assertEqual([s["stage"] for s in strokes], [1]*10+[2]*20+[3]*16+[4]*14)
        strokes.append(dict(stage=6, d=contour([[0, 1, 1], [2, 2, 2], [4, 3, 0]]), a=.3))
        write_svg(self.path, strokes, box, "草图 <safe> & *")
        self.assertEqual(read_draft(self.path), (box, strokes))
        self.assertLess(rasterize(strokes, box).getextrema()[0], 100)

    def test_unsafe_markup(self):
        safe = f'<path d="{self.line}"/>'
        for child in ('<image/>', '<foreignObject/>', '<script/>', '<g/>',
                      '<path fill="red"/>', '<path transform="scale(2)"/>',
                      '<path style="fill:red"/>', '<path onclick="go()"/>',
                      '<path d="M1 2Q3 4 5 6Z"/>', '<path d="M1 1L2 2Z"/>',
                      '<path d="M1 2L2 3L3 4L4 5Z" opacity="nan"/>',
                      '<!DOCTYPE svg>', '<?xml-stylesheet href="external"?>'):
            with self.subTest(child=child):
                self.path.write_text(f'<svg viewBox="0 0 8 8">{safe}{child}</svg>', encoding="utf8")
                with self.assertRaises(ValueError):
                    read_draft(self.path)


if __name__ == "__main__":
    unittest.main()
