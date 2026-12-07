#!/usr/bin/env python3
"""Tests : commande design (audit, tokens, build, seed). Stdlib uniquement.

    python tests/test_design_audit.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
AUDIT = SKILL / "scripts" / "design_audit.py"
PRESET_B = SKILL / "templates" / "design" / "presets" / "famille-b.tokens.json"
sys.path.insert(0, str(SKILL / "scripts"))

from design_audit import _a1, score  # noqa: E402
from design_dtcg import load  # noqa: E402

GREYS = ["#777", "#7a7a7a", "#808080", "#858585", "#888", "#8c8c8c", "#909090", "#959595"]


# Un dossier qui n'est pas un projet Kosmos (ou un export brut) reçoit son rapport dans un dossier temporaire
# kosmos-* : pendant les tests, ce temporaire est le dossier TEMP du module, effacé à la fin.
TEMP = Path(tempfile.mkdtemp(prefix="test-design-audit-"))
ENV = {**os.environ, "TEMP": str(TEMP), "TMP": str(TEMP), "TMPDIR": str(TEMP)}


def tearDownModule():
    shutil.rmtree(TEMP, ignore_errors=True)


def run(args):
    return subprocess.run([sys.executable, "-I", str(AUDIT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", env=ENV)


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
        r = run(["audit", self.broken, "--json", "--write"])     # dossier hors projet Kosmos : --write requis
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

    def test_seed_a_split_line_height_and_sizes(self):
        tok = self._seed("a") / "design-system" / "tokens"
        self.assertIn("--font-line-height-body:", (tok / "typography.css").read_text(encoding="utf-8"))
        spacing = (tok / "spacing.css").read_text(encoding="utf-8")
        for name in ("--size-measure:", "--size-control-40:", "--size-control-44:"):
            self.assertIn(name, spacing)
        self.assertNotIn("--size-", (tok / "effects.css").read_text(encoding="utf-8"))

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

    def test_base_css_form_controls(self):
        """Listes déroulantes et curseurs : règles séparées par moteur, base-select à part, jetons seulement."""
        from design_audit import base_css
        from design_dtcg import build_css
        import re
        for f in "abcd":
            tokens = load(SKILL / "templates" / "design" / "presets" / f"famille-{f}.tokens.json")
            base = base_css(tokens)
            theme = tokens["$extensions"]["kosmos"]["theme"]
            self.assertRegex(base, r":root \{\s*color-scheme: %s;" % theme, f)
            self.assertNotIn("color-scheme", build_css(tokens), f)          # pas de doublon
            self.assertRegex(base, r"accent-color: var\(--color-accent-fill\)", f)
            self.assertRegex(base, r"(?m)^select \{[^}]*appearance: none;", f)
            self.assertRegex(base, r"(?m)^option \{[^}]*background-color: var\(--color-surface-", f)
            self.assertIn("currentColor", base, f)
            self.assertNotIn("data:image", base, f)
            self.assertRegex(base, r"@supports \(appearance: base-select\) \{\s*select, ::picker\(select\) \{\s*"
                                   r"appearance: base-select;\s*\}", f)
            self.assertRegex(base, r"::picker\(select\) \{[^}]*border-radius: var\(--radius-", f)
            self.assertRegex(base, r"option:checked \{[^}]*var\(--color-accent-fill\)", f)
            for pseudo in ("::-webkit-slider-runnable-track", "::-webkit-slider-thumb", "::-moz-range-track",
                           "::-moz-range-thumb", "::-moz-range-progress"):
                self.assertRegex(base, r"(?m)^input\[type=\"range\"\]%s \{" % re.escape(pseudo), (f, pseudo))
            self.assertRegex(base, r"::-webkit-slider-thumb \{[^}]*-webkit-appearance: none;[^}]*width: 24px;", f)
            self.assertRegex(base, r"::-moz-range-thumb \{[^}]*width: 24px;[^}]*height: 24px;", f)
            # aucune liste ne mélange deux moteurs ; aucune couleur en dur ; chaque var() est émise par build_css
            for sel in re.findall(r"([^{};]+)\{", base):
                self.assertFalse("-webkit-" in sel and "-moz-" in sel, sel)
            self.assertNotRegex(base, r"#[0-9a-fA-F]{3,8}\b|rgba?\(", f)
            defined = set(re.findall(r"(--[\w-]+):", build_css(tokens)))
            for name in re.findall(r"var\((--[\w-]+)", base):
                self.assertIn(name, defined, (f, name))
            self.assertEqual(base.count("{"), base.count("}"), f)

    def test_audit_lists_form_rules(self):
        empty = self.tmp / "form-vide"
        write(empty / "a.css", "p { color: #111; background: #fff; }\n")
        out = self.tmp / "form-vide.md"
        run(["audit", empty, "--out", out, "--json"])
        text = out.read_text(encoding="utf-8")
        self.assertIn("`FORM-SELECT-NATIVE`", text.split("## Non vérifié", 1)[1])
        self.assertIn("`FORM-VENDOR-MIX`", text.split("## ✅ Sain", 1)[1].split("\n## ", 1)[0])
        unverified = text.split("## Non vérifié", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(unverified, r"`FORM-RANGE-APPEARANCE`[^\n]*non vérifié \(aucun ::-webkit-slider-… stylé\)")
        self.assertRegex(unverified, r"`FORM-COLOR-SCHEME`[^\n]*non vérifié \(aucune liste déroulante")
        page = self.tmp / "form-fond"
        write(page / "a.css", "body { background: url(a.png); color: #eee; }\nselect { appearance: none; }\n")
        write(page / "i.html", '<html lang="fr"><body><select aria-label="P"><option>A</option></select>'
                               "</body></html>\n")
        out = self.tmp / "form-fond.md"
        run(["audit", page, "--out", out, "--json"])
        unverified = out.read_text(encoding="utf-8").split("## Non vérifié", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(unverified, r"`FORM-COLOR-SCHEME`[^\n]*non vérifié \(fond de page non mesuré\)")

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
            self.assertIn('"12px"' if f == "d" else '"11px"', front)      # D : plus petite taille 12 px (ADN)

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
        for n in ("tokens.css", "theme.css", "Theme.swift", "Theme.kt", "theme.rs"):
            self.assertTrue((out / n).is_file(), n)
        self.assertIn("pub const SURFACE_PAGE: Rgba", (out / "theme.rs").read_text(encoding="utf-8"))
        rust = self.tmp / "built-rust"
        r = run(["build", PRESET_B, "--out", rust, "--targets", "rust"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([p.name for p in rust.iterdir()], ["theme.rs"])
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
        r = subprocess.run(["node", str(SKILL / "bin/cli.js"), "--help"], capture_output=True, text=True,
                           encoding="utf-8")
        line = next(l for l in r.stdout.splitlines() if "kosmos design tokens" in l)
        for word in ("build", "seed", "doc", "package", "qa"):
            self.assertRegex(line, r"[|\s]%s[|\s]" % word, line)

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
        self.assertEqual(s["criteres"]["A2"]["points"], 0)  # pas de :focus-visible ; bordure et anneau non vérifiés
        self.assertIn("non vérifié", s["criteres"]["A2"]["justification"])
        self.assertEqual(s["criteres"]["A2"]["max_mesure"], 3)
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
        res = score(none, None)
        a5 = res["criteres"]["A5"]
        self.assertIsNone(a5["points"])                  # rien de mesuré : aucun point, critère à noter
        self.assertFalse(a5["auto"])
        self.assertIn("A5", res["a_noter"])
        self.assertIn("non vérifié", a5["justification"])

    def test_qa_border_via_var(self):
        proj = self.tmp / "qa-border-var"
        write(proj / "a.css", ":root { --line: 1px; }\n.c { border: var(--line) solid #ddd; }\n")
        e4 = score(proj, None)["criteres"]["E4"]["justification"]
        self.assertIn("filets ≤ 1 px 2/2", e4)
        thick = self.tmp / "qa-border-var-thick"
        write(thick / "a.css", ":root { --line: 2px; }\n.c { border: var(--line) solid #ddd; }\n")
        self.assertIn("filets ≤ 1 px 0/2", score(thick, None)["criteres"]["E4"]["justification"])

    def test_qa_targets_and_sizes_via_var(self):
        proj = self.tmp / "qa-a5-var"
        write(proj / "a.css", ":root { --h: 44px; --fs: 1rem; --fs-sm: .875rem; --bp: 640px; }\n"
              ".btn { min-height: var(--h); }\ninput { font-size: var(--fs); }\np { font-size: var(--fs-sm); }\n"
              "@media (max-width: 640px) { p { margin: 0; } }\n")
        res = score(proj, None)["criteres"]
        self.assertEqual(res["A5"]["points"], 4)
        self.assertIn("1 taille(s) de champ, 1 cible(s)", res["A5"]["justification"])
        self.assertIn("tailles (2)", res["E2"]["justification"])

    def test_qa_linear_on_loader_is_not_a_curve(self):
        proj = self.tmp / "qa-loader"
        write(proj / "a.css", ".spinner { animation: spin 1s linear infinite; }\n"
              ".a { transition: opacity 200ms ease; }\n")
        self.assertIn("courbes (1) 1/1", score(proj, None)["criteres"]["E7"]["justification"])

    def test_qa_e7_durations_in_variables(self):
        proj = self.tmp / "qa-e7-var"
        write(proj / "tokens" / "motion.css", ":root {\n  --dur-fast: 200ms;\n  --dur-slow: .3s;\n}\n")
        write(proj / "a.css", ".a { transition: opacity var(--dur-fast) ease; }\n"
              ".b { animation: fade var(--dur-slow) ease; }\n")
        self.assertIn("durées (2) 2/2", score(proj, None)["criteres"]["E7"]["justification"])

    def test_qa_e7_delays_in_variables_not_counted(self):
        proj = self.tmp / "qa-e7-delay"
        write(proj / "tokens" / "motion.css", ":root {\n  --dur-fast: 200ms;\n  --dur-slow: .3s;\n"
              "  --wait-1: 50ms;\n  --wait-2: 80ms;\n  --wait-3: 100ms;\n  --wait-4: 150ms;\n}\n")
        write(proj / "a.css", ".a { transition: opacity var(--dur-fast) ease; transition-delay: var(--wait-1); }\n"
              ".b { animation-delay: var(--wait-2); animation: fade var(--dur-slow) ease var(--wait-3); }\n"
              ".c { transition: color var(--dur-fast) var(--wait-4), opacity var(--dur-slow); }\n")
        self.assertIn("durées (2) 2/2", score(proj, None)["criteres"]["E7"]["justification"])

    def test_audit_motion_long_unverified_when_var_unresolved(self):
        proj = self.tmp / "audit-motion-nv"
        write(proj / "a.css", ".b { transition: opacity var(--absente) ease; }\n")
        out = self.tmp / "audit-motion-nv-out" / "audit.md"
        run(["audit", proj, "--out", out])
        text = out.read_text(encoding="utf-8")
        self.assertIn("`MOTION-LONG` — aucune occurrence : non vérifié (1 durée(s) en variable non résolue(s))", text)
        self.assertNotIn("- `MOTION-LONG` — aucune occurrence\n", text)
        ok = self.tmp / "audit-motion-ok"
        write(ok / "a.css", ":root { --d: 200ms; }\n.b { transition: opacity var(--d) ease; }\n")
        run(["audit", ok, "--out", self.tmp / "audit-motion-ok-out" / "audit.md"])
        self.assertIn("- `MOTION-LONG` — aucune occurrence\n",
                      (self.tmp / "audit-motion-ok-out" / "audit.md").read_text(encoding="utf-8"))
        js = self.tmp / "audit-motion-js"
        write(js / "a.jsx", "const B = styled.button`\n  transition: opacity var(--absente) ease;\n`;\n")
        run(["audit", js, "--out", self.tmp / "audit-motion-js-out" / "audit.md"])
        self.assertIn("`MOTION-LONG` — aucune occurrence : non vérifié (1 durée(s) en variable non résolue(s))",
                      (self.tmp / "audit-motion-js-out" / "audit.md").read_text(encoding="utf-8"))

    def test_qa_accent_without_usage_is_partial(self):
        e1 = score(self.seed_a, None)["criteres"]["E1"]
        self.assertIn("accent : non vérifié", e1["justification"])
        self.assertLess(e1["max_mesure"], e1["max"])
        self.assertNotIn("(heuristique) (heuristique)", e1["justification"])

    def test_qa_seed_a_field_floor_not_counted_in_sizes(self):
        why = score(self.seed_a)["criteres"]["E2"]["justification"]
        self.assertRegex(why, r"tailles \(\d+\) 2/2", why)     # 16 px des champs (base.css) hors du compte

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
        # graine : quelques points non vérifiés, mais 85 reste atteignable -> statut normal, points listés
        s = score(out)
        self.assertGreater(s["non_verifie"], 0)
        self.assertLessEqual(s["non_verifie"], 15)
        self.assertEqual(s["statut"], "à compléter par la revue")
        self.assertIn("Statut : **à compléter par la revue**", text)
        self.assertIn("%d point(s) non vérifiés" % s["non_verifie"], text)
        self.assertNotIn("non noté", r.stdout)

    def test_qa_not_rated_when_85_unreachable(self):
        proj = self.tmp / "qa-non-note"
        write(proj / "a.css", "p { margin: 0; }\n")
        s = score(proj)
        self.assertGreater(s["non_verifie"], 15)          # mesuré + à noter < 85 : seuil de livraison indécidable
        self.assertEqual(s["statut"], "non noté")
        out = self.tmp / "qa-non-note-out" / "qa.md"
        r = run(["qa", proj, "--out", out])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Statut : **non noté**", out.read_text(encoding="utf-8"))
        self.assertIn("non noté", r.stdout)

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


    # --- C2 : rien n'est noté ni marqué ✅ sans mesure -----------------------------------------------------------

    def test_audit_empty_folder_has_no_ok(self):
        empty = self.tmp / "vide"
        empty.mkdir()
        out = self.tmp / "vide-audit.md"
        data = json.loads(run(["audit", empty, "--out", out, "--json"]).stdout)
        self.assertEqual(data["counts"]["✅"], 0)
        self.assertGreater(data["counts"]["non vérifié"], 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("## Non vérifié", text)
        self.assertIn("non vérifié (aucun fichier", text)
        self.assertRegex(text, r"\*\*Bilan : 0 ✅, 0 ⚠️, 0 ❌, \d+ non vérifié")
        self.assertIn("non mesurée", text)                 # couverture des couleurs

    def test_qa_empty_folder_gives_no_auto_points(self):
        empty = self.tmp / "vide-qa"
        empty.mkdir()
        s = score(empty, None)
        self.assertEqual(s["esthetique_auto"], 0)
        self.assertEqual(s["a11y_auto"], 0)
        for cid, c in s["criteres"].items():
            self.assertFalse(c["auto"], cid)
            self.assertIsNone(c["points"], cid)
        self.assertEqual(len(s["a_noter"]), 13)

    def test_qa_partial_totals_exclude_unverified(self):
        s = score(self.seed_a, None)
        for cid, c in s["criteres"].items():
            if c["auto"]:
                self.assertLessEqual(c["points"], c["max_mesure"], cid)
                self.assertLessEqual(c["max_mesure"], c["max"], cid)
        self.assertGreater(s["non_verifie"], 0)
        out = self.tmp / "qa-nv"
        shutil.copytree(self.seed_a, out)
        run(["qa", out])
        self.assertIn("non vérifiés", (out / "docs/design/qa.md").read_text(encoding="utf-8"))

    def test_qa_placeholder_font_is_not_a_family(self):
        e2 = score(self.seed_a, None)["criteres"]["E2"]["justification"]
        self.assertIn("familles : non vérifié", e2)

    def test_qa_seed_weights_ui_only(self):
        e2 = score(self.seed_a, None)["criteres"]["E2"]["justification"]
        self.assertIn("graisses UI (3) 2/2", e2)
        self.assertIn("0 hors échelle 1/1", e2)            # 16 px des champs : plancher, pas une taille hors échelle

    def test_qa_a3_needs_every_duration(self):
        proj = self.tmp / "qa-a3"
        shutil.copytree(self.seed_a, proj)
        motion = proj / "design-system/tokens/motion.css"
        text = motion.read_text(encoding="utf-8").replace("--dur-4:1ms;", "")
        write(motion, text + "\n@media (prefers-reduced-motion: reduce) { :root { transition: none; } }\n")
        self.assertEqual(score(proj, None)["criteres"]["A3"]["points"], 2)

    def test_qa_passes_tokens_to_check_all(self):
        import design_audit
        from unittest import mock
        with mock.patch.object(design_audit, "check_all", wraps=design_audit.check_all) as spy:
            score(self.seed_a, None)
        self.assertIsNotNone(spy.call_args.kwargs.get("tokens"))

    def test_audit_discovers_tokens(self):
        out = self.tmp / "auto-tokens.md"
        run(["audit", self.seed_a, "--out", out])
        self.assertIn("Matrice de contrastes", out.read_text(encoding="utf-8"))

    def test_audit_lists_fallback_vars_apart(self):
        proj = self.tmp / "repli"
        write(proj / "a.css", ".a { outline-offset: var(--focus-offset, 2px); color: var(--ghost); }\n")
        out = self.tmp / "repli.md"
        run(["audit", proj, "--out", out])
        text = out.read_text(encoding="utf-8")
        line = [l for l in text.splitlines() if l.startswith("Variables non définies")][0]
        self.assertIn("--ghost", line)
        self.assertNotIn("--focus-offset", line)
        self.assertIn("`--focus-offset` (définie avec repli)", text)

    def test_audit_flags_vue_files_unverified(self):
        proj = self.tmp / "vue"
        write(proj / "App.vue", "<template><p>x</p></template>\n<style>p { color: #222; }</style>\n")
        out = self.tmp / "vue.md"
        run(["audit", proj, "--out", out])
        self.assertRegex(out.read_text(encoding="utf-8"), r"\.vue.*non vérifié")

    def test_french_usage_errors(self):
        for args in ([], ["audit"], ["seed", "--famille", "z", "--name", "x", "--out", "y"]):
            r = run(args)
            self.assertEqual(r.returncode, 2)
            self.assertNotIn("the following arguments are required", r.stderr)
            self.assertNotIn("invalid choice", r.stderr)
            self.assertNotIn("error:", r.stderr)
            self.assertIn("erreur", r.stderr)

    def test_hardcoded_pair_measured_with_tokens(self):         # résiduel : tokens + contraste en dur
        proj = self.tmp / "tokens-et-dur"
        shutil.copytree(self.seed_a, proj)
        write(proj / "app.css", ".x{color:#999;background:#aaa}\n.y{color:#999;background:#aaa}\n")
        data = json.loads(run(["audit", proj, "--out", self.tmp / "tokens-et-dur.md", "--json"]).stdout)
        g01 = [f for f in data["findings"] if f["rule"] == "G01-CONTRAST"]
        self.assertEqual(len(g01), 1, g01)                  # paire identique dédoublonnée
        self.assertIn("app.css", g01[0]["where"])
        self.assertLess(score(proj)["criteres"]["A1"]["points"], 10)

    # --- contraste résolu par la cascade : la part non mesurée n'est jamais ✅ --------------------------------------

    def test_g01_unverified_when_unresolved(self):
        proj = self.tmp / "g01-sombre"
        write(proj / "a.css", ":root { color-scheme: dark; }\n.x { color: #777; }\n")
        out = self.tmp / "g01-sombre.md"
        run(["audit", proj, "--out", out])
        text = out.read_text(encoding="utf-8")
        unverified = text.split("## Non vérifié", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`G01-CONTRAST`", unverified)
        self.assertIn("1 couleur(s) de texte sans fond trouvé", unverified)
        self.assertNotIn("`G01-CONTRAST`", text.split("## ✅ Sain", 1)[1].split("\n## ", 1)[0])

    def test_a1_partial_when_unresolved(self):
        proj = self.tmp / "a1-sombre"
        write(proj / "a.css", ":root { color-scheme: dark; }\n.x { color: #777; }\n")
        a1 = score(proj)["criteres"]["A1"]
        self.assertIsNone(a1["points"])
        self.assertIn("non vérifié", a1["justification"])
        total, why, measured = _a1(None, [], {}, Counter(), {"measured": 3, "unresolved": 1, "presumed": 0,
                                                             "findings": []})
        self.assertEqual((total, measured), (7, 7))           # 10 * 3 / (3 + 1), arrondi à l'entier inférieur
        self.assertIn("non vérifié", why)
        self.assertIn("1 couleur(s) de texte sans fond trouvé", why)

    def test_a1_tokens_matrix_counts_as_measured(self):
        proj = self.tmp / "a1-jetons-sans-fond"
        shutil.copytree(self.seed_a, proj)
        write(proj / "hero.css", ".hero { background: linear-gradient(#000, #111); color: #fff; }\n")
        a1 = score(proj)["criteres"]["A1"]
        self.assertIsNotNone(a1["points"])                  # la matrice des jetons est une mesure
        self.assertLess(a1["max_mesure"], 10)
        self.assertIn("non vérifié", a1["justification"])

    def test_a1_counts_presumed(self):
        proj = self.tmp / "a1-suppose"
        write(proj / "a.css", ".x { color: #bbb; }\n")
        write(proj / "index.html", '<body><p class="x">a</p></body>\n')    # texte posé à même la page
        a1 = score(proj)["criteres"]["A1"]
        self.assertLess(a1["points"], 10)
        self.assertIn("supposé", a1["justification"])

    # --- I8 : auditer la source n'écrit pas dans la source --------------------------------------------------------

    def test_audit_out_elsewhere_leaves_source_memory(self):
        proj = self.tmp / "mem-src"
        write(proj / "a.css", "a{color:#112233}\n")
        mem = proj / ".agents" / "memory" / "MEMORY.md"
        write(mem, "# Mémoire\n")
        run(["audit", proj, "--out", self.tmp / "ailleurs-mem" / "audit.md"])
        self.assertEqual(mem.read_text(encoding="utf-8"), "# Mémoire\n")

    def test_memory_line_counts_unverified(self):
        proj = self.tmp / "mem-nv"
        write(proj / "a.css", "a{color:#112233}\n")
        mem = proj / ".agents" / "memory" / "MEMORY.md"
        write(mem, "# Mémoire\n")
        run(["audit", proj])
        self.assertRegex(mem.read_text(encoding="utf-8"), r"\d+ non vérifié")


    # --- Tâche 3 : build --split, design doc, écriture sûre de l'audit -------------------------------------------

    MARK = "/* kosmos:tokens — source : tokens.json ; modifier tokens.json puis relancer design build --split */"

    def _fresh_seed(self, name, f="a"):
        out = self.tmp / name
        r = run(["seed", "--famille", f, "--name", "Démo", "--out", out])
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def test_seed_writes_mark(self):
        files = sorted((self.seed_a / "design-system" / "tokens").glob("*.css"))
        self.assertEqual(len(files), 7)
        for css in files:
            self.assertEqual(css.read_text(encoding="utf-8").splitlines()[0], self.MARK, css.name)
            self.assertNotIn("Généré par", css.read_text(encoding="utf-8"), css.name)

    def test_build_split_regenerates(self):
        out = self._fresh_seed("split-regen")
        ds = out / "design-system"
        before = {p.name: p.read_text(encoding="utf-8") for p in (ds / "tokens").glob("*.css")}
        tokens = json.loads((ds / "tokens.json").read_text(encoding="utf-8"))
        tokens["role"]["accent"]["fill"]["$value"] = "#123abc"
        (ds / "tokens.json").write_text(json.dumps(tokens, ensure_ascii=False, indent=2), encoding="utf-8")
        r = run(["build", ds / "tokens.json", "--split", "--out", ds])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        colors = (ds / "tokens" / "colors.css").read_text(encoding="utf-8")
        self.assertIn("--color-accent-fill: #123abc;", colors)
        self.assertEqual(colors.splitlines()[0], self.MARK)
        for name, text in before.items():
            if name != "colors.css":
                self.assertEqual((ds / "tokens" / name).read_text(encoding="utf-8"), text, name)
        self.assertFalse((ds / "Theme.kt").exists())          # --split sans --targets : CSS seulement
        self.assertFalse((ds / "tokens.css").exists())

    def test_build_split_same_as_seed(self):
        out = self._fresh_seed("split-same", "c")
        ds = out / "design-system"
        before = {p.relative_to(ds).as_posix(): p.read_bytes() for p in ds.rglob("*.css")}
        other = self.tmp / "split-same-out"
        r = run(["build", ds / "tokens.json", "--split", "--out", other])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = {p.relative_to(other).as_posix(): p.read_bytes() for p in other.rglob("*.css")}
        self.assertEqual(after, before)

    def test_build_split_keeps_hand_edited(self):
        out = self._fresh_seed("split-hand")
        ds = out / "design-system"
        spacing = ds / "tokens" / "spacing.css"
        edited = "\n".join(spacing.read_text(encoding="utf-8").splitlines()[1:]) + "\n/* retouche */\n"
        spacing.write_text(edited, encoding="utf-8")
        r = run(["build", ds / "tokens.json", "--split", "--out", ds])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("spacing.css", r.stdout + r.stderr)
        self.assertIn("modifié à la main, gardé", r.stdout + r.stderr)
        self.assertEqual(spacing.read_text(encoding="utf-8"), edited)

    # En-tête des fichiers écrits par la 3.0.0 (écrit en échappé : le texte ne doit apparaître nulle part ailleurs).
    LEGACY_MARK = "/* G\u00e9n\u00e9r\u00e9 par Kosmos \u00e0 partir de tokens.json : ne pas \u00e9diter \u00e0 la main. */"

    def test_build_split_upgrades_files_seeded_by_3_0_0(self):
        out = self._fresh_seed("split-legacy")
        ds = out / "design-system"
        expected = {p.name: p.read_text(encoding="utf-8") for p in (ds / "tokens").glob("*.css")}
        for p in (ds / "tokens").glob("*.css"):
            lines = p.read_text(encoding="utf-8").splitlines()
            old = lines[1:] if p.name == "base.css" else [self.LEGACY_MARK] + lines[1:]
            p.write_text("\n".join(old) + "\n", encoding="utf-8")
        r = run(["build", ds / "tokens.json", "--split", "--out", ds])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("ancien en-tête 3.0.0"), 7, r.stdout)
        for p in (ds / "tokens").glob("*.css"):
            self.assertEqual(p.read_text(encoding="utf-8"), expected[p.name], p.name)

    def test_build_split_with_targets(self):
        out = self.tmp / "split-targets"
        r = run(["build", PRESET_B, "--split", "--targets", "css,kotlin", "--out", out])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((out / "tokens" / "colors.css").is_file())
        self.assertTrue((out / "styles.css").is_file())
        self.assertTrue((out / "Theme.kt").is_file())
        self.assertFalse((out / "tokens.css").exists())
        self.assertFalse((out / "theme.css").exists())

    def test_build_warns_when_out_is_skipped_by_audit(self):
        r = run(["build", PRESET_B, "--out", self.tmp / "proj-skip" / "dist", "--targets", "css"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ignoré par l'audit", r.stderr)
        r = run(["build", PRESET_B, "--out", self.tmp / "proj-skip" / "styles", "--targets", "css"])
        self.assertNotIn("ignoré par l'audit", r.stderr)

    def _edit_dur(self, out, value):
        path = out / "design-system" / "tokens.json"
        tokens = json.loads(path.read_text(encoding="utf-8"))
        tokens["motion"]["dur-2"]["$value"] = value
        path.write_text(json.dumps(tokens, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _outside(text):
        head, rest = text.split("<!-- kosmos:tokens:start -->")
        return head, rest.split("<!-- kosmos:tokens:end -->")[1]

    def test_doc_block_equals_seed(self):
        for f in "abcd":
            out = self._fresh_seed(f"doc-same-{f}", f)
            design = out / "DESIGN.md"
            before = design.read_bytes()
            self.assertIn(b"<!-- kosmos:tokens:start -->", before)
            r = run(["doc", out, "--write"])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(design.read_bytes(), before, f)

    def test_doc_block_lists_display_weights(self):
        a = (self._fresh_seed("doc-weights-a", "a") / "DESIGN.md").read_text(encoding="utf-8")
        self.assertIn("- Graisses display : 800 · 900", self._block(a))
        b = (self._fresh_seed("doc-weights-b", "b") / "DESIGN.md").read_text(encoding="utf-8")
        self.assertNotIn("Graisses display", b)

    @staticmethod
    def _block(text):
        return text.split("<!-- kosmos:tokens:start -->")[1].split("<!-- kosmos:tokens:end -->")[0]

    def test_doc_dry_run(self):
        out = self._fresh_seed("doc-dry")
        before = (out / "DESIGN.md").read_bytes()
        self._edit_dur(out, "777ms")
        r = run(["doc", out])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("777ms", r.stdout)
        self.assertEqual((out / "DESIGN.md").read_bytes(), before)

    def test_doc_write(self):
        out = self._fresh_seed("doc-write")
        design = out / "DESIGN.md"
        before = design.read_text(encoding="utf-8")
        self._edit_dur(out, "777ms")
        r = run(["doc", out, "--write"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = design.read_text(encoding="utf-8")
        self.assertIn("777ms", after.split("<!-- kosmos:tokens:start -->")[1])
        self.assertEqual(self._outside(after), self._outside(before))

    def test_doc_no_markers(self):
        out = self._fresh_seed("doc-nomark")
        design = out / "DESIGN.md"
        text = design.read_text(encoding="utf-8")
        head, tail = self._outside(text)
        write(design, head + tail)
        before = design.read_bytes()
        r = run(["doc", out, "--write"])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("<!-- kosmos:tokens:start -->", r.stdout + r.stderr)
        self.assertEqual(design.read_bytes(), before)

    def test_doc_missing_tokens(self):
        proj = self.tmp / "doc-notokens"
        write(proj / "DESIGN.md", "# x\n<!-- kosmos:tokens:start -->\n<!-- kosmos:tokens:end -->\n")
        r = run(["doc", proj, "--write"])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("tokens.json", r.stderr)
        self.assertEqual((proj / "DESIGN.md").read_text(encoding="utf-8"),
                         "# x\n<!-- kosmos:tokens:start -->\n<!-- kosmos:tokens:end -->\n")

    def test_audit_plain_folder_not_written(self):
        proj = self.tmp / "plain"
        write(proj / "index.html", "<html lang=fr><body><p>x</p></body></html>\n")
        r = run(["audit", proj])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((proj / "docs").exists())
        self.assertIn("projet Kosmos", r.stderr)
        r = run(["qa", proj])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((proj / "docs").exists())
        self.assertTrue(list(TEMP.glob("kosmos-*/docs/design/qa.md")))     # rapport sous le TEMP des tests

    def test_audit_kosmos_project_written(self):
        proj = self.tmp / "plain-kosmos"
        write(proj / "index.html", "<html lang=fr><body><p>x</p></body></html>\n")
        write(proj / "DESIGN.md", "# Design\n")
        r = run(["audit", proj])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((proj / "docs" / "design" / "audit.md").is_file())
        self.assertNotIn("projet Kosmos", r.stderr)

    def test_audit_plain_folder_write_flag(self):
        proj = self.tmp / "plain-write"
        write(proj / "index.html", "<html lang=fr><body><p>x</p></body></html>\n")
        self.assertEqual(run(["audit", proj, "--write"]).returncode, 0)
        self.assertTrue((proj / "docs" / "design" / "audit.md").is_file())


if __name__ == "__main__":
    unittest.main()
