#!/usr/bin/env python3
"""Tests : couleurs et contrastes WCAG (design_color). Stdlib uniquement.

    python tests/test_design_color.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from design_color import (best_text_on, contrast, delta_e, min_gray_for,  # noqa: E402
                          parse_color, to_hex)


class TestDesignColor(unittest.TestCase):
    def test_contrast_extremes(self):
        self.assertEqual(contrast("#fff", "#000"), 21.0)

    def test_reference_values(self):
        self.assertAlmostEqual(contrast("#969696", "#000000"), 7.10, delta=0.02)
        self.assertAlmostEqual(contrast("#000000", "#ff5a1f"), 6.73, delta=0.02)
        self.assertLess(contrast("#ffffff", "#ff5a1f"), 3.2)

    def test_alpha_composited_on_surface(self):
        # Point d'attention 1 : l'alpha se compose sur la surface réelle.
        c = contrast("rgba(255,255,255,.38)", "#0b0b0b", surface="#0b0b0b")
        self.assertGreaterEqual(c, 3.4)
        self.assertLessEqual(c, 3.7)  # sans composition on obtiendrait 21

    def test_alpha_background_composited_on_surface(self):
        # Fond semi-transparent noir 50 % sur blanc = gris moyen (et non noir pur : 21).
        self.assertAlmostEqual(
            contrast("#ffffff", "rgba(0,0,0,.5)", surface="#ffffff"), 3.97, delta=0.01)

    def test_contrast_truncates_never_rounds_up(self):
        # Rapport réel 4,49995 : arrondi = 4,5 (faux positif), troncature = 4,49.
        self.assertLess(contrast("#6d6d6d", "#efefef"), 4.5)
        self.assertEqual(contrast("#6d6d6d", "#efefef"), 4.49)

    def test_min_gray(self):
        self.assertEqual(min_gray_for("#000000"), "#757575")
        self.assertEqual(min_gray_for("#ffffff"), "#767676")

    def test_best_text(self):
        self.assertEqual(best_text_on("#ff5a1f"), "#000000")

    def test_parse_forms(self):
        for s in ("#fff", "#ffffffff", "rgb(255 255 255 / 1)", "hsl(0 0% 100%)", "oklch(1 0 0)"):
            self.assertEqual(to_hex(parse_color(s)[:3]), "#ffffff")
        self.assertIsNone(parse_color("var(--x)"))

    def test_parse_more(self):
        self.assertEqual(parse_color("transparent")[3], 0.0)
        self.assertEqual(to_hex(parse_color("white")[:3]), "#ffffff")
        self.assertEqual(to_hex(parse_color("rgb(100%, 0%, 0%)")[:3]), "#ff0000")
        self.assertAlmostEqual(parse_color("#ffffff80")[3], 0.5, delta=0.01)
        self.assertEqual(to_hex(parse_color("hsla(120, 100%, 50%, .5)")[:3]), "#00ff00")
        self.assertIsNone(parse_color("#12"))

    def test_parse_chromatic(self):
        self.assertEqual(to_hex(parse_color("hsl(120 100% 50%)")[:3]), "#00ff00")
        red = parse_color("oklch(0.628 0.2577 29.23)")
        for got, want in zip(red[:3], (255, 0, 0)):
            self.assertAlmostEqual(got, want, delta=1.0)
        gray = parse_color("oklch(0.5 0 0)")
        self.assertAlmostEqual(gray[0], gray[1], delta=0.01)
        self.assertAlmostEqual(gray[1], gray[2], delta=0.01)
        self.assertTrue(80 < gray[0] < 120)

    def test_delta_e_close(self):
        self.assertLess(delta_e("#1a1a1a", "#1b1b1b"), 0.01)


if __name__ == "__main__":
    unittest.main()
