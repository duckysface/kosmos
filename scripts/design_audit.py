#!/usr/bin/env python3
"""Commande `design` : audit, extraction de tokens, génération de code et graine d'un système de design.

    python scripts/design_audit.py audit <dossier> [--tokens f.json] [--out f.md] [--json] [--strict] [--write]
    python scripts/design_audit.py tokens <dossier> [--out f.json] [--write]
    python scripts/design_audit.py build <tokens.json> --out <dossier> [--targets css,tailwind,swift,kotlin]
    python scripts/design_audit.py seed --famille a|b|c|d --name NOM --out <dossier>
    python scripts/design_audit.py qa <dossier> [--tokens f.json] [--out f.md] [--json] [--write]
    python scripts/design_audit.py package <ds> [--tokens f.json] [--namespace NOM] [--strict] [--write]

La source n'est jamais modifiée : sur un export de design brut, rien n'est écrit sans --out ou --write.
Codes de sortie : 0 ok · 1 échec en mode --strict · 2 erreur d'usage ou jetons invalides. Stdlib uniquement.
"""
import argparse
import datetime
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from design_check import BLOCK, RULES, WARN, check_all  # noqa: E402
from design_color import luminance, parse_color, to_oklab  # noqa: E402
from design_dtcg import (_css_name, build_css, build_kotlin, build_swift, build_tailwind,  # noqa: E402
                         contrast_matrix, leaves, load, resolve_value, validate)
from design_tokens import (_is_token_file, _read, _style_files, cluster_colors, scan_styles,  # noqa: E402
                           to_dtcg)
from design_package import (build_index, build_lint, build_manifest, check_doc, contrast_error,  # noqa: E402
                            render_report)  # noqa: E402
from foundations import guard_source, looks_like_design_export  # noqa: E402

SKILL = HERE.parent
TEMPLATES = SKILL / "templates" / "design"
OK = "✅"
MEMORY_LINE_RE = re.compile(r"^- Design audité le .*$", re.M)
TARGETS = ("css", "tailwind", "swift", "kotlin")
CSS_PARTS = ("colors", "typography", "spacing", "effects", "motion", "breakpoints")

COMPUTED_LABELS = {
    "G01-CONTRAST": "Contraste texte/surface d'au moins 4,5:1",
    "G02-FIELD": "Bordure de champ d'au moins 3:1",
    "G03-FOCUS": "Focus clavier visible (:focus-visible)",
    "G04-HARDCODED": "Couleurs passant par des tokens (au moins 80 %)",
    "G05-UNDEFINED": "Variables CSS toutes définies",
    "G07-REDUCED": "Mouvement réduit respecté (prefers-reduced-motion)",
    "G08-SCALE": "Échelles de rayons, tailles et graisses contenues",
    "G09-SMALL": "Texte d'au moins 12 px",
}


def today():
    return datetime.date.today().isoformat()


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _root(target):
    root = Path(target).resolve()
    if not root.is_dir():
        raise SystemExit(f"Dossier introuvable : {root}")
    return root


def _guarded(root, out, default, force_write):
    dest, warn = guard_source(root, out, default, force_write)
    if warn:
        print(f"⚠ {warn}", file=sys.stderr)
    return dest


# --- audit ----------------------------------------------------------------------------------------------------

def _sain(findings):
    hit = {f.rule for f in findings}
    items = [(r.id, "aucune occurrence") for r in RULES] + list(COMPUTED_LABELS.items())
    return [f"`{rid}` — {text}" for rid, text in items if rid not in hit]


def matrix_markdown(tokens):
    lines = ["| Texte | Surface | Ratio | OK |", "|---|---|---|---|"]
    lines += [f"| {r['text']} | {r['surface']} | {r['ratio']:.2f} | {OK if r['ok'] else BLOCK} |"
              for r in contrast_matrix(tokens)]
    return "\n".join(lines)


def render_audit(root, findings, scan, tokens, date):
    blocks = [f for f in findings if f.level == BLOCK]
    warns = [f for f in findings if f.level == WARN]
    sain = _sain(findings)

    def line(f):
        return f"- [ ] `{f.rule}` {f.message}" + (f" ({f.where})" if f.where else "")

    lines = [f"# Audit design — {date}", "",
             f"Contrôlé sur `{root.name}/`. ✅ sain · ⚠️ à corriger · ❌ bloquant pour la livraison design "
             "(jamais pour le backend : seule la sécurité bloque le backend).", "",
             f"**Bilan : {len(sain)} ✅, {len(warns)} ⚠️, {len(blocks)} ❌**", ""]
    lines += ["## ❌ Bloquant pour la livraison", ""] + ([line(f) for f in blocks] or ["- rien"]) + [""]
    lines += ["## ⚠️ À corriger", ""] + ([line(f) for f in warns] or ["- rien"]) + [""]
    lines += ["## ✅ Sain", ""] + ([f"- {s}" for s in sain] or ["- rien à signaler"]) + [""]
    lines += ["## Tokens mesurés", "", f"- Fichiers de style lus : {scan.get('files', 0)}",
              f"- Couverture des couleurs par des tokens : {round(scan['coverage']['colors'] * 100)} %"]
    top = scan.get("colors", [])[:10]
    if top:
        lines += ["", "Couleurs les plus fréquentes :", "", "| Couleur | Usages | Fichiers |", "|---|---|---|"]
        lines += [f"| `{c['value']}` | {c['count']} | {c['files']} |" for c in top]
    undefined = scan.get("undefined_vars", [])
    lines += ["", "Variables non définies : " + (", ".join(f"`{v}`" for v in undefined) if undefined else "aucune"), ""]
    if tokens is not None:
        lines += ["## Matrice de contrastes", ""]
        try:
            lines += [matrix_markdown(tokens)]
        except (ValueError, KeyError) as e:
            lines += [f"Matrice indisponible : {e}"]
        lines.append("")
    return "\n".join(lines), (len(sain), len(warns), len(blocks))


