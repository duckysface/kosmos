#!/usr/bin/env python3
"""Tests : tokens DTCG, générateurs et presets des familles A à D (design_dtcg). Stdlib uniquement.

    python tests/test_design_dtcg.py
"""
import copy
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from design_dtcg import (build_css, build_kotlin, build_rust, build_swift, build_tailwind,  # noqa: E402
                         contrast_matrix, leaves, load, validate)

PRESETS = ROOT / "templates" / "design" / "presets"


def preset(f):
    return load(PRESETS / ("famille-%s.tokens.json" % f))


class TestDesignDtcg(unittest.TestCase):
    def test_presets_valid(self):
        for f in "abcd":
            self.assertEqual(validate(load(PRESETS / f"famille-{f}.tokens.json")), [], f)

    def test_presets_pass_contrast(self):          # aucun preset ne doit livrer un rôle en échec
        for f in "abcd":
            rows = contrast_matrix(load(PRESETS / f"famille-{f}.tokens.json"))
            self.assertTrue(rows, f)
            bad = [m for m in rows if not m["ok"]]
            self.assertEqual(bad, [], f)

    def test_guessed_type_refused(self):
        errs = validate({"role": {"text": {"x": {"$type": "fontFamily", "$value": "#ffffff"}}}})
        self.assertTrue(any("type deviné" in e for e in errs))

    def test_unknown_reference_and_missing_type(self):
        errs = validate({"role": {"a": {"$type": "color", "$value": "{primitive.nope}"},
                                  "b": {"$value": "#fff"}}})
        self.assertTrue(any("référence inconnue" in e for e in errs))
        self.assertTrue(any("$type manquant" in e for e in errs))

    def test_circular_reference(self):
        errs = validate({"a": {"$type": "color", "$value": "{b}"}, "b": {"$type": "color", "$value": "{a}"}})
        self.assertTrue(any("circulaire" in e for e in errs))

    def test_missing_structure_reported(self):
        t = preset("a")
        del t["role"]["text"]["muted"]
        del t["motion"]["dur-3"]
        errs = validate(t)
        self.assertTrue(any("role.text.muted" in e for e in errs))
        self.assertTrue(any("motion.dur-3" in e for e in errs))

    def test_known_values_from_adn(self):
        a, b, c, d = (preset(f) for f in "abcd")
        css_a = build_css(a)
        self.assertIn("--gray-450: #969696;", css_a)
        self.assertIn("rgba(255,255,255,.38)", css_a)
        self.assertIn("0 0 0 4px var(--gray-50)", css_a)
        self.assertEqual(b["primitive"]["gray"]["450"]["$value"], "#8d8d8d")
        self.assertEqual(b["primitive"]["gray"]["500"]["$value"], "#808080")
        self.assertEqual(b["primitive"]["gray"]["550"]["$value"], "#6b6b6b")
        self.assertEqual(b["role"]["focus"]["ring"]["$type"], "border")
        self.assertEqual(b["role"]["focus"]["ring"]["$value"],
                         {"color": "{primitive.gray.0}", "width": "2px", "style": "solid"})
        self.assertIn("--focus-ring: 2px solid var(--gray-0);", build_css(b))
        self.assertEqual(c["primitive"]["gray"]["500"]["$value"], "#6B6B74")
        self.assertEqual(c["primitive"]["gray"]["400"]["$value"], "#8A8A93")
        self.assertEqual(d["primitive"]["gray"]["600"]["$value"], "#585E66")
        self.assertEqual(d["primitive"]["amber"]["700"]["$value"], "#946016")

    def test_fonts_are_roles_with_fallback(self):
        for f in "abcd":
            raw = (PRESETS / f"famille-{f}.tokens.json").read_text(encoding="utf-8").lower()
            self.assertNotIn("archivo", raw)
            self.assertNotIn("geist", raw)
            fam = preset(f)["type"]["family"]
            for role in ("display", "ui", "mono"):
                self.assertEqual(fam[role]["$type"], "fontFamily")
                self.assertEqual(fam[role]["$value"][0], "<à choisir>")
                self.assertIn(fam[role]["$value"][-1], ("sans-serif", "monospace"))

    def test_forbidden_skipped_by_matrix(self):
        a = preset("a")
        self.assertFalse([m for m in contrast_matrix(a) if m["text"] == "text.muted" and m["surface"] == "active"])
        a["$extensions"]["kosmos"]["forbidden"] = {}
        row = [m for m in contrast_matrix(a) if m["text"] == "text.muted" and m["surface"] == "active"][0]
        self.assertFalse(row["ok"])          # 4,49 sur #333 : sans l'interdit, le test échouerait

    def test_forbidden_requires_reason(self):
        for f in "abc":
            for entry in preset(f)["$extensions"]["kosmos"]["forbidden"].values():
                self.assertTrue(entry["raison"].strip())
        a = preset("a")
        a["$extensions"]["kosmos"]["forbidden"]["text.muted"].pop("raison")
        self.assertTrue(any("raison" in e for e in validate(a)))
        a["$extensions"]["kosmos"]["forbidden"]["text.muted"]["raison"] = "  "
        self.assertTrue(any("raison" in e for e in validate(a)))

    def test_matrix_requires_kosmos_extension(self):
        with self.assertRaises(ValueError) as cm:
            contrast_matrix({"role": {}})
        self.assertIn("$extensions.kosmos", str(cm.exception))

    def test_forbidden_gray_not_used_as_text(self):
        c, d = preset("c"), preset("d")
        self.assertNotIn("#A1A1AA", [v["$value"].upper() for v in c["primitive"]["gray"].values()])
        self.assertNotIn("#7A8189", [v["$value"].upper() for v in d["primitive"]["gray"].values()])

    def test_matrix_fails_on_weak_role(self):
        a = copy.deepcopy(preset("a"))
        a["primitive"]["gray"]["450"]["$value"] = "#6b6b6b"
        self.assertTrue([m for m in contrast_matrix(a) if not m["ok"]])

    def test_css_two_layers_and_reduced_motion(self):
        css = build_css(load(PRESETS / "famille-a.tokens.json"))
        self.assertIn("--color-text-muted: var(--", css)
        self.assertIn("prefers-reduced-motion: reduce", css); self.assertIn("--dur-2:1ms", css.replace(" ", ""))
        self.assertIn("couche 1", css.lower()); self.assertIn("couche 2", css.lower())
        for name in ("--gray-900:", "--color-surface-page:", "--type-size-14:", "--radius-card:", "--dur-2:",
                     "--ease-out:", "--bp-mobile:"):
            self.assertIn(name, css)
        layer1, layer2 = css.split("Couche 2")
        self.assertNotIn("var(", layer1)       # la couche 1 ne contient que des valeurs brutes
        self.assertIn("cubic-bezier(", css)
        self.assertIn('"<à choisir>", system-ui, sans-serif', css)

    def test_tailwind_no_duplicate_values(self):
        tw = build_tailwind(load(PRESETS / "famille-c.tokens.json"))
        self.assertNotRegex(tw, r"#[0-9a-fA-F]{6}")
        self.assertIn("@theme inline {", tw)
        self.assertIn("--color-surface-page: var(--color-surface-page);", tw)

    def test_swift_kotlin(self):
        t = load(PRESETS / "famille-b.tokens.json")
        self.assertIn("enum KosmosTheme", build_swift(t)); self.assertIn("Color(0xFF", build_kotlin(t))

    def test_swift_kotlin_details(self):
        a = preset("a")
        a["type"]["size"]["12-5"] = {"$type": "dimension", "$value": "12.5px"}     # clé fractionnaire (DTCG)
        sw, kt = build_swift(a), build_kotlin(a, package="app.theme")
        self.assertIn("static let textMuted = Color(red: 0.5882, green: 0.5882, blue: 0.5882, opacity: 1.00)", sw)
        self.assertIn("static let radiusCard: CGFloat = 24", sw)
        self.assertIn("static let typeSize12_5: CGFloat = 12.5", sw)
        self.assertIn("static let motionDur2: Double = 0.16", sw)
        self.assertIn("package app.theme", kt)
        self.assertIn("val textMuted = Color(0xFF969696)", kt)
        self.assertIn("val borderField = Color(0x61FFFFFF)", kt)       # alpha .38 -> 0x61
        self.assertIn("val radiusCard = 24.dp", kt)
        d = build_swift(preset("d"), name="Papier")
        self.assertIn("enum Papier", d)
        self.assertNotIn("clamp", d)                                    # valeurs fluides non converties

    # --- I4 : DTCG conforme (2 couches, composites structurés) ---------------------------------------------------

    def test_empty_set_refused(self):
        errs = validate({})
        self.assertTrue(errs)
        self.assertTrue(any("vide" in e for e in errs))

    def test_two_layers_required(self):
        only_role = {"role": {"text": {"x": {"$type": "color", "$value": "#000000"}}}}
        self.assertTrue(any("primitive" in e for e in validate(only_role)))
        only_prim = {"primitive": {"gray": {"0": {"$type": "color", "$value": "#000000"}}}}
        self.assertTrue(any("role" in e for e in validate(only_prim)))
        both = {"primitive": {"gray": {"0": {"$type": "color", "$value": "#000000"}}},
                "role": {"text": {"x": {"$type": "color", "$value": "{primitive.gray.0}"}}}}
        self.assertEqual(validate(both), [])

    def test_outline_type_refused(self):
        a = preset("a")
        a["role"]["focus"]["ring"] = {"$type": "outline", "$value": "2px solid #ffffff"}
        self.assertTrue(any("inconnu" in e and "outline" in e for e in validate(a)))

    def test_shadow_string_refused(self):
        a = preset("a")
        a["shadow"]["float"]["$value"] = "0 20px 60px rgba(0,0,0,.6)"
        self.assertTrue(any("shadow.float" in e and "offsetX" in e for e in validate(a)))
        a = preset("a")
        del a["shadow"]["float"]["$value"]["blur"]
        self.assertTrue(any("shadow.float" in e and "blur" in e for e in validate(a)))

    def test_border_structure_checked(self):
        b = preset("b")
        b["role"]["focus"]["ring"]["$value"] = {"color": "{primitive.gray.0}", "width": "2px"}
        self.assertTrue(any("role.focus.ring" in e and "style" in e for e in validate(b)))

    def test_all_shadows_structured(self):
        from design_dtcg import leaves
        for f in "abcd":
            t = preset(f)
            for path, node in leaves(t):
                if node["$type"] in ("shadow", "border"):
                    self.assertNotIsInstance(node["$value"], str, (f, path))
                self.assertNotIn("$extensions", node, (f, path))

    def test_composites_render_like_before(self):
        a, c = preset("a"), preset("c")
        css_a, css_c = build_css(a), build_css(c)
        self.assertIn("--focus-ring: 0 0 0 2px var(--color-surface-page), 0 0 0 4px var(--gray-50);", css_a)
        self.assertIn("--shadow-float: 0 20px 60px rgba(0,0,0,.6);", css_a)
        self.assertIn("--shadow-sm: 0 2px 4px -1px rgba(20,22,31,.06), 0 1px 1px rgba(20,22,31,.03);", css_c)
        self.assertIn("--shadow-button-inset: inset 0 1px 0 rgba(255,255,255,.14);", css_c)
        sw, kt = build_swift(a), build_kotlin(a)
        self.assertIn("struct KosmosShadow", sw)
        self.assertIn("static let shadowFloat = [KosmosShadow(", sw)
        self.assertIn("data class KosmosShadow", kt)
        self.assertIn("val shadowFloat = listOf(KosmosShadow(", kt)
        swb = build_swift(preset("b"))
        self.assertIn("static let focusRing = KosmosBorder(", swb)

    # --- D2 : texte du bouton principal sur l'accent -------------------------------------------------------------

    def test_accent_fg_on_fill_in_matrix(self):
        for f in "abcd":
            rows = [r for r in contrast_matrix(preset(f)) if r["text"] == "accent.fg"]
            self.assertEqual(len(rows), 1, f)
            self.assertEqual(rows[0]["surface"], "accent.fill")
            self.assertGreaterEqual(rows[0]["ratio"], 4.5, f)
        c = preset("c")
        c["primitive"]["blue"]["600"]["$value"] = "#7aa2f7"
        row = [r for r in contrast_matrix(c) if r["text"] == "accent.fg"][0]
        self.assertFalse(row["ok"])


    # --- Tâche 4 : presets A et D conformes à l'ADN ---------------------------------------------------------------

    def _px(self, node):
        return float(str(node["$value"]).replace("px", ""))

    def test_preset_a_adn(self):
        a = preset("a")
        self.assertEqual(validate(a), [])
        sizes = [self._px(v) for k, v in a["type"]["size"].items() if not k.startswith("$")]
        self.assertLessEqual(len(sizes), 10)
        self.assertTrue(all(s == int(s) for s in sizes), sizes)
        self.assertNotIn("12-5", a["type"]["size"])
        weights = sorted(v["$value"] for k, v in a["type"]["weight"].items() if not k.startswith("$"))
        self.assertLessEqual(len(weights), 3)
        self.assertTrue(set(weights) <= {400, 500, 600}, weights)
        space = {self._px(v) for k, v in a["space"].items() if not k.startswith("$")}
        self.assertTrue({4, 24} <= space, space)
        self.assertEqual(a["size"]["measure"]["$type"], "dimension")
        self.assertTrue(600 <= self._px(a["size"]["measure"]) <= 760)      # ≈ 68ch
        lh = a["font"]["line-height"]
        for role in ("body", "heading"):
            self.assertEqual(lh[role]["$type"], "number")
            self.assertTrue(1 <= lh[role]["$value"] <= 2)
        controls = {self._px(v) for k, v in a["size"]["control"].items() if not k.startswith("$")}
        self.assertTrue({40, 44} <= controls, controls)

    def test_preset_d_adn(self):
        d = preset("d")
        self.assertEqual(validate(d), [])
        durs = [d["motion"]["dur-%d" % i]["$value"] for i in range(1, 5)]
        self.assertEqual(durs, ["160ms", "240ms", "320ms", "420ms"])
        fixed = [self._px(v) for k, v in d["type"]["size"].items()
                 if not k.startswith("$") and str(v["$value"]).endswith("px")]
        self.assertEqual(min(fixed), 12)
        self.assertEqual(d["breakpoint"]["mobile"]["$value"], "768px")

    # --- Rust : theme.rs -----------------------------------------------------------------------------------------

    def test_build_rust_target(self):
        for f in "abcd":
            t = preset(f)
            rs = build_rust(t)
            consts = re.findall(r"^pub const ([A-Z][A-Z0-9_]*): ([^=]+?) = ", rs, re.M)
            names = [n for n, _ in consts]
            self.assertEqual(len(names), len(set(names)), "noms uniques " + f)
            self.assertEqual(len(consts), len(re.findall(r"^pub const ", rs, re.M)), "tout en SCREAMING_SNAKE_CASE")
            types = dict(consts)
            for path, node in leaves(t):
                if path[0] == "role" and node["$type"] == "color":
                    self.assertEqual(types.get("_".join(p.replace("-", "_") for p in path[1:]).upper()), "Rgba", path)
                elif path[0] in ("type", "space", "radius") and node["$type"] == "dimension" \
                        and str(node["$value"]).endswith("px"):
                    self.assertEqual(types.get("_".join(p.replace("-", "_").replace(".", "_") for p in path).upper()),
                                     "f32", path)
                elif path[0] == "motion" and node["$type"] == "duration":
                    self.assertEqual(types.get("_".join(p.replace("-", "_") for p in path).upper() + "_MS"), "u32", path)
            self.assertIn("SURFACE_PAGE", names)
            self.assertIn("SPACE_8", names)
            self.assertIn("RADIUS_CARD", names)
            self.assertIn("MOTION_DUR_1_MS", names)
            self.assertEqual(validate(t), [])                  # générer ne change rien aux jetons
        self.assertIn("pub const SPACE_8: f32 = 8.0;", build_rust(preset("a")))
        self.assertIn("pub const MOTION_DUR_1_MS: u32 = 120;", build_rust(preset("a")))

    def test_build_rust_names_stay_unique_on_collision(self):
        t = copy.deepcopy(preset("a"))
        t["role"]["space"] = {"8": {"$type": "color", "$value": "#ffffff"}}   # ROLE space.8 et space.8 -> SPACE_8
        rs = build_rust(t)
        names = re.findall(r"^pub const ([A-Z][A-Z0-9_]*):", rs, re.M)
        self.assertEqual(len(names), len(set(names)), [n for n in names if names.count(n) > 1])
        self.assertIn("SPACE_8", names)
        self.assertIn("SPACE_8_2", names)
        self.assertIn("pub const SPACE_8: Rgba", rs)

    def test_build_rust_compiles(self):
        import shutil
        rustc = shutil.which("rustc")
        if not rustc:
            self.skipTest("rustc absent : compilation non vérifiée")
        with tempfile.TemporaryDirectory() as d:
            for f in "abcd":
                src = Path(d) / ("theme_%s.rs" % f)
                src.write_text(build_rust(preset(f)), encoding="utf-8")
                r = subprocess.run([rustc, "--crate-type", "lib", "--edition", "2021", "--out-dir", d, str(src)],
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
