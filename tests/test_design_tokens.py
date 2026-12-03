#!/usr/bin/env python3
"""Tests : extraction des tokens implicites (design_tokens). Stdlib uniquement.

    python tests/test_design_tokens.py
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from design_tokens import cluster_colors, duration_ms, px_of, resolve_var, scan_styles, to_dtcg  # noqa: E402


class TestDesignTokens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        r = cls.root = Path(cls.tmp)
        (r / "tokens").mkdir()
        (r / "dist").mkdir()
        (r / "tokens" / "colors.css").write_text(
            ":root {\n  --gray-900:#1a1a1a;\n  --text: var(--gray-900);\n  --muted: var(--missing, #777);\n}\n",
            encoding="utf-8")
        with open(r / "app.css", "w", encoding="utf-8", newline="") as f:
            f.write("a { color:#1b1b1b; padding:12px; border-radius:.5rem;\r\n"
                    "  transition: opacity 180ms cubic-bezier(.2,.7,.2,1); }\r\n"
                    "p { color: var(--text); }\n@media (min-width: 768px) { p { font-size: 1rem; } }\n")
        (r / "Card.jsx").write_text('export const C = () => <div style={{color:"#ff0000"}} />;\n', encoding="utf-8")
        (r / "dist" / "x.css").write_text("a{color:#123456}", encoding="utf-8")
        (r / "_ds_bundle.js").write_text("var c='#abcdef';", encoding="utf-8")
        (r / "big.css").write_text(("a{color:#010203;}\n" * 200000)[:3 * 1024 * 1024], encoding="utf-8")
        (r / "bad.css").write_bytes(b"a{color:#0a0b0c}\xff\xfe\x80 b{padding:4px}")

    def test_counts_and_skips(self):
        s = scan_styles(self.root)
        vals = {c["value"] for c in s["colors"]}
        self.assertIn("#1b1b1b", vals)
        self.assertIn("#ff0000", vals)
        self.assertIn("#0a0b0c", vals)
        self.assertNotIn("#123456", vals)
        self.assertNotIn("#abcdef", vals)

    def test_sorted_by_count(self):
        counts = [c["count"] for c in scan_styles(self.root)["colors"]]
        self.assertEqual(counts, sorted(counts, reverse=True))

    def test_rem_to_px(self):
        s = scan_styles(self.root)
        self.assertIn(8, [r["value"] for r in s["radii_px"]])
        self.assertIn(16, [r["value"] for r in s["font_sizes_px"]])
        self.assertIn(768, [r["value"] for r in s["breakpoints_px"]])

    def test_var_chain_and_fallback(self):
        s = scan_styles(self.root)
        self.assertEqual(resolve_var("--text", s["vars_defined"]), "#1a1a1a")
        self.assertEqual(resolve_var("--muted", s["vars_defined"]), "#777")
        self.assertIn("--missing", s["undefined_vars"])

    def test_loop_is_none(self):
        self.assertIsNone(resolve_var("--a", {"--a": "var(--b)", "--b": "var(--a)"}))

    def test_cluster_merges_close(self):
        groups = cluster_colors([{"value": "#1a1a1a", "count": 5}, {"value": "#1b1b1b", "count": 1}])
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["canonical"], "#1a1a1a")
        self.assertEqual(groups[0]["count"], 6)
        far = cluster_colors([{"value": "#000000", "count": 1}, {"value": "#ffffff", "count": 1}])
        self.assertEqual(len(far), 2)

    def test_big_and_bad_files_do_not_crash(self):
        s = scan_styles(self.root)
        # tokens/colors.css, app.css, Card.jsx, big.css, bad.css (dist/ et _ds_bundle.js ignorés)
        self.assertEqual(s["files"], 5)
        self.assertEqual({x["value"]: x["count"] for x in s["spacing_px"]}, {12: 1, 4: 1})

    def test_durations_and_easings(self):
        s = scan_styles(self.root)
        self.assertIn(180, [d["value"] for d in s["durations_ms"]])
        self.assertIn("cubic-bezier(.2,.7,.2,1)", [e["value"] for e in s["easings"]])

    def test_locations_use_crlf_lines(self):
        s = scan_styles(self.root)
        self.assertIn("app.css:2", s["locations"]["180ms"])
        self.assertIn("tokens/colors.css:2", s["locations"]["#1a1a1a"])
        self.assertLessEqual(len(s["locations"]["#010203"]), 5)

    def test_coverage_and_hardcoded(self):
        small = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, small, ignore_errors=True)
        (small / "tokens").mkdir()
        (small / "tokens" / "c.css").write_text(":root{--ink:#111111}", encoding="utf-8")
        (small / "a.css").write_text("a{color:var(--ink)} b{color:var(--ink)} c{color:#ff0000} d{color:rgb(0,0,0)}",
                                     encoding="utf-8")
        s = scan_styles(small)
        self.assertEqual(s["token_refs"], 2)
        self.assertEqual(s["hardcoded"]["colors"], 2)
        self.assertEqual(s["coverage"]["colors"], 0.5)

    def test_css_spacing_counted_once(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "a.css").write_text("a{padding:12px; margin:0 auto; gap:8px 4px}", encoding="utf-8")
        s = scan_styles(d)
        self.assertEqual({x["value"]: x["count"] for x in s["spacing_px"]}, {12: 1, 0: 1, 8: 1, 4: 1})
        self.assertEqual(s["hardcoded"]["px"], 4)

    def test_js_style_objects_counted_once(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "a.jsx").write_text('const s = {padding: 12, margin: "8px", borderRadius: 4};', encoding="utf-8")
        s = scan_styles(d)
        self.assertEqual({x["value"]: x["count"] for x in s["spacing_px"]}, {12: 1, 8: 1})
        self.assertEqual([(x["value"], x["count"]) for x in s["radii_px"]], [(4, 1)])

    def test_var_fallback_is_a_ref_not_hardcoded(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "a.css").write_text("a{color:var(--x,#fff)}", encoding="utf-8")
        s = scan_styles(d)
        self.assertEqual(s["hardcoded"]["colors"], 0)
        self.assertEqual(s["token_refs"], 1)
        self.assertEqual(s["coverage"]["colors"], 1.0)

    def test_no_colors_means_full_coverage(self):
        empty = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        (empty / "a.css").write_text("a{padding:4px}", encoding="utf-8")
        self.assertEqual(scan_styles(empty)["coverage"]["colors"], 1.0)

    def test_dtcg_shape(self):
        d = to_dtcg(scan_styles(self.root))
        self.assertTrue(d["color"])
        self.assertTrue(all(t["$type"] == "color" for t in d["color"].values()))
        self.assertTrue(all(t["$type"] == "dimension" for t in d["dimension"].values()))

    def test_px_of_var_chain(self):
        defined = {"--a": "var(--b)", "--b": "1.5rem"}
        self.assertEqual(px_of("var(--a)", defined), 24)
        self.assertEqual(px_of("var(--absente, 10px)", {}), 10)
        self.assertEqual(px_of("12px !important", {}), 12)
        self.assertIsNone(px_of("auto", {}))
        self.assertIsNone(px_of("var(--absente)", {}))
        self.assertIsNone(px_of("var(--a)", {"--a": "var(--b)", "--b": "var(--a)"}))     # boucle

    def test_px_of_em_font_context(self):
        self.assertIsNone(px_of("0.8em", {}, font_context=True))
        self.assertEqual(px_of("0.5em", {}), 8)

    def test_duration_ms_var(self):
        self.assertEqual(duration_ms("var(--dur-fast)", {"--dur-fast": "800ms"}), 800)
        self.assertEqual(duration_ms(".3s", {}), 300)
        self.assertIsNone(duration_ms("ease", {}))

    def test_font_inherit_not_family(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "a.css").write_text("button{font-family:inherit}\ninput{font-family:initial}\n"
                                 "select{font-family:unset}\ntextarea{font-family:revert}\n"
                                 "p{font-family: var(--font)}\nh1{font-family:'Geist', sans-serif}\n",
                                 encoding="utf-8")
        fams = [f["value"] for f in scan_styles(d)["font_families"]]
        self.assertEqual(fams, ["Geist"])


if __name__ == "__main__":
    unittest.main()