def update_memory(root, date, counts):
    index = root / ".agents" / "memory" / "MEMORY.md"
    if not index.is_file():
        return False
    n_ok, n_warn, n_block = counts
    line = f"- Design audité le {date} : {n_ok} ✅, {n_warn} ⚠️, {n_block} ❌ — voir docs/design/audit.md"
    text = index.read_text(encoding="utf-8")
    if MEMORY_LINE_RE.search(text):
        text = MEMORY_LINE_RE.sub(lambda _m: line, text, count=1)
    else:
        text = text.rstrip("\n") + "\n" + line + "\n"
    _write(index, text)
    return True


def cmd_audit(args):
    root = _root(args.dossier)
    dest = _guarded(root, args.out, "docs/design/audit.md", args.write)
    tokens = None
    if args.tokens:
        try:
            tokens = load(args.tokens)
        except (OSError, ValueError) as e:
            print(f"Jetons illisibles : {e}", file=sys.stderr)
            return 2
    findings = check_all(root, args.tokens)
    scan = scan_styles(root)
    date = today()
    text, counts = render_audit(root, findings, scan, tokens, date)
    _write(dest, text)
    memory = update_memory(root, date, counts)
    if args.json:
        print(json.dumps({"counts": {OK: counts[0], WARN: counts[1], BLOCK: counts[2]},
                          "findings": [f.__dict__ for f in findings], "scan": scan,
                          "out": str(dest)}, ensure_ascii=False, indent=2))
    else:
        print(f"Audit design : {counts[0]} ✅, {counts[1]} ⚠️, {counts[2]} ❌ — {root}")
        for f in [x for x in findings if x.level == BLOCK][:10]:
            print(f"  {f.level} {f.rule} {f.message}" + (f" ({f.where})" if f.where else ""))
        print(f"→ {dest}" + (" (mémoire mise à jour)" if memory else ""))
    return 1 if args.strict and counts[2] else 0


# --- tokens ---------------------------------------------------------------------------------------------------

def cmd_tokens(args):
    root = _root(args.dossier)
    dest = _guarded(root, args.out, "docs/design/tokens-extraits.json", args.write)
    scan = scan_styles(root)
    _write(dest, json.dumps(to_dtcg(scan), ensure_ascii=False, indent=2) + "\n")
    groups = cluster_colors(scan.get("colors", []))
    print(f"{len(scan.get('colors', []))} couleur(s), {len(groups)} groupe(s) proche(s), "
          f"couverture par tokens {round(scan['coverage']['colors'] * 100)} %")
    print(f"→ {dest}")
    return 0


# --- build ----------------------------------------------------------------------------------------------------

