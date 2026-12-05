#!/usr/bin/env python3
"""Tests : paquet design system (index, manifest, lint d'adhérence, doc <-> code). Stdlib uniquement.

    python tests/test_design_package.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))

from design_dtcg import load  # noqa: E402
from design_package import build_index, build_lint, build_manifest, check_doc, read_dts  # noqa: E402

AUDIT = SKILL / "scripts" / "design_audit.py"
PRESET_A = load(SKILL / "templates" / "design" / "presets" / "famille-a.tokens.json")
PRESET_A_FILE = SKILL / "templates" / "design" / "presets" / "famille-a.tokens.json"

BUTTON_DTS = """/**
 * @group actions
 * @replaces <button>
 * @startingPoint
 */
export interface ButtonProps {
  variant?: 'primary' | 'ghost';
  size?:
    | "sm"
    | "md";
  label: string;
  onClick?: () => void;
}
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def run(args):
    return subprocess.run([sys.executable, "-I", str(AUDIT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8")


class TestDesignPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        cls.ds = cls.tmp / "ds"
        c = cls.ds / "components"
        cls.btn_dts = c / "actions" / "Button.d.ts"
        write(cls.btn_dts, BUTTON_DTS)
        write(c / "actions" / "Button.jsx", "// Bouton du système Nocturne\nexport function Button() {}\n")
        write(c / "actions" / "Button.prompt.md", "Utiliser `Button` avec la couleur #123456 et `./absent.jsx`.\n")
        write(c / "forms" / "Input.d.ts", "export interface InputProps {\n  value: string;\n}\n")
        write(c / "forms" / "Input.jsx", "export function Input() {}\n")
        write(cls.ds / "readme.md",
              "# Système Nocturne\n\nFond `#123456`, accent #0a0a0a. Voir [guide](docs/absent.md) et "
              "[site](https://exemple.org/x.md).\n")
        write(cls.ds / "SKILL.md", "---\nname: nocturne-design\n---\n# Skill\n")
        write(cls.ds / "components" / "Card.jsx", "// @dsCard\nexport function Card() {}\n")

    def test_dts(self):
        d = read_dts(self.btn_dts)
        self.assertEqual(d["props"]["variant"], ["primary", "ghost"])
        self.assertEqual(d["props"]["size"], ["sm", "md"])
        self.assertEqual(d["props"]["label"], "type")
        self.assertEqual(d["component"], "Button")
        self.assertEqual(d["replaces"], ["button"])
        self.assertTrue(d["starting_point"])

    def test_index(self):
        idx = build_index(self.ds)
        self.assertIn('export { Button } from "./actions/Button.jsx";', idx)
        self.assertIn('export { Input } from "./forms/Input.jsx";', idx)

    def test_manifest_kinds_not_guessed(self):
        m = build_manifest(self.ds, PRESET_A)
        colors = [t for t in m["tokens"] if t["name"].startswith("--color-")]
        self.assertTrue(colors)
        self.assertTrue(all(t["kind"] == "color" for t in colors))
        self.assertIn({"name": "--color-surface-page", "kind": "color"}, m["tokens"])
        self.assertTrue(m["contrast"])
        self.assertEqual(m["namespace"], "ds")
        self.assertEqual(m["themes"], ["dark"])
        self.assertEqual(m["startingPoints"], ["Button"])
        self.assertEqual(m["cards"], ["components/Card.jsx"])
        self.assertIn("mobile", m["breakpoints"])
        self.assertEqual({c["name"] for c in m["components"]}, {"Button", "Input"})

    def test_manifest_skips_untyped_and_inherits_group_type(self):
        toks = {"grp": {"$type": "dimension", "a": {"$value": "4px"}, "b": {"$type": "number", "$value": 2}},
                "orphan": {"c": {"$value": "x"}}}
        names = {t["name"]: t["kind"] for t in build_manifest(self.ds, toks)["tokens"]}
        self.assertEqual(names, {"--grp-a": "dimension", "--grp-b": "number"})

    def test_lint_is_error_and_forbids_button(self):
        lint = build_lint(self.ds, PRESET_A)
        text = json.dumps(lint)
        self.assertIn('"error"', text)
        self.assertIn("button", text)
        self.assertIn("react/forbid-elements", lint["rules"])
        self.assertIn("no-restricted-imports", lint["rules"])
        self.assertIn("components/index.js", text)
        self.assertEqual(lint["plugins"], ["react", "import"])
        adh = lint["settings"]["kosmos"]["adherence"]
        self.assertTrue(all(a["level"] == "error" for a in adh))
        self.assertIn("kosmos design audit", lint["settings"]["kosmos"]["note"])
        self.assertEqual(lint["settings"]["kosmos"]["components"]["Button"]["variant"], ["primary", "ghost"])

    def test_lint_override_disables_both_rules_in_components(self):
        off = build_lint(self.ds, PRESET_A)["overrides"][0]
        self.assertEqual(off["files"], ["components/**"])
        self.assertEqual(off["rules"], {"no-restricted-imports": "off", "react/forbid-elements": "off"})

    def test_report_warns_when_contrast_unavailable(self):
        toks = {"primitive": {"white": {"$type": "color", "$value": "#ffffff"}},
                "role": {"text": {"a": {"$type": "color", "$value": "{primitive.white}"}}}}
        tf = self.tmp / "nokosmos.json"
        write(tf, json.dumps(toks))
        r = run(["package", self.ds, "--tokens", tf])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("matrice de contraste non calculée", r.stdout)

    def test_doc_checks(self):
        found = check_doc(self.ds, PRESET_A)
        ids = {f.rule for f in found}
        self.assertTrue({"DOC-HEX", "DOC-NAME", "PKG-NO-PROMPT", "DOC-MISSING"} <= ids)
        hexes = [f.message for f in found if f.rule == "DOC-HEX"]
        self.assertTrue(any("#123456" in m for m in hexes))
        missing = [f.message for f in found if f.rule == "DOC-MISSING"]
        self.assertTrue(any("absent.md" in m for m in missing))
        self.assertFalse(any("exemple.org" in m for m in missing))
        noprompt = [f.where for f in found if f.rule == "PKG-NO-PROMPT"]
        self.assertEqual(noprompt, ["components/forms/Input.d.ts"])

    def test_check_doc_durations(self):
        ds = self.tmp / "ds-dur"
        write(ds / "README.md", "# Mouvement\n\nDurées : 120 ms pour un survol, 900 ms pour une révélation.\n")
        toks = {"motion": {"$type": "duration", "dur-1": {"$value": "120ms"}, "dur-2": {"$value": "240ms"}}}
        found = [f for f in check_doc(ds, toks) if f.rule == "DOC-DUR"]
        msgs = [f.message for f in found]
        self.assertEqual(len([m for m in msgs if "240" in m]), 1, msgs)
        self.assertEqual(len([m for m in msgs if "900" in m]), 1, msgs)
        self.assertFalse(any("120" in m for m in msgs), msgs)
        write(ds / "README.md", "Durées : 120, 240 et 900 ms ; 0,24 s aussi.\n")
        msgs = [f.message for f in check_doc(ds, toks) if f.rule == "DOC-DUR"]
        self.assertEqual(len(msgs), 1, msgs)
        self.assertIn("900", msgs[0])

    def test_doc_durations_ignore_thresholds_and_ranges(self):
        for f in ("a", "d"):
            out = self.tmp / ("seed-dur-" + f)
            self.assertEqual(run(["seed", "--famille", f, "--name", "Demo", "--out", out]).returncode, 0)
            text = (out / "DESIGN.md").read_text(encoding="utf-8")
            motion = text[text.index("## 7."):text.index("## 9.")]
            ds = out / "design-system"
            toks = load(ds / "tokens.json")
            write(ds / "readme.md", "# Démo\n\n" + motion)
            msgs = [x.message for x in check_doc(ds, toks) if x.rule == "DOC-DUR"]
            self.assertEqual(msgs, [], (f, msgs))
            write(ds / "readme.md", "# Démo\n\n" + motion + "\nUne révélation dure 700 ms.\n")
            msgs = [x.message for x in check_doc(ds, toks) if x.rule == "DOC-DUR"]
            self.assertEqual(len(msgs), 1, (f, msgs))
            self.assertIn("700", msgs[0])

    def test_doc_name_matches_namespace(self):
        found = check_doc(self.ds, PRESET_A, namespace="Nocturne")
        self.assertNotIn("DOC-NAME", {f.rule for f in found})

    def test_write_flag(self):
        files = [self.ds / "components" / "index.js", self.ds / "manifest.json",
                 self.ds / "adherence.oxlintrc.json"]
        r = run(["package", self.ds, "--tokens", PRESET_A_FILE])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Paquet design system", r.stdout)
        self.assertFalse(any(f.exists() for f in files))
        r = run(["package", self.ds, "--tokens", PRESET_A_FILE, "--write"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(all(f.is_file() for f in files))
        json.loads(files[1].read_text(encoding="utf-8"))
        json.loads(files[2].read_text(encoding="utf-8"))
        self.assertNotIn("\r", files[0].read_text(encoding="utf-8"))

    def test_strict_and_usage_errors(self):
        self.assertEqual(run(["package", self.ds, "--tokens", PRESET_A_FILE, "--strict"]).returncode, 1)
        self.assertEqual(run(["package", self.tmp / "nope", "--tokens", PRESET_A_FILE]).returncode, 2)
        self.assertEqual(run(["package", self.ds, "--tokens", self.tmp / "absent.json"]).returncode, 2)

    def test_refuses_raw_export_on_write(self):
        raw = self.tmp / "raw"
        write(raw / "_ds_manifest.json", "{}")
        write(raw / "components" / "A" / "A.d.ts", "export interface AProps {}\n")
        r = run(["package", raw, "--tokens", PRESET_A_FILE, "--write"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("export de design", r.stderr)
        self.assertFalse((raw / "manifest.json").exists())

    def test_rust_only_components_not_verified_and_no_js_files(self):
        ds = self.tmp / "ds-rust"
        write(ds / "components" / "actions" / "Button.rs", "// composant Leptos"+chr(10))
        write(ds / "components" / "actions" / "Button.prompt.md", "# Button"+chr(10))
        r = run(["package", ds, "--tokens", PRESET_A_FILE])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("composants .rs : index, lint et manifeste non vérifiés", r.stdout)
        self.assertIn("Button.rs", r.stdout)
        planned = r.stdout.split("À écrire avec --write :")[1]
        self.assertNotIn("index.js", planned)
        self.assertNotIn("oxlintrc", planned)
        r = run(["package", ds, "--tokens", PRESET_A_FILE, "--write"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((ds / "components" / "index.js").exists())
        self.assertFalse((ds / "adherence.oxlintrc.json").exists())
        self.assertTrue((ds / "manifest.json").is_file())

    def test_jsx_package_has_no_rust_warning(self):
        r = run(["package", self.ds, "--tokens", PRESET_A_FILE])
        self.assertNotIn("composants .rs", r.stdout)


if __name__ == "__main__":
    unittest.main()
