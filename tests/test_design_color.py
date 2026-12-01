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
        self.assertGreaterEqual(
            contrast("rgba(255,255,255,.38)", "#0b0b0b", surface="#0b0b0b"), 3.4)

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

    def test_delta_e_close(self):
        self.assertLess(delta_e("#1a1a1a", "#1b1b1b"), 0.01)


if __name__ == "__main__":
    unittest.main()
