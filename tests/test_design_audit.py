#!/usr/bin/env python3
"""Tests : commande design (audit, tokens, build, seed). Stdlib uniquement.

    python tests/test_design_audit.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
AUDIT = SKILL / "scripts" / "design_audit.py"
PRESET_B = SKILL / "templates" / "design" / "presets" / "famille-b.tokens.json"


def run(args):
    return subprocess.run([sys.executable, "-I", str(AUDIT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


class TestDesignAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        cls.broken, cls.export = cls.tmp / "broken", cls.tmp / "export"
        write(cls.broken / "index.html",
              '<!doctype html>\n<html>\n<head><meta name="viewport" content="width=device-width, user-scalable=no">'
              '</head>\n<body>\n<img src=a.png>\n<div onClick="go()">Aller</div>\n</body>\n</html>\n')
        write(cls.broken / "style.css", "a { color: #777; background: #888; outline: none; }\n")
        write(cls.export / "index.html", "<html lang=fr><body><p>x</p></body></html>\n")

    def test_audit_writes_report_and_counts(self):
        r = run(["audit", self.broken, "--json"])
        data = json.loads(r.stdout)
        self.assertGreater(data["counts"]["❌"], 0)
        self.assertIn("findings", data)
        self.assertIn("scan", data)
        report = self.broken / "docs/design/audit.md"
        self.assertTrue(report.is_file())
        text = report.read_text(encoding="utf-8")
        self.assertIn("**Bilan :", text)
        self.assertIn("❌ Bloquant pour la livraison", text)
        self.assertIn("Tokens mesurés", text)

    def test_strict_exit_code(self):
        self.assertEqual(run(["audit", self.broken, "--strict"]).returncode, 1)

    def test_refuses_raw_export(self):
        (self.export / "_ds_manifest.json").write_text("{}")
        r = run(["audit", self.export])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.export / "docs").exists())
        self.assertIn("export de design détecté", r.stderr)

    def test_out_is_honoured(self):
        out = self.tmp / "ailleurs" / "rapport.md"
        run(["audit", self.broken, "--out", out])
        self.assertTrue(out.is_file())

    def test_seed_each_family_then_audit_has_no_blocker(self):
        for f in "abcd":
            out = self.tmp / f"seed-{f}"
            r = run(["seed", "--famille", f, "--name", "Démo", "--out", out])
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(run(["audit", out, "--tokens", out / "design-system/tokens.json", "--json"]).stdout)
            self.assertEqual(data["counts"]["❌"], 0, f)
            design = (out / "DESIGN.md").read_text(encoding="utf-8")
            self.assertIn("GRAINE", design)
            self.assertNotIn("{{", design)
            self.assertNotIn("{{", (out / "docs/design/brand.md").read_text(encoding="utf-8"))
            self.assertIn("Matrice de contrastes", (out / "docs/design/audit.md").read_text(encoding="utf-8"))

    def test_seed_layout(self):
        out = self.tmp / "seed-layout"
        run(["seed", "--famille", "b", "--name", "Démo", "--out", out])
        ds = out / "design-system"
        tokens = json.loads((ds / "tokens.json").read_text(encoding="utf-8"))
        self.assertEqual(tokens["$extensions"]["kosmos"]["name"], "Démo")
        for n in ("colors", "typography", "spacing", "effects", "motion", "breakpoints", "base"):
            self.assertTrue((ds / "tokens" / f"{n}.css").is_file(), n)
        order = [l for l in (ds / "styles.css").read_text(encoding="utf-8").splitlines() if l.startswith("@import")]
        self.assertEqual(len(order), 7)
        self.assertIn("colors.css", order[0])
        self.assertIn("base.css", order[-1])
        self.assertIn("--color-surface-page", (ds / "tokens/colors.css").read_text(encoding="utf-8"))
        self.assertIn("--gray-1000", (ds / "tokens/colors.css").read_text(encoding="utf-8"))
        self.assertIn("--space-4", (ds / "tokens/spacing.css").read_text(encoding="utf-8"))
        self.assertIn("prefers-reduced-motion", (ds / "tokens/motion.css").read_text(encoding="utf-8"))
        base = (ds / "tokens/base.css").read_text(encoding="utf-8")
        self.assertIn("tabular-nums", base)
        self.assertIn(":focus-visible", base)
        for css in (ds / "tokens").glob("*.css"):
            self.assertEqual(css.read_text(encoding="utf-8").count("{"),
                             css.read_text(encoding="utf-8").count("}"), css.name)

    def test_seed_refuses_non_empty(self):
        out = self.tmp / "occupe"
        write(out / "x.txt", "x")
        self.assertEqual(run(["seed", "--famille", "a", "--name", "X", "--out", out]).returncode, 2)

    def test_build_targets(self):
        out = self.tmp / "built"
        r = run(["build", PRESET_B, "--out", out])
        self.assertEqual(r.returncode, 0, r.stderr)
        for n in ("tokens.css", "theme.css", "Theme.swift", "Theme.kt"):
            self.assertTrue((out / n).is_file(), n)
        self.assertIn("Color(0xFF", (out / "Theme.kt").read_text(encoding="utf-8"))
        only = self.tmp / "built-css"
        run(["build", PRESET_B, "--out", only, "--targets", "css"])
        self.assertTrue((only / "tokens.css").is_file())
        self.assertFalse((only / "Theme.kt").exists())

    def test_build_refuses_invalid_tokens(self):
        bad = self.tmp / "bad.json"
        write(bad, '{"a": 1}')
        self.assertEqual(run(["build", bad, "--out", self.tmp / "nope"]).returncode, 2)

    def test_tokens_extracts_dtcg(self):
        proj = self.tmp / "proj"
        write(proj / "a.css", "a{color:#112233;background:#112234;border-color:#ff0000}\n")
        r = run(["tokens", proj])
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads((proj / "docs/design/tokens-extraits.json").read_text(encoding="utf-8"))
        self.assertIn("color", data)
        self.assertIn("couleur", r.stdout)

    def test_memory_line(self):
        proj = self.tmp / "mem"
        write(proj / "a.css", "a{color:#112233}\n")
        mem = proj / ".agents" / "memory" / "MEMORY.md"
        write(mem, "# Mémoire\n\n- Autre ligne\n")
        run(["audit", proj])
        run(["audit", proj])
        text = mem.read_text(encoding="utf-8")
        self.assertEqual(text.count("Design audité le"), 1)
        self.assertIn("voir docs/design/audit.md", text)

    def test_cli_relays(self):
        r = subprocess.run(["node", str(SKILL / "bin/cli.js"), "design", "--help"], capture_output=True,
                           text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        for word in ("audit", "tokens", "build", "seed"):
            self.assertIn(word, r.stdout)


if __name__ == "__main__":
    unittest.main()
