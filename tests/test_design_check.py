#!/usr/bin/env python3
"""Tests : règles d'audit design (design_check). Stdlib uniquement.

    python tests/test_design_check.py
"""
import re
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from design_check import check_all, check_computed, check_files, motion_var_report, pair_report  # noqa: E402
from design_dtcg import build_css, load  # noqa: E402
from design_tokens import scan_styles  # noqa: E402

PRESET_A = ROOT / "templates" / "design" / "presets" / "famille-a.tokens.json"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


class TestDesignCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, tmp, ignore_errors=True)
        cls.broken, cls.clean, cls.geist_only, cls.misc = (tmp / n for n in ("broken", "clean", "geist", "misc"))
        write(cls.broken / "index.html",
              '<!doctype html>\n<html>\n<head><meta name="viewport" content="width=device-width, user-scalable=no">'
              '</head>\n<body>\n<img src=a.png>\n<div onClick="go()">Aller</div>\n</body>\n</html>\n')
        write(cls.broken / "style.css",
              "a { outline:none; transition: all .6s; font-family: Inter, sans-serif;\n"
              "  background: linear-gradient(#7c3aed, #06b6d4); font-size: 10px; color: var(--ghost); }\n")
        write(cls.broken / "écran.css", "/* écran */\r\na { color: #222; }\r\nb { outline: none; }\r\n")

        css = build_css(load(PRESET_A))
        write(cls.clean / "tokens" / "tokens.css", css)
        write(cls.clean / "index.html",
              '<!doctype html>\n<html lang="fr">\n<head><meta name="viewport" content="width=device-width">'
              "<style>:focus-visible { box-shadow: var(--focus-ring); }\n"
              "@media (prefers-reduced-motion: reduce) { * { transition: none; } }</style></head>\n"
              '<body><button type="button">Valider</button></body>\n</html>\n')

        write(cls.geist_only / "a.css", "body { font-family: 'Geist', system-ui, sans-serif; }\n")

        write(cls.misc / "a.css",
              ".ok { color: var(--x, #333); }\n"
              ".low { color: #999; background: #fff; }\n"
              ".glow { box-shadow: 0 0 40px #8b5cf6; }\n.soft { box-shadow: 0 1px 2px rgba(0,0,0,.2); }\n"
              ".bounce { transition: transform 200ms cubic-bezier(.34,1.56,.64,1); }\n"
              ".layout { transition: width 200ms ease; }\n.zero { transform: scale(0); }\n"
              ".tag { font-size: 11px; text-transform: uppercase; letter-spacing: .08em; }\n"
              ".blue { background: linear-gradient(#1d4ed8, #0ea5e9); }\n")
        write(cls.misc / "b.html",
              '<html lang="fr"><body><button>🚀 Go</button><input type="email" id="e">\n'
              '<label for="p">Mot</label><input id="p" type="text"><input aria-label="x" type="password" autocomplete="off">\n'
              "<div role=\"button\" onClick=\"x()\">ok</div></body></html>\n")

    def ids(self, root, fn=check_all):
        return {f.rule for f in fn(root)}

    def test_broken_fixture_rules(self):
        ids = self.ids(self.broken)
        for r in ("A11Y-ZOOM", "A11Y-IMG-ALT", "A11Y-DIV-CLICK", "A11Y-LANG", "A11Y-OUTLINE", "MOTION-ALL",
                  "MOTION-LONG", "SLOP-FONT", "SLOP-VIOLET-GRADIENT", "G09-SMALL", "G05-UNDEFINED", "G03-FOCUS"):
            self.assertIn(r, ids)

    def test_clean_fixture_has_no_blocker(self):
        self.assertEqual([f for f in check_all(self.clean) if f.level == "❌"], [])

    def test_clean_fixture_with_tokens_has_no_blocker(self):
        self.assertEqual([f for f in check_all(self.clean, PRESET_A) if f.level == "❌"], [])

    def test_sorted_blockers_first(self):
        levels = [f.level for f in check_all(self.broken)]
        self.assertEqual(levels, sorted(levels, key=lambda lv: 0 if lv == "❌" else 1))

    def test_crlf_and_accents_location(self):          # point d'attention 5
        f = next(f for f in check_all(self.broken) if f.where.startswith("écran.css"))
        self.assertEqual(f.where, "écran.css:3")

    def test_geist_is_not_slop(self):
        self.assertNotIn("SLOP-FONT", self.ids(self.geist_only, check_files))

    def test_pair_contrast_without_tokens(self):
        f = next(f for f in check_all(self.misc) if f.rule == "G01-CONTRAST")
        self.assertEqual(f.level, "❌")
        self.assertIn("#999999", f.message)
        self.assertIn("#ffffff", f.message)
        self.assertEqual(f.where, "a.css:2")

    def test_fallback_var_is_not_undefined(self):
        s = scan_styles(self.misc)
        self.assertIn("--x", s["undefined_vars"])
        self.assertNotIn("G05-UNDEFINED", {f.rule for f in check_computed(s, None, self.misc)})

    def test_token_contrast_failure_is_blocker(self):
        tokens = load(PRESET_A)
        tokens["role"]["text"]["muted"]["$value"] = "#222222"
        tokens["role"]["border"]["field"]["$value"] = "#111111"
        found = {f.rule for f in check_computed(scan_styles(self.clean), tokens, self.clean)}
        self.assertTrue({"G01-CONTRAST", "G02-FIELD"} <= found)

    def test_slop_and_motion_rules(self):
        by_rule = {}
        for f in check_files(self.misc):
            by_rule.setdefault(f.rule, []).append(f.where)
        self.assertEqual(by_rule["SLOP-GLOW"], ["a.css:3"])          # l'ombre douce n'est pas signalée
        self.assertEqual(by_rule["SLOP-BOUNCE"], ["a.css:5"])
        self.assertEqual(by_rule["MOTION-LAYOUT"], ["a.css:6"])
        self.assertEqual(by_rule["MOTION-SCALE0"], ["a.css:7"])
        self.assertNotIn("SLOP-VIOLET-GRADIENT", by_rule)            # bleu/cyan : hors 270-330°
        self.assertIn("SLOP-EMOJI-ICON", by_rule)

    def test_small_text_exemption_for_tracked_caps(self):
        self.assertNotIn("a.css:8", {f.where for f in check_all(self.misc) if f.rule == "G09-SMALL"})

    def test_label_and_autocomplete(self):
        found = {(f.rule, f.where) for f in check_files(self.misc)}
        self.assertIn(("A11Y-AUTOCOMPLETE", "b.html:1"), found)
        self.assertIn(("A11Y-LABEL", "b.html:1"), found)               # l'email n'a ni label ni aria-label
        self.assertNotIn(("A11Y-LABEL", "b.html:2"), found)
        self.assertFalse([f for f in check_files(self.misc) if f.rule == "A11Y-DIV-CLICK"])

    def test_tailwind_focus_visible_is_accepted(self):
        d = self.misc.parent / "tw"
        write(d / "App.jsx", 'export const A = () => <button className="focus-visible:ring-2">Ok</button>;\n')
        self.assertNotIn("G03-FOCUS", self.ids(d))

    def test_focus_outline_pointing_to_shadow_is_blocker(self):     # C1
        d = self.misc.parent / "focus-shadow"
        write(d / "a.css", ":root { --focus-ring: 0 0 0 2px #fff, 0 0 0 4px #000; }\n"
              ":focus-visible { outline: var(--focus-ring); }\n")
        write(d / "index.html", '<html lang="fr"><body><button>Ok</button></body></html>\n')
        found = [f for f in check_all(d) if f.rule == "G03-FOCUS"]
        self.assertTrue(found)
        self.assertIn("--focus-ring", found[0].message)
        ok = self.misc.parent / "focus-outline"
        write(ok / "a.css", ":root { --focus-ring: 2px solid #000; }\n:focus-visible { outline: var(--focus-ring); }\n")
        write(ok / "index.html", '<html lang="fr"><body><button>Ok</button></body></html>\n')
        self.assertNotIn("G03-FOCUS", self.ids(ok))
        sh = self.misc.parent / "focus-box"
        write(sh / "a.css", ":root { --focus-ring: 0 0 0 2px #fff, 0 0 0 4px #000; }\n"
              ":focus-visible { box-shadow: var(--focus-ring); outline: 2px solid transparent; }\n")
        write(sh / "index.html", '<html lang="fr"><body><button>Ok</button></body></html>\n')
        self.assertNotIn("G03-FOCUS", self.ids(sh))

    def test_img_alt_after_arrow_function(self):
        d = self.misc.parent / "img"
        write(d / "a.jsx", 'const a = <img onLoad={() => x()} alt="y"/>;\nconst b = <img onLoad={() => x()} />;\n')
        self.assertEqual([f.where for f in check_files(d) if f.rule == "A11Y-IMG-ALT"], ["a.jsx:2"])

    def test_oklch_gradient_is_violet(self):
        d = self.misc.parent / "ok"
        write(d / "a.css", "a { background: linear-gradient(oklch(0.5 0.25 295), #fff); }\n")
        self.assertIn("SLOP-VIOLET-GRADIENT", self.ids(d, check_files))

    def test_unclosed_tags_stay_fast(self):
        d = self.misc.parent / "perf"
        write(d / "a.html", "<button class=x>" * 5000 + "\n<img " * 2000)
        t = time.time()
        check_files(d)
        self.assertLess(time.time() - t, 2)

    def test_half_pixel_only(self):
        only_a = [f for f in check_computed({"font_sizes_px": [{"value": 14.4, "count": 1}]}) if f.rule == "G08-SCALE"]
        half = [f for f in check_computed({"font_sizes_px": [{"value": 13.5, "count": 1}]}) if f.rule == "G08-SCALE"]
        self.assertEqual(only_a, [])
        self.assertEqual(len(half), 1)


    def test_weights_threshold_matches_spec(self):              # mineur : ADN E2, ≤ 3 graisses UI
        three = {"font_weights": [{"value": w, "count": 1} for w in (400, 500, 600)]}
        four = {"font_weights": [{"value": w, "count": 1} for w in (400, 500, 600, 700)]}
        self.assertFalse([f for f in check_computed(three) if f.rule == "G08-SCALE"])
        g08 = [f for f in check_computed(four) if f.rule == "G08-SCALE"]
        self.assertTrue(g08)
        self.assertIn("max 3", g08[0].message)

    # --- contraste résolu par la cascade ---------------------------------------------------------------------------

    def project(self, name, css):
        d = self.misc.parent / ("cascade-" + name)
        write(d / "a.css", css)
        return d

    def g01(self, d):
        return [f for f in check_all(d) if f.rule == "G01-CONTRAST"]

    def report(self, d):
        return pair_report(d, scan_styles(d).get("vars_defined", {}))

    def ratio(self, f):
        return float(re.search(r"Contraste ([\d.]+):1", f.message).group(1))

    def site(self, name, css, html):
        d = self.project(name, css)
        write(d / "index.html", html)
        return d

    def test_contrast_from_page_background(self):
        css = "body { background: #fff; }\n.muted { color: #c8c8c8; }\n"
        d = self.site("page", css, '<html>\n<body>\n<p class="muted">note</p>\n</body>\n</html>\n')
        found = self.g01(d)
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0].level, "❌")
        self.assertEqual(found[0].where, "a.css:2")
        self.assertAlmostEqual(self.ratio(found[0]), 1.7, delta=0.06)
        self.assertNotIn("fond supposé", found[0].message)    # fond de page déclaré : vraie mesure
        self.assertEqual(self.report(d)["presumed"], 0)

    def test_contrast_from_ancestor_selector(self):
        d = self.project("ancestor", ".footer { background: #0A3161; }\n.footer .links a { color: #1a2a40; }\n")
        found = self.g01(d)
        self.assertEqual(len(found), 1, found)
        self.assertIn("#0a3161", found[0].message)
        self.assertEqual(found[0].where, "a.css:2")

    def test_contrast_alpha_text(self):
        d = self.project("alpha", ".footer { background: #0A3161; }\n.footer p { color: rgba(255,255,255,.45); }\n")
        found = self.g01(d)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(3.5 <= self.ratio(found[0]) <= 3.9, found[0].message)

    def test_contrast_unresolved_counts(self):
        d = self.project("dark", ":root { color-scheme: dark; }\n.x { color: #777; }\n")
        self.assertEqual(self.report(d)["unresolved"], 1)
        self.assertEqual(self.g01(d), [])

    def test_contrast_presumed_white(self):
        d = self.site("white", ".x { color: #bbb; }\n", '<body><span class="x">a</span></body>\n')
        found = self.g01(d)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].message.endswith("(fond supposé : page)"), found[0].message)
        self.assertEqual(self.report(d)["presumed"], 1)

    def test_disabled_exempt(self):
        d = self.project("disabled", "button:disabled { color: #ccc; background: #eee; }\n")
        self.assertEqual(self.g01(d), [])
        self.assertEqual(self.report(d)["measured"], 0)
        link = self.project("disabled-link", ".disabled-link { color: #ccc; background: #eee; }\n")
        self.assertEqual(len(self.g01(link)), 1)                   # .disabled-link n'est pas un état désactivé

    def test_same_element_backgrounds_are_not_stacked(self):
        hover = self.site("hover", ".btn { background: #000; color: #fff; }\n"
                          ".btn:hover { background: rgba(255,255,255,.1); color: #fff; }\n",
                          '<body><button class="btn">Ok</button></body>\n')
        found = self.g01(hover)
        self.assertEqual(len(found), 1, found)                      # le fond du survol remplace celui de .btn
        self.assertEqual(found[0].where, "a.css:2")
        twice = self.site("overlay", ".x { background: rgba(0,0,0,.5); }\n"
                          ".x { color: #777; background: rgba(0,0,0,.5); }\n", '<body><p class="x">a</p></body>\n')
        found = self.g01(twice)
        self.assertEqual(len(found), 1, found)
        self.assertIn("le fond #808080", found[0].message)        # une seule couche, pas deux

    def test_unreadable_text_colour_is_unresolved(self):
        d = self.project("scss-var", ".f { color: $text; }\n.g { color: var(--absente); }\n"
                         ".h { color: inherit; }\n.i { color: currentColor; }\n.j { color: transparent; }\n")
        r = self.report(d)
        self.assertEqual((r["unresolved"], r["measured"]), (2, 0))
        one = self.project("scss-var-1", ".f { color: $text; }\n")
        self.assertEqual(self.report(one)["unresolved"], 1)

    # --- fond posé par un ancêtre HTML ------------------------------------------------------------------------------

    def test_html_ancestor_section_inverse(self):
        # Cas « ameliorer/apres » : le formulaire est dans une section sombre posée par une classe de la section.
        css = (":root { --color-surface-inverse: #1c1b19; --color-text-inverse: #ffffff; }\n"
               "body { background: #f4f3f0; color: #1c1b19; }\n"
               ".inverse { background: var(--color-surface-inverse); }\n"
               ".trial label { color: var(--color-text-inverse); }\n")
        html = ('<html>\n<body>\n<section id="essai" class="section inverse">\n<form class="trial">\n'
                '<label for="m">Courriel</label><input id="m">\n</form>\n</section>\n</body>\n</html>\n')
        d = self.site("html-inverse", css, html)
        self.assertEqual(self.g01(d), [])
        r = self.report(d)
        self.assertEqual((r["measured"], r["unresolved"]), (2, 0))       # body et label mesurés

    def test_html_ancestor_footer(self):
        # Cas « reparer/apres » : le texte clair est dans `.footer`, posé sur un enfant de <footer>.
        css = ("body { background: #f4f3f0; }\n.footer { background: #0b3d2e; }\n"
               ".blurb { color: #fff; }\n.footer-wrap { padding: 2rem; }\n")
        html = ('<body>\n<main><p>Texte</p></main>\n<footer class="footer-wrap">\n<div class="footer">\n'
                '<p class="blurb">Notre histoire</p>\n</div>\n</footer>\n</body>\n')
        d = self.site("html-footer", css, html)
        self.assertEqual(self.g01(d), [])
        self.assertEqual(self.report(d)["measured"], 1)

    def test_html_light_text_in_body_stays_blocking(self):
        d = self.site("html-light", "body { background: #fff; }\n.note { color: #ddd; }\n",
                      '<html>\n<body>\n<div>\n<p class="note">Clair sur clair</p>\n</div>\n</body>\n</html>\n')
        found = self.g01(d)
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0].where, "a.css:2")
        self.assertIn("index.html:4", found[0].message)

    def test_html_dark_ancestor_real_ratio(self):
        css = "body { background: #fff; }\n.panel { background: #222; }\n.hint { color: #555; }\n.ok { color: #ddd; }\n"
        html = '<body>\n<div class="panel">\n<p class="hint">a</p>\n<p class="ok">b</p>\n</div>\n</body>\n'
        d = self.site("html-dark", css, html)
        found = self.g01(d)
        self.assertEqual(len(found), 1, found)                     # .hint échoue sur #222, .ok passe
        self.assertIn("le fond #222222", found[0].message)
        self.assertAlmostEqual(self.ratio(found[0]), 2.0, delta=0.15)
        self.assertEqual(found[0].where, "a.css:3")
        self.assertEqual(self.report(d)["measured"], 2)

    def test_html_unmatched_selector_not_verified(self):
        css = "body { background: #f4f3f0; }\n.ghost { color: #fff; }\n"
        d = self.site("html-ghost", css, '<body>\n<p class="autre">a</p>\n</body>\n')
        self.assertEqual(self.g01(d), [])
        r = self.report(d)
        self.assertEqual((r["measured"], r["unresolved"]), (0, 1))
        bare = self.project("no-html", css)                        # aucun HTML : même chose
        self.assertEqual(self.g01(bare), [])
        self.assertEqual(self.report(bare)["unresolved"], 1)
        dark_text = self.project("no-html-dark", "body { background: #fff; }\n.t { color: #222; }\n")
        self.assertEqual(self.report(dark_text)["measured"], 1)    # texte sombre sur page claire : mesuré

    def test_html_nearest_ancestor_wins(self):
        css = (".outer { background: #111; }\n.inner { background: #fafafa; }\n"
               ".t { color: #fff; }\n")
        html = ('<body>\n<div class="outer">\n<p class="t">dehors</p>\n<div class="inner">\n'
                '<p class="t">dedans</p>\n</div>\n</div>\n</body>\n')
        d = self.site("html-nested", css, html)
        found = self.g01(d)
        self.assertEqual(len(found), 1, found)                     # pire des deux éléments
        self.assertIn("le fond #fafafa", found[0].message)
        self.assertIn("index.html:5", found[0].message)

    def test_html_unresolvable_ancestor_not_verified(self):
        css = "body { background: #fff; }\n.hero { background: linear-gradient(#000, #333); }\n.t { color: #fff; }\n"
        d = self.site("html-gradient", css, '<body>\n<div class="hero"><h1 class="t">Titre</h1></div>\n</body>\n')
        self.assertEqual(self.g01(d), [])
        self.assertEqual(self.report(d)["unresolved"], 1)

    def test_html_selector_forms(self):
        css = ("body { background: #fff; }\nsection.dark > .box { background: #000; }\n"
               "#zone .c { color: #fff; }\n")
        html = ('<body>\n<section class="dark" id="zone">\n<div class="box"><span class="c">x</span></div>\n'
                '</section>\n</body>\n')
        d = self.site("html-forms", css, html)
        self.assertEqual(self.g01(d), [])
        self.assertEqual(self.report(d)["measured"], 1)

    def test_html_colour_overridden_on_element(self):
        # `h2` sombre n'est pas mesuré sur la carte sombre : `.dark h2` y remplace sa couleur.
        css = ("body { background: #fff; }\nh2 { color: #1c1b19; }\n.dark { background: #111; }\n"
               ".dark h2 { color: #fff; }\n.pill[aria-current=\"page\"] { color: #fff; background: #000; }\n"
               ".pill { color: #1c1b19; }\n")
        html = ('<body>\n<h2>Clair</h2>\n<div class="dark"><h2>Sombre</h2></div>\n'
                '<a class="pill" aria-current="page">a</a><a class="pill">b</a>\n</body>\n')
        d = self.site("html-override", css, html)
        self.assertEqual(self.g01(d), [])
        self.assertEqual(self.report(d)["unresolved"], 0)

    def test_html_overlay_photo_not_verified(self):
        css = ("body { background: #f4f3f0; }\n.hero { position: relative; }\n"
               ".hero-img { position: absolute; inset: 0; width: 100%; height: 100%; }\n"
               ".hero h1 { color: #fff; }\n.skip { position: absolute; top: -40px; background: #fff; }\n"
               ".note { color: #eee; }\n")
        html = ('<body>\n<a class="skip" href="#m">Aller</a>\n<div class="hero">\n<img class="hero-img" src="a.jpg" '
                'alt="">\n<h1>Titre</h1>\n</div>\n<p class="note">x</p>\n</body>\n')
        d = self.site("html-overlay", css, html)
        found = self.g01(d)
        self.assertEqual([f.where for f in found], ["a.css:6"])       # .note : le lien d'évitement ne couvre rien
        self.assertEqual(self.report(d)["unresolved"], 1)            # titre sur la photo : non vérifié

    def test_html_stylesheet_order(self):
        d = self.project("html-order", "@import url(\"tokens/base.css\");\n.dark { background: #111; }\n"
                         ".label-light { color: #fff; }\n")
        write(d / "tokens" / "base.css", ".label { color: #555; }\n")
        write(d / "index.html", '<head><link rel="stylesheet" href="a.css"></head>\n<body>\n'
                                '<div class="dark"><span class="label label-light">x</span></div>\n</body>\n')
        self.assertEqual(self.g01(d), [])                            # base.css importé avant : .label-light gagne
        self.assertEqual(self.report(d)["unresolved"], 0)
        write(d / "index.html", '<body>\n<div class="dark"><span class="label label-light">x</span></div>\n</body>\n')
        self.assertEqual(self.g01(d), [])                            # ordre inconnu : non vérifié, pas ❌
        self.assertEqual(self.report(d)["unresolved"], 2)            # .label et .label-light

    def files(self, name, files):
        d = self.misc.parent / ("cascade-" + name)
        for rel, text in files.items():
            write(d / rel, text)
        return d

    def test_html_background_tie_unknown_order(self):
        # Même spécificité dans deux feuilles non liées : l'ordre de lecture des fichiers ne doit rien décider.
        html = '<body><div class="card"><p class="t">x</p></div></body>\n'
        for name, a, b in (("dark-first", "#111", "#fff"), ("light-first", "#fff", "#111")):
            d = self.files("tie-" + name, {"a.css": ".card { background: %s; }\n" % a,
                                          "b.css": ".card { background: %s; }\n.t { color: #eee; }\n" % b,
                                          "index.html": html})
            self.assertEqual(self.g01(d), [], name)
            self.assertEqual(self.report(d)["unresolved"], 1, name)
        linked = '<head><link rel="stylesheet" href="%s"><link rel="stylesheet" href="%s"></head>\n' + html
        dark_last = self.files("tie-linked-dark", {"a.css": ".card { background: #fff; }\n",
                                                   "b.css": ".card { background: #111; }\n.t { color: #eee; }\n",
                                                   "index.html": linked % ("a.css", "b.css")})
        self.assertEqual(self.g01(dark_last), [])                       # b.css chargé après : #111 gagne
        self.assertEqual(self.report(dark_last)["measured"], 1)
        light_last = self.files("tie-linked-light", {"a.css": ".card { background: #fff; }\n",
                                                     "b.css": ".card { background: #111; }\n.t { color: #eee; }\n",
                                                     "index.html": linked % ("b.css", "a.css")})
        self.assertEqual(len(self.g01(light_last)), 1)                  # a.css chargé après : #fff gagne

    def test_html_position_tie_unknown_order(self):
        html = '<body><div class="hero"><div class="ov"></div><p class="t">x</p></div></body>\n'
        files = {"a.css": ".ov { position: absolute; inset: 0; background: #000; }\n",
                 "b.css": ".ov { position: static; }\n.hero { background: #fff; }\n.t { color: #222; }\n"}
        d = self.files("pos-tie", dict(files, **{"index.html": html}))
        self.assertEqual(self.report(d)["unresolved"], 1)               # calque ou pas : ordre inconnu
        known = self.files("pos-linked", dict(files, **{"index.html": '<link rel="stylesheet" href="a.css">'
                                                        '<link rel="stylesheet" href="b.css">\n' + html}))
        r = self.report(known)
        self.assertEqual((r["measured"], r["unresolved"]), (1, 0))      # static gagne : pas de calque

    def test_html_inline_background(self):
        css = "body { background: #fff; }\n.t { color: #eee; }\n"
        d = self.site("inline-bg", css, '<body><div style="background:#111"><p class="t">x</p></div></body>\n')
        self.assertEqual(self.g01(d), [])
        self.assertEqual(self.report(d)["measured"], 1)
        img = self.site("inline-img", css,
                        '<body><div style="background: url(a.jpg) center"><p class="t">x</p></div></body>\n')
        self.assertEqual(self.g01(img), [])
        self.assertEqual(self.report(img)["unresolved"], 1)
        light = self.site("inline-light", css,
                          '<body><div class="x" style="background-color: #fafafa"><p class="t">x</p></div></body>\n')
        self.assertEqual(len(self.g01(light)), 1)                       # vraie mesure sur le fond en ligne

    def test_html_inline_text_colour(self):
        css = "body { background: #111; }\n.t { color: #222; }\n"
        d = self.site("inline-fg", css, '<body><p class="t" style="color: #fff">x</p></body>\n')
        self.assertEqual(self.g01(d), [])                               # la couleur en ligne remplace .t
        self.assertEqual(self.report(d)["measured"], 0)
        both = self.site("inline-fg-both", css,
                         '<body><p class="t" style="color: #fff">x</p><p class="t">y</p></body>\n')
        self.assertEqual(len(self.g01(both)), 1)                        # le second élément montre bien .t

    def test_html_large_page_is_fast(self):
        css = ["body { background: #fff; }\n"]
        for k in range(250):
            css.append(".s%d .c%d p { color: #%06x; }\n" % (k % 20, k, (k * 2654435) % 0xFFFFFF))
            css.append(".b%d { background: #%06x; }\n" % (k, (k * 40503) % 0xFFFFFF))
        html = ["<body>\n"]
        for s in range(20):
            html.append('<section class="s%d">\n' % s)
            for k in range(125):
                html.append('<div class="c%d b%d"><div><p>t</p><span>u</span></div></div>\n'
                            % ((s * 125 + k) % 250, (s * 7 + k) % 250))
            html.append("</section>\n")
        d = self.files("large", {"a.css": "".join(css), "index.html": "".join(html) + "</body>\n"})
        started = time.perf_counter()
        r = self.report(d)
        self.assertLess(time.perf_counter() - started, 5.0)
        self.assertGreater(r["measured"] + r["unresolved"], 0)
        # L'index et les mémos ne changent pas le résultat : même chose qu'en testant chaque élément sans cache.
        import design_check
        dom = design_check._Dom

        def brute(self, node, parts, k=None):
            k = len(parts) - 1 if k is None else k
            comb, c = parts[k]
            if not design_check._compound_ok(node, c):
                return False
            if k == 0:
                return True
            p = node.parent
            if comb == ">":
                return p is not None and brute(self, p, parts, k - 1)
            while p is not None:
                if brute(self, p, parts, k - 1):
                    return True
                p = p.parent
            return False

        small = self.files("large-small", {"a.css": "".join(css[:121]),
                                           "index.html": "".join(html[:200]) + "</section></body>\n"})
        fast = self.report(small)
        with mock.patch.object(dom, "matches", brute), \
                mock.patch.object(dom, "select", lambda self, parts: [n for n in self.nodes if brute(self, n, parts)]):
            slow = self.report(small)
        self.assertEqual({k: v for k, v in fast.items() if k != "findings"},
                         {k: v for k, v in slow.items() if k != "findings"})
        self.assertEqual([f.message for f in fast["findings"]], [f.message for f in slow["findings"]])

    # --- mesures à travers var(), durées en tokens, faux positifs -----------------------------------------------

    def found(self, d, rule):
        return [f for f in check_all(d) if f.rule == rule]

    def test_motion_long_token(self):
        d = self.project("motion-token", ":root { --dur-fast: 800ms; }\n"
                         ".b { transition: opacity var(--dur-fast) ease; }\n")
        found = self.found(d, "MOTION-LONG")
        self.assertEqual([(f.level, f.where) for f in found], [("⚠️", "a.css:2")])
        hard = self.project("motion-hard", ".b { transition: opacity 800ms ease; }\n")
        self.assertEqual(len(self.found(hard, "MOTION-LONG")), 1)          # pas de double constat
        short = self.project("motion-short", ":root { --d: 200ms; }\n.b { transition: opacity var(--d) ease; }\n")
        self.assertEqual(self.found(short, "MOTION-LONG"), [])

    def test_motion_long_token_modal_ok(self):
        d = self.project("motion-modal", ":root { --dur-fast: 800ms; }\n"
                         ".modal { transition: opacity var(--dur-fast) ease; }\n")
        self.assertEqual(self.found(d, "MOTION-LONG"), [])

    def test_small_text_via_var(self):
        d = self.project("small-var", ":root { --fs-xs: 10px; }\n.t { font-size: var(--fs-xs); }\n")
        found = self.found(d, "G09-SMALL")
        self.assertEqual([f.where for f in found], ["a.css:2"])

    def test_small_text_em_skipped(self):
        d = self.project("small-em", ".t { font-size: .7em; }\n")
        self.assertEqual(self.found(d, "G09-SMALL"), [])

    def test_label_in_comment_ignored(self):
        d = self.misc.parent / "label-comment"
        write(d / "a.jsx", "export const A = () => null; /* @replaces <input> */\n")
        write(d / "b.html", '<html lang="fr"><body>\n<!-- <input> -->\n<!-- <input type="email"> -->\n</body></html>\n')
        ids = {f.rule for f in check_files(d)}
        self.assertNotIn("A11Y-LABEL", ids)
        self.assertNotIn("A11Y-AUTOCOMPLETE", ids)
        live = self.misc.parent / "label-live"
        write(live / "b.html", '<html lang="fr"><body>\n<!-- note -->\n<input>\n</body></html>\n')
        self.assertEqual([f.where for f in check_files(live) if f.rule == "A11Y-LABEL"], ["b.html:3"])

    def test_linear_allowed_on_loader(self):
        d = self.project("loader", ".spinner { animation: spin 1s linear infinite; }\n"
                         "@keyframes spin { to { transform: rotate(360deg); } }\n")
        found = [f for f in check_all(d) if f.rule == "MOTION-LONG" or "linear" in f.message]
        self.assertEqual(found, [])
        once = self.project("loader-once", ".spinner { animation: spin 1s linear; }\n")
        self.assertEqual(len(self.found(once, "MOTION-LONG")), 1)          # finie : pas exemptée
        card = self.project("card-infinite", ".card { animation: pulse 1s ease infinite; }\n")
        self.assertEqual(len(self.found(card, "MOTION-LONG")), 1)          # autre sélecteur : pas exempté

    def test_js_glob_string_is_not_a_comment(self):
        d = self.misc.parent / "js-glob"
        write(d / "a.jsx", 'const g = "src/**/*.js"; <input type="email">\n')
        self.assertIn("A11Y-AUTOCOMPLETE", {f.rule for f in check_files(d)})
        far = self.misc.parent / "js-glob-far"
        write(far / "a.jsx", 'const g = "src/*.js";\n<input type="email">\nconst h = 1; /* fin */\n'
                             '{/* <input type="email"> */}\n')
        found = [f.where for f in check_files(far) if f.rule == "A11Y-AUTOCOMPLETE"]
        self.assertEqual(found, ["a.jsx:2"])                       # le commentaire JSX {/* */} est blanchi

    def test_js_function_name_is_not_a_selector(self):
        d = self.misc.parent / "js-spinner"
        write(d / "a.jsx", 'function Spinner() { return <div style={{transition: "opacity 900ms"}} /> }\n')
        self.assertEqual(len([f for f in check_files(d) if f.rule == "MOTION-LONG"]), 1)
        obj = self.misc.parent / "js-spinner-obj"
        write(obj / "a.js", 'const styles = { spinner: { animation: "spin 900ms linear infinite" } };\n')
        self.assertEqual(len([f for f in check_files(obj) if f.rule == "MOTION-LONG"]), 1)
        html = self.misc.parent / "html-spinner"
        write(html / "a.html", "<style>\n.spinner { animation: spin 1s linear infinite; }\n</style>\n"
                               '<div class="spinner" style="animation: spin 1s linear infinite"></div>\n')
        self.assertEqual([f.where for f in check_files(html) if f.rule == "MOTION-LONG"], ["a.html:4"])

    def motion(self, name, files):
        d = self.misc.parent / ("motion-var-" + name)
        for rel, text in files.items():
            write(d / rel, text)
        return motion_var_report(d, scan_styles(d)["vars_defined"])

    def test_motion_var_in_js_and_inline_style(self):
        r = self.motion("js", {"t.css": ":root { --slow: 900ms; }\n",
                               "a.jsx": "const B = styled.button`\n  transition: opacity var(--slow) ease;\n`;\n"
                                        'const C = () => <div style={{ transition: "opacity var(--missing)" }} />;\n'})
        self.assertEqual([f.where for f in r["findings"]], ["a.jsx:2"])
        self.assertEqual(r["unresolved"], 1)
        h = self.motion("html", {"t.css": ":root { --slow: 900ms; }\n",
                                 "a.html": '<p>texte</p>\n<div class="spinner" style="animation: spin var(--slow) '
                                           'linear infinite"></div>\n'})
        self.assertEqual([f.where for f in h["findings"]], ["a.html:2"])   # aucune exemption par sélecteur

    def test_motion_var_one_finding_per_line(self):
        r = self.motion("dedup", {"a.css": ":root { --slow: 900ms; }\n"
                                           ".b { transition: opacity var(--slow); animation: f var(--slow); }\n"})
        self.assertEqual([f.where for f in r["findings"]], ["a.css:2"])

    def test_motion_var_duration_slot(self):
        r = self.motion("slot-long", {"a.css": ":root { --slow: 900ms; }\n"
                                               ".b { transition: opacity var(--slow) var(--missing); }\n"})
        self.assertEqual(([f.where for f in r["findings"]], r["unresolved"]), (["a.css:2"], 0))
        easing = self.motion("slot-ease", {"a.css": ".b { transition: opacity 200ms var(--ease-missing); }\n"})
        self.assertEqual((easing["findings"], easing["unresolved"]), ([], 0))
        lost = self.motion("slot-lost", {"a.css": ".b { transition: opacity var(--dur-missing) ease; }\n"})
        self.assertEqual((lost["findings"], lost["unresolved"]), ([], 1))

    def test_outline_var_with_style_ok(self):
        d = self.project("outline-style", ":root { --ring-w: 2px; }\n"
                         ":focus-visible { outline: var(--ring-w) solid transparent; }\n")
        self.assertEqual(self.found(d, "G03-FOCUS"), [])

    # --- Tâche 4 : anti-slop élargi ------------------------------------------------------------------------------

    def _tmp(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        return d

    def test_emoji_all_detected(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><button>\U0001F680 Go</button><h2>✨ Titre</h2>'
                            '<h3>⚡️ Vite</h3><a>\U0001F4C8</a><li>\U0001F512</li></body></html>\n')
        found = [f for f in check_files(d) if f.rule == "SLOP-EMOJI-ICON"]
        self.assertEqual(len(found), 5, found)

    def test_emoji_plain_check_marks_ignored(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><ul><li>\u2713 Export PDF</li><li>\u2714 Partage</li>'
                            '<li>\u2717 Pub</li><li>\u2605 Favori</li><li>\u2606 Note</li><li>\u2718 Non</li>'
                            '</ul></body></html>\n')
        self.assertNotIn("SLOP-EMOJI-ICON", self.ids(d, check_files))

    def test_emoji_sequences_counted_once(self):
        for text in ("\u2714\ufe0f", "\U0001F44D\U0001F3FD", "\U0001F468\u200d\U0001F469\u200d\U0001F467",
                     "\U0001F1EB\U0001F1F7", "\u26a1"):
            d = self._tmp()
            write(d / "i.html", '<html lang="fr"><body><li>%s Texte</li></body></html>\n' % text)
            found = [f for f in check_files(d) if f.rule == "SLOP-EMOJI-ICON"]
            self.assertEqual(len(found), 1, (ascii(text), found))

    def test_emoji_outside_tags_ignored(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><p>\U0001F680 texte</p><abbr>✨</abbr></body></html>\n')
        self.assertNotIn("SLOP-EMOJI-ICON", self.ids(d, check_files))

    def test_gradient_text(self):
        d = self._tmp()
        write(d / "a.css", ".t{background:linear-gradient(90deg,#f0f,#0ff);-webkit-background-clip:text;"
                           "color:transparent}\n.u{background:linear-gradient(#000,#111)}\n")
        found = [f for f in check_all(d) if f.rule == "SLOP-GRADIENT-TEXT"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].where, "a.css:1")
        self.assertEqual(found[0].category, "slop")

    def test_eyebrows_excess(self):
        def page(n):
            d = self._tmp()
            write(d / "p.html", '<html lang="fr"><body>' + "".join(
                '<p class="eyebrow">Sur-titre</p><h2>Titre %d</h2>' % i for i in range(n)) + "</body></html>\n")
            return [f for f in check_all(d) if f.rule == "SLOP-EYEBROWS"]
        self.assertEqual(len(page(4)), 1)
        self.assertEqual(page(2), [])

    def test_reflex_font_documented(self):
        d = self._tmp()
        write(d / "a.css", 'body{font-family:"Space Grotesk", sans-serif}\n')
        self.assertEqual(len([f for f in check_all(d) if f.rule == "SLOP-FONT"]), 1)
        write(d / "DESIGN.md", "# Design\n\nTitres en Space Grotesk 600 (choix de marque).\n")
        self.assertEqual([f for f in check_all(d) if f.rule == "SLOP-FONT"], [])

    def test_reflex_font_documented_in_brand(self):
        d = self._tmp()
        write(d / "a.css", "body{font-family:Inter, sans-serif}\n")
        write(d / "docs" / "design" / "brand.md", "Une interface claire.\n")     # « interface » n'est pas Inter
        self.assertEqual(len([f for f in check_all(d) if f.rule == "SLOP-FONT"]), 1)
        write(d / "docs" / "design" / "brand.md", "Police : Inter (imposée par la charte).\n")
        self.assertEqual([f for f in check_all(d) if f.rule == "SLOP-FONT"], [])


class TestFormControls(unittest.TestCase):
    """Listes déroulantes et curseurs : règles FORM-* (styles qui ne s'appliquent pas)."""

    def _tmp(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        return d

    def form(self, root):
        return [f for f in check_all(root) if f.rule.startswith("FORM-")]

    def rules(self, root):
        return {f.rule: f for f in self.form(root)}

    def test_vendor_mix_blocks(self):
        d = self._tmp()
        write(d / "a.css", "input[type=range] { -webkit-appearance: none; appearance: none; }\n"
                           "input::-webkit-slider-thumb, input::-moz-range-thumb { width: 24px; }\n")
        f = self.rules(d)["FORM-VENDOR-MIX"]
        self.assertEqual(f.level, "❌")
        self.assertEqual(f.where, "a.css:2")
        self.assertIn("séparer les sélecteurs", f.message)

    def test_vendor_mix_track(self):
        d = self._tmp()
        write(d / "a.css", "input::-webkit-slider-runnable-track,\ninput::-moz-range-track { height: 6px; }\n")
        self.assertIn("FORM-VENDOR-MIX", self.rules(d))

    def test_vendor_separated_no_finding(self):
        d = self._tmp()
        write(d / "a.css", "input[type=range] { -webkit-appearance: none; appearance: none; }\n"
                           "input::-webkit-slider-thumb { -webkit-appearance: none; width: 24px; }\n"
                           "input::-moz-range-thumb { width: 24px; }\n")
        self.assertEqual(self.form(d), [])

    def test_picker_mixed_outside_supports_blocks(self):
        d = self._tmp()
        write(d / "a.css", "select, ::picker(select) { appearance: base-select; background: #111; }\n")
        self.assertEqual(self.rules(d)["FORM-VENDOR-MIX"].level, "❌")

    def test_picker_opt_in_only_or_inside_supports_ok(self):
        d = self._tmp()
        write(d / "a.css", "select, ::picker(select) { appearance: base-select; }\n"
                           "@supports (appearance: base-select) {\n"
                           "  select, ::picker(select) { appearance: base-select; border-radius: 8px; }\n}\n"
                           "select { appearance: none; }\n")
        self.assertNotIn("FORM-VENDOR-MIX", self.rules(d))

    def test_webkit_thumb_without_appearance_warns(self):
        d = self._tmp()
        write(d / "a.css", "input::-webkit-slider-thumb { width: 24px; height: 24px; background: #fff; }\n")
        f = self.rules(d)["FORM-RANGE-APPEARANCE"]
        self.assertEqual(f.level, "⚠️")
        self.assertEqual(f.where, "a.css:1")

    def test_webkit_thumb_with_appearance_ok(self):
        for css in ("input[type=range] { appearance: none; }\ninput::-webkit-slider-thumb { width: 24px; }\n",
                    ".vol { -webkit-appearance: none; }\n.vol::-webkit-slider-thumb { width: 24px; }\n",
                    "input::-webkit-slider-thumb { -webkit-appearance: none; width: 24px; }\n"):
            d = self._tmp()
            write(d / "a.css", css)
            self.assertNotIn("FORM-RANGE-APPEARANCE", self.rules(d), css)

    def test_select_html_unstyled_warns(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body>\n<label>Pays <select><option>A</option></select></label>'
                            "</body></html>\n")
        f = self.rules(d)["FORM-SELECT-NATIVE"]
        self.assertEqual(f.level, "⚠️")
        self.assertEqual(f.where, "i.html:2")

    def test_select_jsx_unstyled_warns(self):
        d = self._tmp()
        write(d / "Pays.jsx", "export const Pays = () => (\n  <select name=\"pays\">\n"
                              "    <option>A</option>\n  </select>\n);\n")
        self.assertEqual(self.rules(d)["FORM-SELECT-NATIVE"].where, "Pays.jsx:2")

    def test_select_leptos_view_warns(self):
        d = self._tmp()
        write(d / "src" / "pays.rs", "view! {\n    <select on:change=move |_| ()>\n"
                                     "        <option>\"A\"</option>\n    </select>\n}\n")
        self.assertEqual(self.rules(d)["FORM-SELECT-NATIVE"].where, "src/pays.rs:2")

    def test_select_styled_ok(self):
        for css in ("select { appearance: none; background-color: #111; }\n",
                    "option { background-color: #111; color: #eee; }\n"):
            d = self._tmp()
            write(d / "i.html", '<html lang="fr"><body><select><option>A</option></select></body></html>\n')
            write(d / "a.css", css)
            self.assertNotIn("FORM-SELECT-NATIVE", self.rules(d), css)

    def test_range_unstyled_warns_and_accent_ok(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><input type="range" aria-label="Volume"></body></html>\n')
        self.assertEqual(self.rules(d)["FORM-RANGE-NATIVE"].level, "⚠️")
        write(d / "a.css", "input { accent-color: #0a7; }\n")
        self.assertNotIn("FORM-RANGE-NATIVE", self.rules(d))

    def test_dark_page_select_without_color_scheme_warns(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><select aria-label="Pays"><option>A</option></select>'
                            "</body></html>\n")
        write(d / "a.css", ":root { --bg: #0b0b0b; }\nbody { background: var(--bg); color: #eee; }\n"
                           "select { appearance: none; }\n")
        f = self.rules(d)["FORM-COLOR-SCHEME"]
        self.assertEqual(f.level, "⚠️")
        self.assertEqual(f.where, "i.html:1")
        write(d / "a.css", ":root { --bg: #0b0b0b; color-scheme: light dark; }\n"
                           "body { background: var(--bg); color: #eee; }\nselect { appearance: none; }\n")
        self.assertIn("FORM-COLOR-SCHEME", self.rules(d))       # light dark : clair si le système est clair
        write(d / "a.css", ":root { --bg: #0b0b0b; color-scheme: dark; }\n"
                           "body { background: var(--bg); color: #eee; }\nselect { appearance: none; }\n")
        self.assertNotIn("FORM-COLOR-SCHEME", self.rules(d))

    def test_light_or_unknown_page_no_color_scheme_finding(self):
        for css in ("body { background: #fff; color: #111; }\n", "body { background: url(a.png); }\n", ""):
            d = self._tmp()
            write(d / "i.html", '<html lang="fr"><body><select aria-label="P"><option>A</option></select>'
                                "</body></html>\n")
            write(d / "a.css", css + "select { appearance: none; }\n")
            self.assertNotIn("FORM-COLOR-SCHEME", self.rules(d), css)

    def test_quoted_brace_does_not_cut_rule(self):
        d = self._tmp()
        write(d / "a.css", "@supports (appearance: base-select) {\n"
                           '  a::after { content: "}"; }\n'
                           "  select, ::picker(select) { appearance: base-select; border-radius: 8px; }\n}\n"
                           "select { appearance: none; }\n")
        self.assertNotIn("FORM-VENDOR-MIX", self.rules(d))
        d = self._tmp()
        write(d / "a.css", "a::before { content: '{'; }\n"
                           "input::-webkit-slider-thumb, input::-moz-range-thumb { width: 24px; }\n")
        self.assertEqual(self.rules(d)["FORM-VENDOR-MIX"].where, "a.css:2")

    def test_supports_not_is_not_guarded(self):
        d = self._tmp()
        write(d / "a.css", "@supports not (appearance: base-select) {\n"
                           "  select, ::picker(select) { appearance: base-select; background: #111; }\n}\n")
        self.assertEqual(self.rules(d)["FORM-VENDOR-MIX"].where, "a.css:2")

    def test_range_appearance_needs_a_range_selector(self):
        d = self._tmp()
        write(d / "a.css", ".range-filters select { appearance: none; }\n"
                           "input::-webkit-slider-thumb { width: 24px; }\n")
        self.assertIn("FORM-RANGE-APPEARANCE", self.rules(d))

    def test_range_appearance_on_class_used_by_range_input(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><input class="vol" type="range" aria-label="V"></body></html>\n')
        write(d / "a.css", ".vol { -webkit-appearance: none; }\n"
                           "input[type=range]::-webkit-slider-thumb { width: 24px; }\n")
        self.assertNotIn("FORM-RANGE-APPEARANCE", self.rules(d))

    def test_accent_on_checkbox_only_does_not_style_range(self):
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><input type="range" aria-label="V"></body></html>\n')
        write(d / "a.css", 'input[type="checkbox"] { accent-color: #0a7; }\n')
        self.assertIn("FORM-RANGE-NATIVE", self.rules(d))
        write(d / "a.css", ":root { accent-color: #0a7; }\n")
        self.assertNotIn("FORM-RANGE-NATIVE", self.rules(d))

    def test_select_class_or_attribute_is_not_a_select(self):
        for css in (".select { appearance: none; }\n", "[select] { appearance: none; }\n"):
            d = self._tmp()
            write(d / "i.html", '<html lang="fr"><body><select aria-label="P"><option>A</option></select>'
                                "</body></html>\n")
            write(d / "a.css", css)
            self.assertIn("FORM-SELECT-NATIVE", self.rules(d), css)

    def test_form_report_computed_once(self):
        import design_check
        d = self._tmp()
        write(d / "i.html", '<html lang="fr"><body><select aria-label="P"><option>A</option></select></body></html>\n')
        report = design_check.form_report(d)
        with mock.patch.object(design_check, "form_report", side_effect=AssertionError("recalculé")):
            ids = {f.rule for f in design_check.check_all(d, forms=report)}
        self.assertIn("FORM-SELECT-NATIVE", ids)

    def test_generated_base_css_without_page_surface(self):
        import json
        from design_audit import base_css
        from design_dtcg import validate
        raw = PRESET_A.read_text(encoding="utf-8")
        raw = raw.replace("{role.surface.page}", "{role.surface.canvas}")
        tokens = json.loads(raw)
        surf = tokens["role"]["surface"]
        tokens["role"]["surface"] = {("canvas" if k == "page" else k): v for k, v in surf.items()}
        ext = tokens["$extensions"]["kosmos"]
        ext["surfaces"] = ["canvas" if s == "page" else s for s in ext["surfaces"]]
        tokens = json.loads(json.dumps(tokens).replace('"page"', '"canvas"'))
        self.assertEqual(validate(tokens), [])
        css, base = build_css(tokens), base_css(tokens)
        defined = set(re.findall(r"(--[\w-]+):", css))
        for name in re.findall(r"var\((--[\w-]+)", base):
            self.assertIn(name, defined, name)
        self.assertIn("color-scheme: dark", base)
        d = self._tmp()
        write(d / "tokens" / "tokens.css", css)
        write(d / "tokens" / "base.css", base)
        self.assertNotIn("G05-UNDEFINED", {f.rule for f in check_all(d)})

    def test_select_chevron_follows_rtl(self):
        from design_audit import base_css
        base = base_css(load(PRESET_A))
        m = re.search(r"select:dir\(rtl\) \{([^}]*)\}", base)
        self.assertIsNotNone(m)
        self.assertRegex(m.group(1), r"background-position: 10px 50%, 15px 50%;")
        self.assertNotRegex(base, r"#[0-9a-fA-F]{3,8}\b|rgba?\(")

    def test_generated_base_css_passes_its_own_rules(self):
        from design_audit import base_css
        for fam in "abcd":
            tokens = load(ROOT / "templates" / "design" / "presets" / ("famille-%s.tokens.json" % fam))
            d = self._tmp()
            write(d / "tokens" / "tokens.css", build_css(tokens))
            write(d / "tokens" / "base.css", base_css(tokens))
            write(d / "i.html", '<html lang="fr"><body><label>Pays <select><option>A</option></select></label>'
                                '<label>Volume <input type="range"></label></body></html>\n')
            self.assertEqual(self.form(d), [], fam)


if __name__ == "__main__":
    unittest.main()