def cmd_build(args):
    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    unknown = [t for t in targets if t not in TARGETS]
    if unknown:
        print(f"Cible(s) inconnue(s) : {', '.join(unknown)} (choix : {', '.join(TARGETS)})", file=sys.stderr)
        return 2
    try:
        tokens = load(args.tokens)
    except (OSError, ValueError) as e:
        print(f"Jetons illisibles : {e}", file=sys.stderr)
        return 2
    errors = validate(tokens)
    if errors:
        print("Jetons invalides, rien n'est écrit :", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 2
    out = Path(args.out)
    makers = {"css": ("tokens.css", build_css), "tailwind": ("theme.css", build_tailwind),
              "swift": ("Theme.swift", build_swift), "kotlin": ("Theme.kt", build_kotlin)}
    for t in targets:
        name, fn = makers[t]
        _write(out / name, fn(tokens))
        print(f"→ {out / name}")
    return 0


# --- seed -----------------------------------------------------------------------------------------------------

def split_css(css):
    """Répartit la sortie de build_css en fichiers par préfixe de variable ; chaque fichier est autonome."""
    parts = {k: [] for k in CSS_PARTS}
    reduced = ""
    in_first_block, first_done = False, False
    for raw in css.splitlines():
        s = raw.strip()
        if s.startswith("@media"):
            reduced = s
            continue
        if s == ":root {":
            in_first_block = not first_done
            continue
        if s == "}":
            first_done = first_done or in_first_block
            in_first_block = False
            continue
        m = re.match(r"--([\w-]+)\s*:", s)
        if not m:
            continue
        name = m.group(1)
        if in_first_block or name.startswith("color-"):
            key = "colors"
        elif name.startswith("type-"):
            key = "typography"
        elif name.startswith("space-"):
            key = "spacing"
        elif name.startswith(("ease-", "dur-")):
            key = "motion"
        elif name.startswith("bp-"):
            key = "breakpoints"
        else:
            key = "effects"
        parts[key].append("  " + s)
    out = {}
    for key, lines in parts.items():
        body = ["/* Généré par Kosmos à partir de tokens.json : ne pas éditer à la main. */", ":root {"]
        body += lines + ["}"]
        if key == "motion" and reduced:
            body += ["", reduced]
        out[key] = "\n".join(body) + "\n"
    return out


_BASE_HEAD = """/* Règles de base du système de design. */
body {
  font-variant-numeric: tabular-nums;
}

/* Champs à 16 px (pas de zoom forcé sur mobile) ; cibles d'au moins 40 px, 44 px sous le point de rupture mobile. */
input, select, textarea {
  font-size: 16px;
  min-height: 40px;
}

button, [role="button"], .btn {
  min-height: 40px;
}

@media (max-width: %(mobile)s) {
  input, select, textarea, button, [role="button"], .btn {
    min-height: 44px;
  }
}

"""
_FOCUS_SHADOW = """/* L'anneau est une ombre : box-shadow, et un outline transparent pour le mode contraste élevé. */
:focus-visible {
  box-shadow: var(--focus-ring);
  outline: 2px solid transparent;
}
"""
_FOCUS_BORDER = """/* L'anneau est un trait : outline. */
:focus-visible {
  outline: var(--focus-ring);
  outline-offset: var(--focus-offset, 2px);
}
"""


def base_css(tokens):
    """base.css selon le type de l'anneau : `shadow` -> box-shadow, `border` -> outline (jamais outline sur une
    ombre : la déclaration serait invalide et le focus disparaîtrait)."""
    ring = tokens["role"]["focus"]["ring"]["$type"]
    mobile = resolve_value(tokens, tokens["breakpoint"]["mobile"]["$value"])
    return _BASE_HEAD % {"mobile": mobile} + (_FOCUS_SHADOW if ring == "shadow" else _FOCUS_BORDER)


def slug(text):
    """« Démo Été » -> « demo-ete » : sert de namespace au paquet."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "design-system"


def _flow(values):
    """Valeurs résolues en séquence ou table YAML (forme JSON, lisible par tout parseur YAML)."""
    return json.dumps(values, ensure_ascii=False)


def _resolved_group(tokens, *path):
    node = tokens
    for p in path:
        node = node[p]
    return {k: resolve_value(tokens, v["$value"]) for k, v in node.items() if not k.startswith("$")}


def _durations_text(tokens):
    vals = [str(resolve_value(tokens, tokens["motion"]["dur-%d" % i]["$value"])).replace("ms", "") for i in range(1, 5)]
    return "%s et %s ms" % (", ".join(vals[:-1]), vals[-1])


def seed_values(name, famille, tokens):
    ring = tokens["role"]["focus"]["ring"]["$type"]
    return {"NOM": name, "FAMILLE": famille.upper(), "MATRICE": matrix_markdown(tokens),
            "TAILLES": _flow(list(_resolved_group(tokens, "type", "size").values())),
            "GRAISSES": _flow(list(_resolved_group(tokens, "type", "weight").values())),
            "ESPACES": _flow(list(_resolved_group(tokens, "space").values())),
            "RAYONS": _flow(_resolved_group(tokens, "radius")),
            "DUREES": _durations_text(tokens),
            "FOCUS": "une ombre, posée en box-shadow" if ring == "shadow" else "un trait, posé en outline"}


def fill(template, values):
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def cmd_seed(args):
    out = Path(args.out)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        print(f"Dossier de sortie non vide : {out} (la graine ne s'écrit que dans un dossier vide ou inexistant).",
              file=sys.stderr)
        return 2
    tokens = load(TEMPLATES / "presets" / f"famille-{args.famille}.tokens.json")
    errors = validate(tokens)
    if errors:
        print("Preset invalide : " + " ; ".join(errors), file=sys.stderr)
        return 2
    tokens["$extensions"]["kosmos"]["name"] = args.name
    tokens["$extensions"]["kosmos"]["namespace"] = slug(args.name)
    ds = out / "design-system"
    _write(ds / "tokens.json", json.dumps(tokens, ensure_ascii=False, indent=2) + "\n")
    for key, text in split_css(build_css(tokens)).items():
        _write(ds / "tokens" / f"{key}.css", text)
    _write(ds / "tokens" / "base.css", base_css(tokens))
    _write(ds / "styles.css", "".join(f'@import "./tokens/{n}.css";\n' for n in (*CSS_PARTS, "base")))
    values = seed_values(args.name, args.famille, tokens)
    _write(out / "DESIGN.md", fill("DESIGN.md", values))
    _write(out / "docs" / "design" / "brand.md", fill("brand.md", values))
    print(f"Graine famille {args.famille.upper()} « {args.name} » → {out}")
    return 0


# --- package --------------------------------------------------------------------------------------------------

def cmd_package(args):
    ds = Path(args.ds).resolve()
    if not ds.is_dir():
        print(f"Dossier introuvable : {ds}", file=sys.stderr)
        return 2
    tokens_path = Path(args.tokens) if args.tokens else ds / "tokens.json"
    try:
        tokens = load(tokens_path)
    except (OSError, ValueError) as e:
        print(f"Jetons illisibles ({tokens_path}) : {e}", file=sys.stderr)
        return 2
    errors = validate(tokens)
    if errors:
        print("Jetons invalides, rien n'est écrit :", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 2
    if args.write and looks_like_design_export(ds):
        print("Refus : export de design brut détecté : la source n'est jamais modifiée, rien n'est écrit. "
              "Copier le design system dans un projet (Kosmos) puis relancer.", file=sys.stderr)
        return 2
    manifest = build_manifest(ds, tokens, args.namespace)
    findings = check_doc(ds, tokens, manifest["namespace"])
    lint = build_lint(ds, tokens)
    outputs = {"components/index.js": build_index(ds),
               "manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
               "adherence.oxlintrc.json": json.dumps(lint, ensure_ascii=False, indent=2) + "\n"}
    reason = contrast_error(tokens)
    warnings = [f"matrice de contraste non calculée (contrast: [] dans le manifest) : {reason}"] if reason else []
    print(render_report(ds, manifest, findings, list(outputs), warnings))
    if args.write:
        for rel, text in outputs.items():
            _write(ds / rel, text)
        print(f"\n{len(outputs)} fichier(s) écrit(s) dans {ds}")
    else:
        print("\nRien n'a été écrit (relancer avec --write).")
    return 1 if args.strict and findings else 0


# --- qa -------------------------------------------------------------------------------------------------------

CRITERES = [
    ("E1", "Palette et dosage", 12), ("E2", "Hiérarchie typographique", 12), ("E3", "Espacement et densité", 10),
    ("E4", "Forme et profondeur", 8), ("E5", "Adhérence au système", 10), ("E6", "Composants et états", 8),
    ("E7", "Mouvement", 5), ("E8", "Signature", 5), ("A1", "Contraste du texte", 10),
    ("A2", "Non-texte et focus", 8), ("A3", "Mouvement réduit", 4), ("A4", "Clavier et sémantique", 4),
    ("A5", "Responsive et tactile", 4),
]
HEUR = " (heuristique)"
_NUMQ = r"(-?(?:\d+\.?\d*|\.\d+))"
_MONO = ("mono", "courier", "consolas", "menlo", "code")
_FIELD_SEL = re.compile(r"(?<![\w.#-])(?:input|select|textarea)(?![\w-])|\.[\w-]*(?:input|field)[\w-]*", re.I)
_TARGET_SEL = re.compile(r"(?<![\w.#-])(?:button|a)(?![\w-])|\.[\w-]*(?:btn|button)[\w-]*", re.I)
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_PX = re.compile(_NUMQ + r"\s*(px|rem|em)?\s*$")
_FOCUS_VISIBLE = re.compile(r"(?<![\w-])focus-visible(?![\w-])")
_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_VAR_USE = re.compile(r"var\(\s*(--[\w-]+)")


def _px(value):
    m = _PX.search(str(value))
    if not m:
        return None
    return float(m.group(1)) * (16 if m.group(2) in ("rem", "em") else 1)


def _sources(root):
    """[(chemin relatif, texte sans commentaires CSS, est_token)] ; tokens et css générés sont signalés."""
    out = []
    for path in _style_files(root):
        text = _read(path)
        if text is None:
            continue
        rel = path.relative_to(root).as_posix()
        generated = "Généré par" in text[:300] or path.name.lower() in ("tokens.css", "theme.css")
        out.append((rel, _CSS_COMMENT.sub(" ", text), generated or _is_token_file(rel, text)))
    return out


def _group(tokens, *prefix):
    out = []
    for path, node in leaves(tokens) if tokens else ():
        if path[:len(prefix)] == prefix:
            try:
                out.append((path, resolve_value(tokens, node["$value"])))
            except (ValueError, KeyError):
                pass
    return out


def _tok_px(tokens, *prefix):
    return sorted({v for _p, raw in _group(tokens, *prefix) if (v := _px(raw)) is not None})


def _items(scan, key):
    return [i["value"] for i in scan.get(key, [])]


def _parts(*items):
    """items = (libellé, points, max, heuristique) -> (total, justification)."""
    total = sum(p for _l, p, _m, _h in items)
    text = " · ".join("%s %g/%g%s" % (l, p, m, HEUR if h else "") for l, p, m, h in items)
    return total, text


def _saturated(colors):
    return [c for c in colors if (p := parse_color(c["value"])) and max(p[:3]) - min(p[:3]) >= 40]


def _share_points(share):
    return 3 if share <= 0.05 else 2 if share <= 0.10 else 1 if share <= 0.20 else 0


def _e1(tokens, scan, usage):
    colors = scan.get("colors", [])
    ramp_src = _group(tokens, "primitive", "gray")
    if ramp_src:
        steps = []
        for path, v in ramp_src:
            c = parse_color(v) if isinstance(v, str) else None
            if c and re.fullmatch(r"\d+", path[-1]):
                steps.append((int(path[-1]), luminance(c[:3])))
        lums = [lum for _k, lum in sorted(steps)]
        mono = all(a >= b for a, b in zip(lums, lums[1:])) or all(a <= b for a, b in zip(lums, lums[1:]))
        ramp, ramp_note = (3 if len(steps) >= 5 and mono else 0), "rampe neutre (%d paliers)" % len(steps)
    else:
        grays = {c["value"] for c in colors if (p := parse_color(c["value"])) and p[3] >= 1
                 and max(p[:3]) - min(p[:3]) <= 12}
        ramp, ramp_note = (3 if len(grays) >= 5 else 0), "rampe neutre (%d gris distincts)" % len(grays)
    hard = scan.get("hardcoded", {}).get("colors", 0)
    if _group(tokens, "role", "accent"):
        accent_names = {_css_name(p, "color") for p, _v in _group(tokens, "role", "accent")}
        all_names = {_css_name(p, "color") for p, node in leaves(tokens)
                     if p[0] == "role" and node.get("$type") == "color"}
        acc = sum(usage[n] for n in accent_names)
        tot = sum(usage[n] for n in all_names) + hard
        share = acc / tot if tot else 0.0
        note = "accent %d %% des usages de couleur" % round(100 * share)
    else:
        sat = _saturated(colors)
        tot = sum(c["count"] for c in colors)
        share = (max(c["count"] for c in sat) / tot) if sat and tot else 0.0
        note = "accent %d %% des couleurs" % round(100 * share)
    accent = _share_points(share) if tot else 2
    if not tot:
        note = "accent : aucun usage mesuré (heuristique)"
    if _group(tokens, "role", "signal"):
        sig = [v for p, v in _group(tokens, "role", "signal") if "soft" not in p[-1] and not p[-1].startswith("on")]
        dupes = len(sig) - len({str(v).lower() for v in sig})
        signals, sig_note = max(0, 3 - dupes), "signaux (%d rôles, %d doublon(s))" % (len(sig), dupes)
    else:
        n = len(cluster_colors(_saturated(colors)))
        signals = 3 if n <= 6 else 2 if n <= 10 else 1 if n <= 14 else 0
        sig_note = "signaux (%d teintes saturées)" % n
    if _group(tokens, "role", "surface"):
        ext = (tokens.get("$extensions") or {}).get("kosmos") or {}
        names = ext.get("surfaces") or [p[-1] for p, _v in _group(tokens, "role", "surface") if p[-1] != "scrim"]
        vals = [v for p, v in _group(tokens, "role", "surface") if p[-1] in names]
    else:
        vals = [v for n, v in scan.get("vars_defined", {}).items() if re.search(r"surface|(?:^|-)bg(?:-|$)", n)]
    levels = sorted({round(to_oklab(c[:3])[0], 4) for v in vals if isinstance(v, str)
                     and (c := parse_color(v)) and c[3] >= 1})
    deltas = [b - a for a, b in zip(levels, levels[1:])]
    if len(levels) >= 3:
        ratio = max(deltas) / min(deltas)
        surfaces = 3 if ratio <= 3.5 else 2 if ratio <= 5 else 1
        surf_note = "surfaces (%d paliers, écart max/min %.1f)" % (len(levels), ratio)
    else:
        surfaces, surf_note = 0, "surfaces (%d palier(s), 3 requis)" % len(levels)
    return _parts((ramp_note, ramp, 3, True), (note, accent, 3, True), (sig_note, signals, 3, True),
                  (surf_note, surfaces, 3, True))


def _families(tokens, scan):
    names = set()
    for _p, v in _group(tokens, "type", "family"):
        first = v if isinstance(v, str) else (v or [""])[0]
        names.add(first.split(",")[0].strip("\"' ").lower())
    names |= {str(f).lower() for f in _items(scan, "font_families")}
    return {n for n in names if n and not any(k in n for k in _MONO)}


def _e2(tokens, scan, sources):
    fams = _families(tokens, scan)
    named = {"bold": 700, "bolder": 700, "normal": 400, "lighter": 300}
    weights = {int(v) for _p, v in _group(tokens, "type", "weight") if str(v).isdigit()}
    weights |= {w if isinstance(w, int) else named.get(w, 400) for w in _items(scan, "font_weights")}
    tok_sizes = set(_tok_px(tokens, "type", "size"))
    sizes = sorted(tok_sizes | set(_items(scan, "font_sizes_px")))
    if tok_sizes:
        off = [s for s in _items(scan, "font_sizes_px") if s not in tok_sizes]
        off_note = "%d hors échelle" % len(off)
    else:
        off = [s for s in sizes if s != int(s)]
        off_note = "%d taille(s) fractionnaire(s)" % len(off)
    pos = [s for s in sizes if s > 0]
    ratio = (max(pos) / min(pos)) if pos else 0
    texts = [t for _r, t, tok in sources if not tok]
    spacing = [m.group(1) for t in texts for m in re.finditer(r"letter-spacing\s*:\s*" + _NUMQ + r"\s*(?:px|rem)\b", t)]
    ems = [m.group(1) for t in texts for m in re.finditer(r"letter-spacing\s*:\s*" + _NUMQ + r"\s*(?:em|%)", t)]
    ems += [v for _p, v in _group(tokens, "type", "tracking") if str(v).endswith(("em", "%"))]
    tracking = 1 if ems and not spacing else 0
    caps = 1 if sum(len(re.findall(r"text-transform\s*:\s*uppercase", t)) for t in texts) <= 5 else 0
    tnum = 1 if any(re.search(r"tabular-nums|tnum", t) for _r, t, _k in sources) else 0
    return _parts(("familles (%d)" % len(fams), 2 if len(fams) <= 2 else 0, 2, False),
                  ("graisses (%d)" % len(weights), 2 if len(weights) <= 3 else 1 if len(weights) == 4 else 0, 2, False),
                  ("tailles (%d)" % len(sizes), 2 if len(sizes) <= 10 else 1 if len(sizes) <= 12 else 0, 2, False),
                  (off_note, 0 if off else 1, 1, False),
                  ("contraste d'échelle ×%.1f" % ratio, 2 if 2 <= ratio <= 6 else 0, 2, True),
                  ("tracking en em", tracking, 1, True), ("capitales rares", caps, 1, True), ("tnum", tnum, 1, False))


def _e4(tokens, scan, sources):
    radii = sorted(set(_tok_px(tokens, "radius")) | set(_items(scan, "radii_px")))
    steps = [r for r in radii if 0 < r < 100]
    nested = 1 if all(b / a >= 1.3 for a, b in zip(steps, steps[1:])) else 0
    texts = [t for _r, t, tok in sources if not tok]
    widths = [float(m.group(1)) for t in texts for m in re.finditer(
        r"(?<![\w-])border(?:-(?:top|right|bottom|left))?(?:-width)?\s*:\s*" + _NUMQ + r"px", t)]
    shadows = {" ".join(str(v).split()) for _p, v in _group(tokens, "shadow")} | set(_items(scan, "shadows"))
    return _parts(("rayons (%d)" % len(radii), 3 if len(radii) <= 7 else 0, 3, False),
                  ("rayons emboîtés", nested, 1, True),
                  ("filets ≤ 1 px", 2 if all(w <= 1 for w in widths) else 0, 2, True),
                  ("ombres (%d)" % len(shadows), 2 if len(shadows) <= 2 else 1 if len(shadows) <= 4 else 0, 2, True))


def _design_system(root):
    if (root / "design-system").is_dir():
        return root / "design-system"
    return root if (root / "components").is_dir() else None


def _e5(root, tokens, scan, usage):
    cov = scan.get("coverage", {}).get("colors", 1.0)
    hard = scan.get("hardcoded", {}).get("px", 0)
    refs = sum(usage.values())
    share = hard / (hard + refs) if hard + refs else 0.0
    ds = _design_system(root)
    docp, doc_note, pkg, pkg_note = 0, "doc = code (pas de design system)", 0, "paquet absent"
    if ds is not None and tokens:
        n = len(check_doc(ds, tokens))
        docp, doc_note = (2 if n == 0 else 1 if n <= 2 else 0), "doc = code (%d écart(s))" % n
        index, manifest = ds / "components" / "index.js", ds / "manifest.json"
        if index.is_file() and manifest.is_file():
            try:
                have = json.loads(manifest.read_text(encoding="utf-8"))
                want = build_manifest(ds, tokens)
                fresh = (index.read_text(encoding="utf-8") == build_index(ds)
                         and have.get("components") == want["components"] and have.get("tokens") == want["tokens"])
            except (OSError, ValueError):
                fresh = False
            pkg, pkg_note = (2, "paquet complet") if fresh else (1, "paquet périmé")
        else:
            pkg_note = "paquet incomplet (index.js ou manifest.json manquant)"
    return _parts(("couleurs via tokens %d %%" % round(cov * 100), max(0, 4 - int((1 - cov) * 10 + 1e-9)), 4, False),
                  ("px en dur %d %%" % round(share * 100), 2 if share <= 0.05 else 0, 2, False),
                  (doc_note, docp, 2, False), (pkg_note, pkg, 2, False))


def _e7(tokens, scan, sources):
    durs = set()
    for p, v in _group(tokens, "motion"):
        m = re.fullmatch(_NUMQ + r"\s*(ms|s)", str(v))
        if p[-1].startswith("dur") and m:
            durs.add(float(m.group(1)) * (1000 if m.group(2) == "s" else 1))
    durs |= {float(d) for d in _items(scan, "durations_ms")}
    eases = {"cubic-bezier(%s)" % ",".join("%g" % x for x in v) for _p, v in _group(tokens, "motion", "ease")
             if isinstance(v, list)} | set(_items(scan, "easings"))
    amps = []
    for _r, t, _k in sources:
        for m in re.finditer(r"translate(?:[XYZ]|3d)?\(([^)]*)\)", t):
            amps += [abs(float(x)) for x in re.findall(_NUMQ + r"px", m.group(1))]
    return _parts(("courbes (%d)" % len(eases), 1 if len(eases) <= 1 else 0, 1, False),
                  ("durées (%d)" % len(durs), 2 if len(durs) <= 4 else 1 if len(durs) <= 6 else 0, 2, False),
                  ("amplitudes ≤ 8 px", 2 if all(a <= 8 for a in amps) else 0, 2, True))


def _reduced_blocks(text):
    for m in re.finditer(r"@media[^{]*prefers-reduced-motion[^{]*\{", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += (text[i] == "{") - (text[i] == "}")
            i += 1
        yield text[m.end():i - 1]


def _a3(tokens, sources):
    durs = {_css_name(p, "dimension") for p, _v in _group(tokens, "motion") if p[-1].startswith("dur")}
    found = neutral = False
    for _r, text, _k in sources:
        for body in _reduced_blocks(text):
            found = True
            for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", body):
                if not any(s.strip() in (":root", "html") or s.strip().startswith("*") for s in sel.split(",")):
                    continue
                if durs and all(re.search(re.escape(n) + r"\s*:", decl) for n in durs):
                    neutral = True
                elif re.search(r"--[\w-]*(?:dur|motion|transition)[\w-]*\s*:|(?:animation|transition)(?:-duration)?"
                               r"\s*:", decl):
                    neutral = True
    pts = 4 if neutral else 2 if found else 0
    return pts, ("neutralisé globalement (:root ou *)" if neutral else "règle partielle" if found
                 else "aucune règle prefers-reduced-motion")


def _a1(tokens, findings, scan, usage):
    failing = {}
    try:
        rows = contrast_matrix(tokens) if tokens else []
    except (ValueError, KeyError):
        rows = []
    for r in rows:
        if r["text"].startswith("text.") and not r["ok"]:
            failing[r["text"]] = usage.get(_css_name(("role",) + tuple(r["text"].split(".")), "color"), 0)
    counts = {c["value"]: c["count"] for c in scan.get("colors", [])}
    for f in findings:
        m = f.rule == "G01-CONTRAST" and f.where and re.search(r"texte (#[0-9a-f]{6})", f.message)
        if m:
            failing[m.group(1)] = counts.get(m.group(1), 0)
    pts = max(0, 10 - sum(2 if n > 50 else 1 for n in failing.values()))
    detail = ", ".join("%s ×%d" % (k, v) for k, v in sorted(failing.items())[:5])
    return pts, "%d rôle(s) en échec" % len(failing) + (" (%s)" % detail if detail else "")


def _a2(tokens, findings, sources):
    try:
        rows = contrast_matrix(tokens) if tokens else []
    except (ValueError, KeyError):
        rows = []
    field = [r for r in rows if r["text"] == "border.field"]
    ring = [r for r in rows if r["text"] == "focus.ring"]
    # Un :focus-visible dont l'outline pointe une ombre est invalide (G03) : il ne compte pas comme présent.
    present = (any(_FOCUS_VISIBLE.search(t) for _r, t, _k in sources)
               and not any(f.rule == "G03-FOCUS" for f in findings))
    if field:
        border, border_h = round(3 * sum(1 for r in field if r["ok"]) / len(field)), False
    else:
        border, border_h = (0 if any(f.rule == "G02-FIELD" for f in findings) else 3), True
    if ring:
        fring, ring_h = (2 if present and all(r["ok"] for r in ring) else 0), False
    else:
        fring, ring_h = (2 if present and not any(f.rule == "G03-FOCUS" for f in findings) else 0), True
    return _parts(("bordure de champ", border, 3, border_h), (":focus-visible présent", 3 if present else 0, 3, False),
                  ("anneau ≥ 3:1", fring, 2, ring_h))


def _mobile_split(text):
    """(texte hors media mobile, texte des media (max-width) <= 768 px)."""
    mobile, rest, pos = [], [], 0
    for m in re.finditer(r"@media[^{]*max-width\s*:\s*" + _NUMQ + r"\s*(px|em|rem)[^{]*\{", text):
        if float(m.group(1)) * (1 if m.group(2) == "px" else 16) > 768:
            continue
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += (text[i] == "{") - (text[i] == "}")
            i += 1
        rest.append(text[pos:m.start()])
        mobile.append(text[m.end():i - 1])
        pos = i
    rest.append(text[pos:])
    return "".join(rest), "".join(mobile)


def _declared(text, selector, prop):
    out = []
    for sel, body in _RULE.findall(text):
        if selector.search(sel):
            out += [px for m in re.finditer(r"(?<![\w-])" + prop + r"\s*:\s*([^;}]+)", body)
                    if (px := _px(m.group(1).strip())) is not None]
    return out


def _a5_targets(sources):
    """Texte de champ >= 16 px (au point de rupture mobile s'il existe) et cibles >= 40 px, mesurés dans les styles."""
    fields, mobile_fields, targets = [], [], []
    for _r, text, _k in sources:
        rest, mobile = _mobile_split(text)
        fields += _declared(rest, _FIELD_SEL, "font-size")
        mobile_fields += _declared(mobile, _FIELD_SEL, "font-size")
        targets += _declared(text, _TARGET_SEL, "min-height") + _declared(text, _TARGET_SEL, "height")
    fields = mobile_fields or fields
    if not fields and not targets:
        return 1, "non mesuré (aucune taille de champ ni de cible déclarée) (heuristique)"
    bad = [f for f in fields if f < 16] + [t for t in targets if t < 40]
    return (0 if bad else 2), "%d taille(s) de champ, %d cible(s) mesurée(s), %d sous le seuil" % (
        len(fields), len(targets), len(bad))


def _a5(tokens, scan, sources):
    bps = [v for v in _items(scan, "breakpoints_px") if v <= 768] + [v for v in _tok_px(tokens, "breakpoint")
                                                                    if v <= 768]
    bps += [v for n, raw in scan.get("vars_defined", {}).items()
            if re.match(r"--(?:bp|breakpoint)", n) and (v := _px(raw)) is not None and v <= 768]
    pts, why = _a5_targets(sources)
    return _parts(("breakpoint ≤ 768 px", 2 if bps else 0, 2, False)) [0] + pts,         "breakpoint ≤ 768 px %g/2 · cibles et champs : %s %g/2" % (2 if bps else 0, why, pts)


def _find_tokens(root, tokens):
    if tokens is not None:
        return tokens
    for rel in ("design-system/tokens.json", "tokens.json"):
        path = root / rel
        if path.is_file():
            try:
                return load(path)
            except (OSError, ValueError):
                return None
    return None


def score(root, tokens=None):
    """Grille de QA /100 : critères mesurables calculés, E3/E6/E8/A4 laissés à noter (points None)."""
    root = Path(root).resolve()
    tokens = _find_tokens(root, tokens)
    scan = scan_styles(root)
    sources = _sources(root)
    findings = check_all(root)
    usage = Counter()
    for _r, text, tok in sources:
        if not tok:
            usage.update(m.group(1) for m in _VAR_USE.finditer(text))
    auto = {"E1": _e1(tokens, scan, usage), "E2": _e2(tokens, scan, sources), "E4": _e4(tokens, scan, sources),
            "E5": _e5(root, tokens, scan, usage), "E7": _e7(tokens, scan, sources),
            "A1": _a1(tokens, findings, scan, usage), "A2": _a2(tokens, findings, sources),
            "A3": _a3(tokens, sources), "A5": _a5(tokens, scan, sources)}
    out = {}
    for cid, _title, mx in CRITERES:
        if cid in auto:
            pts, why = auto[cid]
            out[cid] = {"points": min(pts, mx), "max": mx, "auto": True, "justification": why}
        else:
            out[cid] = {"points": None, "max": mx, "auto": False, "justification": "à noter par la revue"}
    return {"criteres": out,
            "esthetique_auto": sum(c["points"] for k, c in out.items() if c["auto"] and k[0] == "E"),
            "a11y_auto": sum(c["points"] for k, c in out.items() if c["auto"] and k[0] == "A"),
            "a_noter": [k for k, c in out.items() if not c["auto"]]}


def render_qa(root, result, date):
    crit = result["criteres"]
    titles = {cid: title for cid, title, _m in CRITERES}
    rows = ["| %s | %s | %d | %s | %s |" % (cid, titles[cid], c["max"], ("%g" % c["points"]) if c["auto"]
                                            else "à noter", c["justification"]) for cid, c in crit.items()]
    measured = sum(c["max"] for c in crit.values() if c["auto"])
    rest = sum(crit[k]["max"] for k in result["a_noter"])
    e_max = sum(c["max"] for k, c in crit.items() if c["auto"] and k[0] == "E")
    values = {"NOM": root.name, "DATE": date, "TABLEAU": "\n".join(rows),
              "PARTIEL": "%d / %d mesurés" % (result["esthetique_auto"] + result["a11y_auto"], measured),
              "RESTE": "%d points à noter (%s)" % (rest, ", ".join("%s %d" % (k, crit[k]["max"])
                                                                   for k in result["a_noter"])),
              "ESTHETIQUE": "%d / %d" % (result["esthetique_auto"], e_max),
              "A11Y": "%d / %d" % (result["a11y_auto"], measured - e_max),
              "A_NOTER": "\n".join("- %s %s (%d pts) : à noter par la revue" % (k, titles[k], crit[k]["max"])
                                   for k in result["a_noter"])}
    return fill("qa.md", values)


def cmd_qa(args):
    root = _root(args.dossier)
    tokens = None
    if args.tokens:
        try:
            tokens = load(args.tokens)
        except (OSError, ValueError) as e:
            print(f"Jetons illisibles : {e}", file=sys.stderr)
            return 2
    result = score(root, tokens)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    dest = _guarded(root, args.out, "docs/design/qa.md", args.write)
    _write(dest, render_qa(root, result, today()))
    measured = sum(c["max"] for c in result["criteres"].values() if c["auto"])
    print(f"QA design : {result['esthetique_auto'] + result['a11y_auto']} / {measured} mesurés "
          f"(accessibilité {result['a11y_auto']}) ; à noter : {', '.join(result['a_noter'])}")
    print(f"→ {dest}")
    return 0


# --- CLI ------------------------------------------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(
        prog="design", description="Système de design : audit, extraction de tokens, génération de code, graine. "
        "Sous-commandes : audit, tokens, build, seed, package, qa.")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="{audit,tokens,build,seed,package,qa}")
    a = sub.add_parser("audit", help="règles d'accessibilité, anti-bouillie, motion → docs/design/audit.md")
    a.add_argument("dossier")
    a.add_argument("--tokens", metavar="FICHIER", help="jetons DTCG (ajoute la matrice de contrastes)")
    a.add_argument("--out", metavar="FICHIER", help="rapport (défaut : <dossier>/docs/design/audit.md)")
    a.add_argument("--json", action="store_true", help="imprime counts, findings et scan en JSON")
    a.add_argument("--strict", action="store_true", help="code 1 s'il y a un ❌")
    a.add_argument("--write", action="store_true", help="écrire dans un export brut sans --out")
    a.set_defaults(fn=cmd_audit)
    t = sub.add_parser("tokens", help="extrait les valeurs utilisées en jetons DTCG")
    t.add_argument("dossier")
    t.add_argument("--out", metavar="FICHIER", help="défaut : <dossier>/docs/design/tokens-extraits.json")
    t.add_argument("--write", action="store_true", help="écrire dans un export brut sans --out")
    t.set_defaults(fn=cmd_tokens)
    b = sub.add_parser("build", help="génère tokens.css, theme.css, Theme.swift, Theme.kt depuis un tokens.json")
    b.add_argument("tokens")
    b.add_argument("--out", required=True, metavar="DOSSIER")
    b.add_argument("--targets", default=",".join(TARGETS), help="liste parmi : " + ", ".join(TARGETS))
    b.set_defaults(fn=cmd_build)
    s = sub.add_parser("seed", help="crée un système de design de départ (preset de famille) dans un dossier vide")
    s.add_argument("--famille", required=True, choices=list("abcd"))
    s.add_argument("--name", required=True, metavar="NOM")
    s.add_argument("--out", required=True, metavar="DOSSIER")
    s.set_defaults(fn=cmd_seed)
    k = sub.add_parser("package", help="index des composants, manifest, lint d'adhérence, cohérence doc <-> code")
    k.add_argument("ds", metavar="DOSSIER")
    k.add_argument("--tokens", metavar="FICHIER", help="jetons DTCG (défaut : <dossier>/tokens.json)")
    k.add_argument("--namespace", metavar="NOM", help="défaut : $extensions.kosmos.namespace, package.json, dossier")
    k.add_argument("--strict", action="store_true", help="code 1 s'il y a un constat")
    k.add_argument("--write", action="store_true", help="écrire index.js, manifest.json, adherence.oxlintrc.json")
    k.set_defaults(fn=cmd_package)
    q = sub.add_parser("qa", help="grille de QA /100 (part mesurable) → docs/design/qa.md")
    q.add_argument("dossier")
    q.add_argument("--tokens", metavar="FICHIER", help="jetons DTCG (défaut : design-system/tokens.json, tokens.json)")
    q.add_argument("--out", metavar="FICHIER", help="rapport (défaut : <dossier>/docs/design/qa.md)")
    q.add_argument("--json", action="store_true", help="imprime le score en JSON, n'écrit rien")
    q.add_argument("--write", action="store_true", help="écrire dans un export brut sans --out")
    q.set_defaults(fn=cmd_qa)
    return p


def main(argv):
    args = parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
