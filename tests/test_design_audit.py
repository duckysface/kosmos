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
sys.path.insert(0, str(SKILL / "scripts"))

from design_audit import score  # noqa: E402
from design_dtcg import load  # noqa: E402

GREYS = ["#777", "#7a7a7a", "#808080", "#858585", "#888", "#8c8c8c", "#909090", "#959595"]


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
        write(cls.tmp / "qa-broken" / "app.css", "".join(
            ".t%d { color: %s; background: #999999; transition: all 0.9s; border-radius: 5px; }\n" % (i, g)
            for i, g in enumerate(GREYS)) + "input { outline: none; font-size: 14px; }\n")
        write(cls.tmp / "qa-broken" / "index.html", "<html lang=fr><body><button>ok</button></body></html>\n")
        cls.qa_broken = cls.tmp / "qa-broken"
        cls.seed_a = cls.tmp / "qa-seed-a"
        run(["seed", "--famille", "a", "--name", "Démo", "--out", cls.seed_a])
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

    def _seed(self, f):
        out = self.tmp / f"seed2-{f}"
        if not out.exists():
            r = run(["seed", "--famille", f, "--name", "Démo Été", "--out", out])
            self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def test_seed_focus_property_matches_ring_type(self):      # C1
        for f in "abcd":
            out = self._seed(f)
            ring = load(out / "design-system/tokens.json")["role"]["focus"]["ring"]["$type"]
            base = (out / "design-system/tokens/base.css").read_text(encoding="utf-8")
            if ring == "shadow":
                self.assertIn("box-shadow: var(--focus-ring);", base, f)
                self.assertIn("outline: 2px solid transparent;", base, f)
                self.assertNotIn("outline: var(--focus-ring)", base, f)
            else:
                self.assertEqual(ring, "border", f)
                self.assertIn("outline: var(--focus-ring);", base, f)
                self.assertNotIn("box-shadow: var(--focus-ring)", base, f)
            write(out / "index.html", '<html lang="fr"><body><button>Ok</button></body></html>\n')
            rules = {x["rule"] for x in json.loads(run(["audit", out, "--out", self.tmp / f"focus-{f}.md",
                                                         "--json"]).stdout)["findings"]}
            self.assertNotIn("G03-FOCUS", rules, f)

    def test_seed_fields_and_targets(self):                     # D1
        for f in "abcd":
            base = (self._seed(f) / "design-system/tokens/base.css").read_text(encoding="utf-8")
            self.assertRegex(base, r"input, select, textarea \{[^}]*font-size: 16px;")
            self.assertRegex(base, r"min-height: 40px;")
            self.assertRegex(base, r"@media \(max-width: \d+px\) \{[^@]*min-height: 44px;")
        self.assertEqual(score(self._seed("a"))["criteres"]["A5"]["points"], 4)

    def test_seed_durations_consistent(self):                   # I3
        import re
        for f in "abcd":
            out = self._seed(f)
            tokens = load(out / "design-system/tokens.json")
            durs = {tokens["motion"]["dur-%d" % i]["$value"].replace("ms", "") for i in range(1, 5)}
            design = (out / "DESIGN.md").read_text(encoding="utf-8")
            sect = design.split("## 7.")[1].split("## 8.")[0]
            said = set(re.findall(r"\d+", re.search(r"--dur-4` : ([^)]*)\)", sect).group(1)))
            self.assertTrue(said, f)
            self.assertLessEqual(said, durs, f)
            self.assertEqual(said, durs, f)
            self.assertNotIn("100 à 320 ms", design)
            self.assertIn("> 500 ms pour un état", design)
            self.assertIn("révélations ≤ 900 ms", design)
            for i in range(1, 5):
                v = int(tokens["motion"]["dur-%d" % i]["$value"].replace("ms", ""))
                self.assertLessEqual(v, 900, f)
                if i <= 2:
                    self.assertGreaterEqual(v, 120, f)

    def test_seed_design_yaml_has_valid_aliases(self):          # D3
        import re
        from design_dtcg import _leaf
        for f in "abcd":
            out = self._seed(f)
            tokens = load(out / "design-system/tokens.json")
            front = (out / "DESIGN.md").read_text(encoding="utf-8").split("---")[1]
            for group in ("{type.size}", "{type.weight}", "{space}", "{radius}"):
                self.assertNotIn(group, front, f)
            for ref in re.findall(r"\{([a-z][\w-]*(?:\.[\w-]+)+)\}", front):
                self.assertIsNotNone(_leaf(tokens, ref), (f, ref))
            self.assertIn('"11px"', front)

    def test_seed_namespace(self):                              # I9
        from design_package import build_manifest
        out = self._seed("b")
        tokens = load(out / "design-system/tokens.json")
        self.assertEqual(tokens["$extensions"]["kosmos"]["namespace"], "demo-ete")
        self.assertEqual(build_manifest(out / "design-system", tokens)["namespace"], "demo-ete")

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

    def test_qa_seed_scores_high_on_auto_part(self):
        s = score(self.seed_a, load(self.seed_a / "design-system/tokens.json"))
        self.assertEqual(s["criteres"]["A1"]["points"], 10)
        self.assertEqual(s["criteres"]["A3"]["points"], 4)
        self.assertEqual(set(s["a_noter"]), {"E3", "E6", "E8", "A4"})
        for cid in s["a_noter"]:
            self.assertFalse(s["criteres"][cid]["auto"])
            self.assertIsNone(s["criteres"][cid]["points"])
        self.assertEqual(s["criteres"]["A5"]["points"], 4)  # champs 16 px et cibles 40 px dans base.css
        self.assertEqual(s["a11y_auto"], sum(s["criteres"][c]["points"] for c in ("A1", "A2", "A3", "A5")))
        self.assertGreater(s["esthetique_auto"], 20)
        for c in s["criteres"].values():
            self.assertTrue(c["justification"])
            if c["auto"]:
                self.assertLessEqual(c["points"], c["max"])
        self.assertEqual(sum(c["max"] for c in s["criteres"].values()), 100)

    def test_qa_seed_tokens_found_without_argument(self):
        self.assertEqual(score(self.seed_a, None)["criteres"]["A1"]["points"], 10)

    def test_qa_broken_scores_low(self):
        s = score(self.qa_broken, None)
        self.assertLess(s["a11y_auto"], 10)
        self.assertEqual(s["criteres"]["A3"]["points"], 0)
        self.assertEqual(s["criteres"]["A2"]["points"], 3)  # aucune bordure de champ mesurée en échec
        self.assertEqual(s["criteres"]["A1"]["points"], 2)  # 8 rôles en échec, -1 chacun
        self.assertEqual(s["criteres"]["A5"]["points"], 0)  # pas de breakpoint, champ à 14 px
        self.assertIn("(heuristique)", s["criteres"]["E1"]["justification"])

    def test_qa_a5_targets_measured(self):
        ok = self.tmp / "qa-a5-ok"
        write(ok / "a.css", "input { font-size: 16px; } .btn { min-height: 44px; }\n")
        self.assertEqual(score(ok, None)["criteres"]["A5"]["points"], 2)
        small = self.tmp / "qa-a5-small"
        write(small / "a.css", "button { height: 32px; }\n")
        self.assertEqual(score(small, None)["criteres"]["A5"]["points"], 0)
        none = self.tmp / "qa-a5-none"
        write(none / "a.css", "p { margin: 0; }\n")
        a5 = score(none, None)["criteres"]["A5"]
        self.assertEqual(a5["points"], 1)
        self.assertIn("non mesuré (aucune taille de champ ni de cible déclarée) (heuristique)", a5["justification"])

    def test_qa_accent_without_usage_is_partial(self):
        e1 = score(self.seed_a, None)["criteres"]["E1"]["justification"]
        self.assertIn("aucun usage mesuré (heuristique)", e1)

    def test_qa_reduced_motion_partial(self):
        proj = self.tmp / "qa-partial"
        write(proj / "a.css", "a { transition: opacity 200ms; }\n"
              "@media (prefers-reduced-motion: reduce) { .x { transition: none; } }\n")
        self.assertEqual(score(proj, None)["criteres"]["A3"]["points"], 2)

    def test_qa_report(self):
        out = self.tmp / "qa-report"
        shutil.copytree(self.seed_a, out)
        r = run(["qa", out])
        self.assertEqual(r.returncode, 0, r.stderr)
        text = (out / "docs/design/qa.md").read_text(encoding="utf-8")
        self.assertIn("à noter", text)
        self.assertIn("≥ 85", text)
        self.assertIn("mesurés", text)
        self.assertNotIn("{{", text)
        self.assertEqual(sum(1 for l in text.splitlines() if l.startswith("| E") or l.startswith("| A")), 13)

    def test_qa_json_writes_nothing(self):
        proj = self.tmp / "qa-json"
        shutil.copytree(self.qa_broken, proj)
        r = run(["qa", proj, "--json"])
        data = json.loads(r.stdout)
        self.assertIn("criteres", data)
        self.assertFalse((proj / "docs").exists())

    def test_qa_refuses_raw_export(self):
        exp = self.tmp / "qa-export"
        write(exp / "index.html", "<html lang=fr><body><p>x</p></body></html>\n")
        write(exp / "_ds_manifest.json", "{}")
        r = run(["qa", exp])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((exp / "docs").exists())
        self.assertIn("export de design détecté", r.stderr)

    def test_qa_bad_tokens_file(self):
        self.assertEqual(run(["qa", self.qa_broken, "--tokens", self.tmp / "absent.json"]).returncode, 2)


if __name__ == "__main__":
    unittest.main()
