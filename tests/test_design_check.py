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

    def test_contrast_from_page_background(self):
        d = self.project("page", "body { background: #fff; }\n.muted { color: #c8c8c8; }\n")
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
        d = self.project("white", ".x { color: #bbb; }\n")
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
        hover = self.project("hover", ".btn { background: #000; color: #fff; }\n"
                             ".btn:hover { background: rgba(255,255,255,.1); color: #fff; }\n")
        found = self.g01(hover)
        self.assertEqual(len(found), 1, found)                      # le fond du survol remplace celui de .btn
        self.assertEqual(found[0].where, "a.css:2")
        twice = self.project("overlay", ".x { background: rgba(0,0,0,.5); }\n"
                             ".x { color: #777; background: rgba(0,0,0,.5); }\n")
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


if __name__ == "__main__":
    unittest.main()
