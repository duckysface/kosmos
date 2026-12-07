#!/usr/bin/env python3
"""Commande `design` : audit, extraction de tokens, génération de code et graine d'un système de design.

    python scripts/design_audit.py audit <dossier> [--tokens f.json] [--out f.md] [--json] [--strict] [--write]
    python scripts/design_audit.py tokens <dossier> [--out f.json] [--write]
    python scripts/design_audit.py build <tokens.json> --out <dossier> [--targets css,tailwind,swift,kotlin,rust] [--split]
    python scripts/design_audit.py doc <projet> [--tokens f.json] [--write]
    python scripts/design_audit.py seed --famille a|b|c|d --name NOM --out <dossier>
    python scripts/design_audit.py qa <dossier> [--tokens f.json] [--out f.md] [--json] [--write]
    python scripts/design_audit.py package <ds> [--tokens f.json] [--namespace NOM] [--strict] [--write]

La source n'est jamais modifiée : audit et qa n'écrivent dans le dossier audité que s'il est déjà un projet Kosmos
(.agents/, DESIGN.md ou docs/design/) ; sinon, et sur un export de design brut, le rapport part dans un dossier
temporaire, sauf --out ou --write.
Codes de sortie : 0 ok · 1 échec en mode --strict · 2 erreur d'usage ou jetons invalides. Stdlib uniquement.
"""
import argparse
import datetime
import json
import os
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from design_check import (BLOCK, LOADER, MARKUP_EXT, MAX_UI_WEIGHTS, RULES, WARN, WEB_EXT,  # noqa: E402
                          JS_EXT, _files as _check_files, _interactive, _style_only, check_all,
                          form_report, motion_var_report, pair_report)
from design_color import luminance, parse_color, to_oklab  # noqa: E402
from design_dtcg import (_css_name, build_css, build_kotlin, build_rust, build_swift, build_tailwind,  # noqa: E402
                         contrast_matrix, leaves, load, resolve_value, validate)
from design_tokens import (SKIP_DIRS, STYLE_EXT, _is_token_file, _read, _style_files, cluster_colors,  # noqa: E402
                           _VAR_USE as _VAR_CALL, duration_ms, expand_vars, px_of, scan_styles, to_dtcg)
from design_package import (build_index, build_lint, build_manifest, check_doc, contrast_error,  # noqa: E402
                            components as _components, rust_components,  # noqa: E402
                            render_report)  # noqa: E402
from foundations import guard_source, looks_like_design_export  # noqa: E402
import safe_io  # noqa: E402  (écriture sûre : jamais à travers un lien ou une jonction)

SKILL = HERE.parent
TEMPLATES = SKILL / "templates" / "design"
OK = "✅"
MEMORY_LINE_RE = re.compile(r"^- Design audité le .*$", re.M)
TARGETS = ("css", "tailwind", "swift", "kotlin", "rust")
CSS_PARTS = ("colors", "typography", "spacing", "effects", "motion", "breakpoints")
# Première ligne de chaque tokens/*.css écrit par seed ou build --split : sans elle, le fichier est tenu pour
# retouché à la main et n'est jamais écrasé.
GENERATED_MARK = "/* kosmos:tokens — source : tokens.json ; modifier tokens.json puis relancer design build --split */"
# Premières lignes exactes des fichiers écrits par la 3.0.0 (en échappé : ce texte n'est plus jamais écrit).
# Un fichier qui commence ainsi est régénéré par build --split ; toute autre première ligne est gardée.
_LEGACY_TOKENS = "/* G\u00e9n\u00e9r\u00e9 par Kosmos \u00e0 partir de tokens.json : ne pas \u00e9diter \u00e0 la main. */"
LEGACY_MARKS = {"base.css": ("/* R\u00e8gles de base du syst\u00e8me de design. */",), "*": (_LEGACY_TOKENS,)}
DOC_START, DOC_END = "<!-- kosmos:tokens:start -->", "<!-- kosmos:tokens:end -->"

COMPUTED_LABELS = {
    "G01-CONTRAST": "Contraste texte/surface d'au moins 4,5:1",
    "G02-FIELD": "Bordure de champ d'au moins 3:1",
    "G03-FOCUS": "Focus clavier visible (:focus-visible)",
    "G04-HARDCODED": "Couleurs passant par des tokens (au moins 80 %)",
    "G05-UNDEFINED": "Variables CSS toutes définies",
    "G07-REDUCED": "Mouvement réduit respecté (prefers-reduced-motion)",
    "G08-SCALE": "Échelles de rayons, tailles et graisses contenues",
    "G09-SMALL": "Texte d'au moins 12 px",
    "FORM-VENDOR-MIX": "Aucune liste de sélecteurs ne mêle deux moteurs (::-webkit-…, ::-moz-…, ::picker)",
    "FORM-RANGE-APPEARANCE": "Curseur WebKit stylé avec appearance: none",
    "FORM-SELECT-NATIVE": "Listes déroulantes stylées (appearance, option)",
    "FORM-RANGE-NATIVE": "Curseurs stylés (accent-color ou bouton)",
    "FORM-COLOR-SCHEME": "Page sombre : color-scheme: dark pour les listes déroulantes",
}


def today():
    return datetime.date.today().isoformat()


def _write(path, text, root):
    """Écrit `text` (fins de ligne gardées). Sous `root` (projet audité, dossier de sortie choisi) : jamais à travers
    un lien ou une jonction, le fichier comme ses dossiers ; refus par safe_io.UnsafeWrite, rien n'est écrit."""
    root = Path(os.path.abspath(root))
    if not root.exists():
        root.mkdir(parents=True, exist_ok=True)
    safe_io.write_in(root, path, text)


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


def is_kosmos_project(root):
    """Projet déjà préparé : mémoire .agents/, DESIGN.md ou docs/design/ présents."""
    return (root / ".agents").is_dir() or (root / "DESIGN.md").is_file() or (root / "docs" / "design").is_dir()


def _report_dest(root, out, default, force_write):
    """(chemin, avertissement ou None) pour un rapport d'audit ou de QA. --out ou --write l'emportent ; un export
    brut est protégé par guard_source ; un dossier qui n'est pas un projet Kosmos ne reçoit rien non plus."""
    dest, warn = guard_source(root, out, default, force_write)
    if warn or force_write or out is not None or is_kosmos_project(root):
        return dest, warn
    tmp = Path(tempfile.mkdtemp(prefix="kosmos-")) / default
    return tmp, ("ce dossier n'est pas un projet Kosmos (ni .agents/, ni DESIGN.md, ni docs/design/) : rien n'est "
                 f"écrit dedans — rapport(s) écrit(s) sous {tmp.parent} (utiliser --out <chemin> ou --write pour "
                 "choisir)")


# --- audit ----------------------------------------------------------------------------------------------------

_RAW_COMPONENTS = {".vue", ".svelte", ".astro"}
_EXT_GROUPS = ((STYLE_EXT, "de style"), (WEB_EXT, "de page ou de composant"), (MARKUP_EXT, "HTML"))


def _ext_label(exts):
    for group, label in _EXT_GROUPS:
        if set(exts) == set(group):
            return label
    return "(" + ", ".join(sorted(exts)) + ")"


def _g01_unverified(tokens, pairs):
    """Raison pour laquelle G01 n'est pas vérifié, ou None. ✅ seulement si aucune couleur de texte n'est restée
    sans fond et qu'il y a des jetons ou au moins une paire mesurée."""
    pairs = pairs or {}
    if pairs.get("unresolved"):
        return "%d couleur(s) de texte sans fond trouvé" % pairs["unresolved"]
    return None if tokens or pairs.get("measured") else "ni jetons ni paire texte/fond mesurable"


def _form_why(forms):
    """Raisons « non vérifié » des règles FORM-* (None : la règle a de quoi être mesurée)."""
    if forms is None:
        return {rid: "listes déroulantes et curseurs non lus" for rid in COMPUTED_LABELS if rid.startswith("FORM-")}
    return {
        "FORM-VENDOR-MIX": None if forms["styles"] else "aucune règle CSS lue",
        "FORM-RANGE-APPEARANCE": None if forms["webkit"] else "aucun ::-webkit-slider-… stylé",
        "FORM-SELECT-NATIVE": None if forms["selects"] else "aucune liste déroulante <select> lue",
        "FORM-RANGE-NATIVE": None if forms["ranges"] else "aucun curseur type=\"range\" lu",
        "FORM-COLOR-SCHEME": ("aucune liste déroulante <select> lue" if not forms["selects"] else
                              None if forms["page"] or forms["dark_declared"] else "fond de page non mesuré"),
    }


def _verdicts(findings, files, tokens, scan, pairs, motion_unresolved=0, forms=None):
    """(sains, non vérifiés). Une règle n'est ✅ que si au moins un fichier qu'elle vise a été lu (ou, pour les
    garde-fous calculés, si son échantillon n'est pas vide) ; sinon elle part dans « Non vérifié ».
    `pairs` : le `pair_report` du code (mesurées, sans fond trouvé, fond supposé). `motion_unresolved` : durées en
    variable non résolues ; sans constat MOTION-LONG, la règle passe alors en « non vérifié »."""
    hit = {f.rule for f in findings}
    exts = {e for _r, e, _t in files}
    colors_read = bool(scan.get("colors")) or scan.get("hardcoded", {}).get("colors", 0) > 0
    nothing = "aucun fichier de style ni de balisage lu"
    computed_why = {
        "G01-CONTRAST": _g01_unverified(tokens, pairs),
        "G02-FIELD": None if tokens else "pas de jetons : bordures de champ non mesurées",
        "G03-FOCUS": None if any(_interactive(t, e) for _r, e, t in files) else "aucun élément interactif lu",
        "G04-HARDCODED": None if colors_read else "aucune couleur lue",
        **_form_why(forms),
    }
    sain, unverified = [], []
    items = [(r.id, "aucune occurrence", None if exts & r.exts else "aucun fichier %s lu" % _ext_label(r.exts))
             for r in RULES]
    if motion_unresolved:
        items = [(rid, text, why or "%d durée(s) en variable non résolue(s)" % motion_unresolved
                  if rid == "MOTION-LONG" else why) for rid, text, why in items]
    items += [(rid, text, computed_why[rid] if rid in computed_why else (None if files else nothing))
              for rid, text in COMPUTED_LABELS.items()]
    for rid, text, why in items:
        if rid in hit:
            continue
        if why:
            unverified.append(f"`{rid}` — {text} : non vérifié ({why})")
        else:
            sain.append(f"`{rid}` — {text}")
    raw = sorted(r for r, e, _t in files if e in _RAW_COMPONENTS)
    if raw:
        unverified.append("Fichiers .vue, .svelte ou .astro (%d) : lus comme du texte brut, blocs <style> à portée "
                          "locale et classes liées non analysés en détail : non vérifié" % len(raw))
    return sain, unverified


def matrix_markdown(tokens):
    lines = ["| Texte | Surface | Ratio | OK |", "|---|---|---|---|"]
    lines += [f"| {r['text']} | {r['surface']} | {r['ratio']:.2f} | {OK if r['ok'] else BLOCK} |"
              for r in contrast_matrix(tokens)]
    return "\n".join(lines)


def render_audit(root, findings, scan, tokens, date, files=(), pairs=None, motion_unresolved=0, forms=None):
    blocks = [f for f in findings if f.level == BLOCK]
    warns = [f for f in findings if f.level == WARN]
    sain, unverified = _verdicts(findings, list(files), tokens, scan, pairs, motion_unresolved, forms)

    def line(f):
        return f"- [ ] `{f.rule}` {f.message}" + (f" ({f.where})" if f.where else "")

    lines = [f"# Audit design — {date}", "",
             f"Contrôlé sur `{root.name}/`. ✅ sain · ⚠️ à corriger · ❌ bloquant pour la livraison design "
             "(jamais pour le backend : seule la sécurité bloque le backend) · non vérifié : l'outil n'a rien pu "
             "mesurer, ce n'est pas un ✅.", "",
             f"**Bilan : {len(sain)} ✅, {len(warns)} ⚠️, {len(blocks)} ❌, {len(unverified)} non vérifié**", ""]
    lines += ["## ❌ Bloquant pour la livraison", ""] + ([line(f) for f in blocks] or ["- rien"]) + [""]
    lines += ["## ⚠️ À corriger", ""] + ([line(f) for f in warns] or ["- rien"]) + [""]
    lines += ["## ✅ Sain", ""] + ([f"- {s}" for s in sain] or ["- rien de vérifié"]) + [""]
    lines += ["## Non vérifié", ""] + ([f"- {s}" for s in unverified] or ["- rien"]) + [""]
    colors_read = bool(scan.get("colors")) or scan.get("hardcoded", {}).get("colors", 0) > 0
    cover = (f"{round(scan['coverage']['colors'] * 100)} %" if colors_read
             else "non mesurée (aucune couleur lue)")
    lines += ["## Tokens mesurés", "", f"- Fichiers de style lus : {scan.get('files', 0)}",
              f"- Couverture des couleurs par des tokens : {cover}"]
    top = scan.get("colors", [])[:10]
    if top:
        lines += ["", "Couleurs les plus fréquentes :", "", "| Couleur | Usages | Fichiers |", "|---|---|---|"]
        lines += [f"| `{c['value']}` | {c['count']} | {c['files']} |" for c in top]
    blocking = {n for f in findings if f.rule == "G05-UNDEFINED" for n in re.findall(r"--[\w-]+", f.message)}
    undefined = scan.get("undefined_vars", [])
    bare = [v for v in undefined if v in blocking]
    with_fallback = [v for v in undefined if v not in blocking]
    lines += ["", "Variables non définies : " + (", ".join(f"`{v}`" for v in bare) if bare else "aucune")]
    if with_fallback:
        lines += ["Variables sans définition mais utilisées avec une valeur de repli (non bloquant) : "
                  + ", ".join(f"`{v}` (définie avec repli)" for v in with_fallback)]
    lines.append("")
    if tokens is not None:
        lines += ["## Matrice de contrastes", ""]
        try:
            lines += [matrix_markdown(tokens)]
        except (ValueError, KeyError) as e:
            lines += [f"Matrice indisponible : {e}"]
        lines.append("")
    return "\n".join(lines), (len(sain), len(warns), len(blocks), len(unverified))


def update_memory(root, date, counts):
    index = root / ".agents" / "memory" / "MEMORY.md"
    if not index.is_file():
        return False
    n_ok, n_warn, n_block, n_nv = counts
    line = (f"- Design audité le {date} : {n_ok} ✅, {n_warn} ⚠️, {n_block} ❌, {n_nv} non vérifié — "
            "voir docs/design/audit.md")
    text = index.read_text(encoding="utf-8")
    if MEMORY_LINE_RE.search(text):
        text = MEMORY_LINE_RE.sub(lambda _m: line, text, count=1)
    else:
        text = text.rstrip("\n") + "\n" + line + "\n"
    _write(index, text, root)
    return True


def _inside(path, root):
    try:
        Path(path).resolve().relative_to(root)
        return True
    except ValueError:
        return False


def cmd_audit(args):
    root = _root(args.dossier)
    dest, warn = _report_dest(root, args.out, "docs/design/audit.md", args.write)
    if warn:
        print(f"⚠ {warn}", file=sys.stderr)
    tokens_path = Path(args.tokens) if args.tokens else _find_tokens_path(root)
    tokens = None
    if tokens_path is not None:
        try:
            tokens = load(tokens_path)
        except (OSError, ValueError) as e:
            if args.tokens:
                print(f"Jetons illisibles : {e}", file=sys.stderr)
                return 2
            print(f"⚠ Jetons trouvés mais illisibles, ignorés ({tokens_path}) : {e}", file=sys.stderr)
    scan = scan_styles(root)
    forms = form_report(root, scan.get("vars_defined", {}))      # calculé une fois : constats et « non vérifié »
    findings = check_all(root, tokens=tokens, forms=forms)
    files = list(_check_files(root))
    pairs = pair_report(root, scan.get("vars_defined", {}))
    date = today()
    motion = motion_var_report(root, scan.get("vars_defined", {}))["unresolved"]
    text, counts = render_audit(root, findings, scan, tokens, date, files, pairs, motion, forms)
    if warn is None and _inside(dest, root):    # mémoire mise à jour ensuite : refus avant d'écrire le rapport
        bad = safe_io.first_unsafe(root, [".agents/memory/MEMORY.md"])
        if bad:
            raise safe_io.refused(root / bad)
    _write(dest, text, root)
    # La mémoire du dossier audité n'est touchée que si le rapport y est écrit (jamais quand --out sort de la
    # source, ni quand l'écriture a été détournée : export brut ou dossier hors projet Kosmos).
    memory = update_memory(root, date, counts) if warn is None and _inside(dest, root) else False
    if args.json:
        print(json.dumps({"counts": {OK: counts[0], WARN: counts[1], BLOCK: counts[2], "non vérifié": counts[3]},
                          "findings": [f.__dict__ for f in findings], "scan": scan,
                          "out": str(dest)}, ensure_ascii=False, indent=2))
    else:
        print(f"Audit design : {counts[0]} ✅, {counts[1]} ⚠️, {counts[2]} ❌, {counts[3]} non vérifié — {root}")
        for f in [x for x in findings if x.level == BLOCK][:10]:
            print(f"  {f.level} {f.rule} {f.message}" + (f" ({f.where})" if f.where else ""))
        print(f"→ {dest}" + (" (mémoire mise à jour)" if memory else ""))
    return 1 if args.strict and counts[2] else 0


# --- tokens ---------------------------------------------------------------------------------------------------

def cmd_tokens(args):
    root = _root(args.dossier)
    dest = _guarded(root, args.out, "docs/design/tokens-extraits.json", args.write)
    scan = scan_styles(root)
    _write(dest, json.dumps(to_dtcg(scan), ensure_ascii=False, indent=2) + "\n", root)
    groups = cluster_colors(scan.get("colors", []))
    print(f"{len(scan.get('colors', []))} couleur(s), {len(groups)} groupe(s) proche(s), "
          f"couverture par tokens {round(scan['coverage']['colors'] * 100)} %")
    print(f"→ {dest}")
    return 0


# --- build ----------------------------------------------------------------------------------------------------

def _skipped_by_audit(out):
    """Nom du dossier de --out que l'audit ignore (build, dist…), ou None."""
    return next((part for part in Path(out).resolve().parts if part in SKIP_DIRS), None)


def split_files(tokens):
    """{chemin relatif : contenu} des fichiers CSS d'un design-system, identiques pour seed et build --split."""
    files = {f"tokens/{key}.css": text for key, text in split_css(build_css(tokens)).items()}
    files["tokens/base.css"] = base_css(tokens)
    return files


STYLES_CSS = "".join(f'@import "./tokens/{n}.css";\n' for n in (*CSS_PARTS, "base"))


def write_split(tokens, ds):
    """Écrit tokens/*.css et styles.css dans ds. Un fichier existant sans GENERATED_MARK en première ligne est gardé
    tel quel (retouché à la main), sauf s'il porte l'en-tête exact de la 3.0.0 (LEGACY_MARKS) : il est alors
    régénéré. styles.css ne dépend pas des tokens : écrit seulement s'il manque.
    Renvoie (écrits, gardés, mis à jour depuis la 3.0.0)."""
    written, kept, upgraded = [], [], []
    for rel, text in split_files(tokens).items():
        path = ds / rel
        if path.exists():
            first = path.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0].rstrip("\r")
            if first in LEGACY_MARKS.get(path.name, LEGACY_MARKS["*"]):
                _write(path, text, ds)
                upgraded.append(path)
                continue
            if first != GENERATED_MARK:
                kept.append(path)
                continue
        _write(path, text, ds)
        written.append(path)
    if not (ds / "styles.css").exists():
        _write(ds / "styles.css", STYLES_CSS, ds)
        written.append(ds / "styles.css")
    return written, kept, upgraded


def cmd_build(args):
    if args.targets is None:
        args.targets = "css" if args.split else ",".join(TARGETS)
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
              "swift": ("Theme.swift", build_swift), "kotlin": ("Theme.kt", build_kotlin),
              "rust": ("theme.rs", build_rust)}
    kept = []
    for t in targets:
        if t == "css" and args.split:
            written, kept, upgraded = write_split(tokens, out)
            for path in written:
                print(f"→ {path}")
            for path in upgraded:
                print(f"→ {path} (mis à jour : ancien en-tête 3.0.0)")
            continue
        name, fn = makers[t]
        _write(out / name, fn(tokens), out)
        print(f"→ {out / name}")
    skipped = _skipped_by_audit(out)
    if skipped and not args.split:
        print(f"⚠ {out} est dans un dossier « {skipped} » : ce dossier est ignoré par l'audit (design audit, qa) ; "
              "les fichiers écrits ici ne seront pas mesurés.", file=sys.stderr)
    if kept:
        print("Fichier(s) non écrasé(s) : la première ligne n'est plus l'en-tête kosmos:tokens.")
        for path in kept:
            print(f"  - {path} (modifié à la main, gardé)")
        print("Reporter la retouche dans tokens.json, supprimer le fichier, puis relancer design build --split.")
        return 1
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
        elif name.startswith(("type-", "font-")):          # font-line-height-* : interlignes
            key = "typography"
        elif name.startswith(("space-", "size-")):        # size-measure, size-control-* : layout et contrôles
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
        body = [GENERATED_MARK, ":root {"]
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


# Listes déroulantes et curseurs (references/design-craft.md § 3.1) : chaque pseudo-élément propre à un moteur
# a sa propre règle (une liste qui mêle ::-webkit-… et ::-moz-… est jetée par tous les navigateurs), et la liste
# personnalisable (appearance: base-select, ::picker(select)) vit dans son @supports : un navigateur qui ne la
# connaît pas garde la liste classique stylée au-dessus.
_FORMS = """
/* Thème des contrôles natifs : liste ouverte, barres de défilement, champs. */
:root {
  color-scheme: %(scheme)s;
}

input[type="checkbox"], input[type="radio"], input[type="range"], progress {
  accent-color: var(--color-accent-fill);
}

/* Liste déroulante : flèche dessinée en currentColor (suit la couleur du texte), place réservée à droite. */
select {
  -webkit-appearance: none;
  appearance: none;
  background-color: var(%(field)s);
  color: var(--color-text-body);
  border: 1px solid var(--color-border-field);
  border-radius: var(%(r_control)s);
  font-family: inherit;
  padding-inline-start: var(%(pad)s);
  padding-inline-end: calc(var(%(pad)s) * 2.5);
  background-image: linear-gradient(45deg, transparent 50%%, currentColor 50%%),
    linear-gradient(135deg, currentColor 50%%, transparent 50%%);
  background-position: calc(100%% - 20px) 50%%, calc(100%% - 15px) 50%%;
  background-size: 5px 5px, 5px 5px;
  background-repeat: no-repeat;
}

/* Écriture de droite à gauche : la place réservée passe à gauche (padding logique), la flèche aussi. */
select:dir(rtl) {
  background-position: 10px 50%%, 15px 50%%;
}

/* Liste ouverte classique : seules ces couleurs passent (Chromium, Firefox ; Safari macOS garde le menu système). */
option {
  background-color: var(%(picker)s);
  color: var(--color-text-body);
}

/* Liste personnalisable (Chromium 135+) : liste ouverte, option survolée et option choisie aux couleurs des jetons. */
@supports (appearance: base-select) {
  select, ::picker(select) {
    appearance: base-select;
  }

  select {
    background-image: none;
    padding-inline-end: var(%(pad)s);
  }

  ::picker(select) {
    background-color: var(%(picker)s);
    color: var(--color-text-body);
    border: 1px solid var(--color-border-default);
    border-radius: var(%(r_picker)s);
    box-shadow: var(%(shadow)s);
  }

  option:hover, option:focus-visible {
    background-color: var(%(hover)s);
    color: var(--color-text-strong);
  }

  option:checked {
    background-color: var(--color-accent-fill);
    color: var(--color-accent-fg);
  }
}

/* Curseur : une règle par moteur ; bouton de 24 px (WCAG 2.5.8), focus par la règle :focus-visible commune. */
input[type="range"] {
  -webkit-appearance: none;
  appearance: none;
  background: transparent;
  cursor: pointer;
}

input[type="range"]::-webkit-slider-runnable-track {
  height: 6px;
  border-radius: var(%(r_track)s);
  background-color: var(--color-border-field);
}

input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 24px;
  height: 24px;
  margin-top: -9px;
  border-radius: 50%%;
  border: 2px solid var(%(edge)s);
  background-color: var(--color-accent-fill);
}

input[type="range"]::-moz-range-track {
  height: 6px;
  border-radius: var(%(r_track)s);
  background-color: var(--color-border-field);
}

input[type="range"]::-moz-range-progress {
  height: 6px;
  border-radius: var(%(r_track)s);
  background-color: var(--color-accent-fill);
}

input[type="range"]::-moz-range-thumb {
  width: 24px;
  height: 24px;
  border-radius: 50%%;
  border: 2px solid var(%(edge)s);
  background-color: var(--color-accent-fill);
}
"""


def _pick(tokens, group, prefer, among=None):
    """Nom de variable CSS du premier token préféré qui existe dans `group` (sinon le premier du groupe)."""
    node = tokens
    for part in group:
        node = node.get(part, {}) if isinstance(node, dict) else {}
    names = [k for k in node if not k.startswith("$")] if isinstance(node, dict) else []
    if among:
        names = [n for n in names if n in among] or names
    name = next((n for n in prefer if n in names), names[0] if names else None)
    if name is None:
        return None
    ttype = "color" if group[:1] == ("role",) else "dimension"
    return _css_name(group + (name,), ttype)


def _color_scheme(tokens):
    """« dark » ou « light » selon la luminance de la surface de page ; à défaut, le thème déclaré ; sinon None."""
    surfaces = tokens.get("role", {}).get("surface", {})
    node = surfaces.get("page") or next((v for k, v in surfaces.items() if not k.startswith("$")), None)
    try:
        rgba = parse_color(resolve_value(tokens, node["$value"])) if isinstance(node, dict) else None
    except (ValueError, KeyError):
        rgba = None
    if rgba is not None:
        lum = luminance(rgba[:3])
        return "dark" if 1.05 / (lum + 0.05) > (lum + 0.05) / 0.05 else "light"
    ext = (tokens.get("$extensions") or {}).get("kosmos") or {}
    return ext.get("theme") if ext.get("theme") in ("dark", "light") else None


def forms_css(tokens):
    """Règles des listes déroulantes et des curseurs, valeurs tirées des jetons (variables émises par build_css)."""
    ext = (tokens.get("$extensions") or {}).get("kosmos") or {}
    surfaces = set(ext.get("surfaces") or [])
    picker = _pick(tokens, ("role", "surface"), ("raised", "card", "panel", "control", "page"), surfaces)
    hover_prefer = [n for n in ("active", "control-hover", "selection", "raised", "card", "sunken", "panel")
                    if "--color-surface-" + n != picker]
    hover = _pick(tokens, ("role", "surface"), hover_prefer, surfaces - {picker[len("--color-surface-"):]})
    scheme = _color_scheme(tokens)
    css = _FORMS % {
        "scheme": scheme or "light dark",
        "field": _pick(tokens, ("role", "surface"), ("control", "card", "raised", "page"), surfaces),
        "picker": picker, "hover": hover,
        "edge": _pick(tokens, ("role", "surface"), ("page", "app", "canvas", "shell", "card"), surfaces),
        "r_control": _pick(tokens, ("radius",), ("control", "field", "box", "badge")),
        "r_picker": _pick(tokens, ("radius",), ("block", "card", "panel", "box", "tile")),
        "r_track": _pick(tokens, ("radius",), ("full", "pill", "control", "field")),
        "shadow": _pick(tokens, ("shadow",), ("float", "md", "lg", "whisper", "sm")),
        "pad": _pick(tokens, ("space",), ("16", "12", "14", "20")),
    }
    if "color-scheme" in build_css(tokens):          # déjà émis par les jetons : pas de doublon
        css = re.sub(r"\n/\*[^\n]*\*/\n:root \{\n  color-scheme: [^;]+;\n\}\n", "\n", css, count=1)
    return css


def base_css(tokens):
    """base.css selon le type de l'anneau : `shadow` -> box-shadow, `border` -> outline (jamais outline sur une
    ombre : la déclaration serait invalide et le focus disparaîtrait). Puis listes déroulantes et curseurs."""
    ring = tokens["role"]["focus"]["ring"]["$type"]
    mobile = resolve_value(tokens, tokens["breakpoint"]["mobile"]["$value"])
    return (GENERATED_MARK + "\n" + _BASE_HEAD % {"mobile": mobile}
            + (_FOCUS_SHADOW if ring == "shadow" else _FOCUS_BORDER) + forms_css(tokens))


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
            "TOKENS": tokens_block(tokens),
            "FOCUS": "une ombre, posée en box-shadow" if ring == "shadow" else "un trait, posé en outline"}


def _leaf_values(tokens, group, ttype=None):
    """[(nom, valeur résolue)] des feuilles d'un groupe (chemin pointé), filtrées par $type si donné."""
    node = tokens
    for key in group.split("."):
        node = node.get(key) if isinstance(node, dict) else None
    if not isinstance(node, dict):
        return []
    out = []
    for path, leaf in leaves(node):
        if ttype is None or leaf.get("$type") == ttype:
            out.append((".".join(path), resolve_value(tokens, leaf["$value"])))
    return out


def _named(pairs):
    """« badge 6px · card 10px » ; le nom est omis quand il répète la valeur (« 11 » -> « 11px »)."""
    if not pairs:
        return "aucun"
    return " · ".join(str(value) if re.fullmatch(re.escape(name.replace("-", ".")) + r"[a-z%]*", str(value)) else f"{name} {value}"
                      for name, value in pairs)


def tokens_block(tokens):
    """Contenu du bloc kosmos:tokens de DESIGN.md (sans les marqueurs), tiré de tokens.json."""
    lines = ["Valeurs tirées de `design-system/tokens.json`. Ce bloc est régénéré par `kosmos design doc --write` :",
             "modifier tokens.json, pas ce bloc.", "", "Couleurs de rôle :", ""]
    colors = _leaf_values(tokens, "role", "color")
    if colors:
        lines += ["| Rôle | Variable | Valeur |", "|---|---|---|"]
        lines += [f"| {name} | `{_css_name(('role', *name.split('.')), 'color')}` | {value} |"
                  for name, value in colors]
    else:
        lines.append("aucune")
    lines += ["",
              "- Échelle de texte : " + _named(_leaf_values(tokens, "type.size")),
              "- Graisses : " + _named(_leaf_values(tokens, "type.weight"))]
    display = _leaf_values(tokens, "type.weight-display")
    if display:
        lines.append("- Graisses display : " + _named(display))
    lines += ["- Espacements : " + _named(_leaf_values(tokens, "space")),
              "- Rayons : " + _named(_leaf_values(tokens, "radius")),
              "- Durées : " + _named(_leaf_values(tokens, "motion", "duration"))]
    return "\n".join(lines)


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
    _write(ds / "tokens.json", json.dumps(tokens, ensure_ascii=False, indent=2) + "\n", out)
    write_split(tokens, ds)
    values = seed_values(args.name, args.famille, tokens)
    _write(out / "DESIGN.md", fill("DESIGN.md", values), out)
    _write(out / "docs" / "design" / "brand.md", fill("brand.md", values), out)
    print(f"Graine famille {args.famille.upper()} « {args.name} » → {out}")
    return 0


# --- doc ------------------------------------------------------------------------------------------------------

_DOC_HELP = (f"Ajouter dans DESIGN.md, à l'endroit voulu (par exemple une section « Valeurs des tokens » en fin de "
             f"fichier), deux lignes seules :\n  {DOC_START}\n  {DOC_END}\npuis relancer design doc --write.")


def cmd_doc(args):
    root = _root(args.projet)
    tokens_path = Path(args.tokens) if args.tokens else root / "design-system" / "tokens.json"
    if not tokens_path.is_file():
        print(f"Jetons introuvables : {tokens_path} (indiquer le fichier avec --tokens). Rien n'est écrit.",
              file=sys.stderr)
        return 2
    try:
        tokens = load(tokens_path)
    except (OSError, ValueError) as e:
        print(f"Jetons illisibles : {e}. Rien n'est écrit.", file=sys.stderr)
        return 2
    errors = validate(tokens)
    if errors:
        print("Jetons invalides, rien n'est écrit :", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 2
    try:
        block = tokens_block(tokens)
    except (KeyError, TypeError, ValueError) as e:
        print(f"Jetons non résolus ({e}). Rien n'est écrit.", file=sys.stderr)
        return 2
    design = root / "DESIGN.md"
    if not args.write:
        print(block)
    if not design.is_file():
        print(f"DESIGN.md introuvable : {design}. Rien n'est écrit. Créer DESIGN.md (design seed le fait pour un "
              f"nouveau projet), puis :\n{_DOC_HELP}", file=sys.stderr if not args.write else sys.stdout)
        return 1
    with open(design, encoding="utf-8", newline="") as f:
        text = f.read()
    start, end = text.find(DOC_START), text.find(DOC_END)
    if text.count(DOC_START) != 1 or text.count(DOC_END) != 1 or end < start:
        print(f"Marqueurs absents ou en double dans {design} : rien n'est écrit.\n{_DOC_HELP}",
              file=sys.stderr if not args.write else sys.stdout)
        return 1
    if not args.write:
        print(f"\n(aperçu seulement : relancer avec --write pour remplacer le bloc de {design})", file=sys.stderr)
        return 0
    nl = "\r\n" if "\r\n" in text else "\n"
    new = text[:start] + DOC_START + nl + block.replace("\n", nl) + nl + text[end:]
    if new == text:
        print(f"DESIGN.md déjà à jour ({tokens_path}) → {design}")
        return 0
    _write(design, new, root)
    print(f"Bloc des tokens régénéré depuis {tokens_path} → {design}")
    if text.startswith("---"):
        print("L'en-tête YAML de DESIGN.md (tailles, graisses, espacements, rayons) n'est pas régénéré : "
              "à relire à la main.")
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
    rust = rust_components(ds)
    rust_only = bool(rust) and not _components(ds)         # pas de .d.ts : index.js et lint JSX n'ont rien à décrire
    outputs = {"manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"}
    if not rust_only:
        outputs = {"components/index.js": build_index(ds), **outputs,
                   "adherence.oxlintrc.json": json.dumps(lint, ensure_ascii=False, indent=2) + "\n"}
    reason = contrast_error(tokens)
    warnings = [f"matrice de contraste non calculée (contrast: [] dans le manifest) : {reason}"] if reason else []
    if rust:
        warnings.append("composants .rs : index, lint et manifeste non vérifiés (%d fichier(s) : %s%s)"
                        % (len(rust), ", ".join(rust[:5]), ", …" if len(rust) > 5 else ""))
    print(render_report(ds, manifest, findings, list(outputs), warnings))
    if args.write:
        for rel, text in outputs.items():
            _write(ds / rel, text, ds)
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
FIELD_FLOOR_PX = 16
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
    """items = (libellé, points, max, heuristique) ; points None = non vérifié, et le 4e champ donne la raison.
    -> (total ou None si rien n'est mesuré, justification, max mesuré)."""
    total, measured, text = 0, 0, []
    for label, pts, mx, extra in items:
        if pts is None:
            text.append("%s : non vérifié (%s)" % (label, extra))
            continue
        total += pts
        measured += mx
        text.append("%s %g/%g%s" % (label, pts, mx, HEUR if extra else ""))
    return (total if measured else None), " · ".join(text), measured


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
        ramp = ("rampe neutre (%d paliers)" % len(steps), 3 if len(steps) >= 5 and mono else 0, 3, True)
    elif colors:
        grays = {c["value"] for c in colors if (p := parse_color(c["value"])) and p[3] >= 1
                 and max(p[:3]) - min(p[:3]) <= 12}
        ramp = ("rampe neutre (%d gris distincts)" % len(grays), 3 if len(grays) >= 5 else 0, 3, True)
    else:
        ramp = ("rampe neutre", None, 3, "aucune couleur lue")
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
    accent = (note, _share_points(share), 3, True) if tot else ("accent", None, 3, "aucun usage de couleur mesuré")
    if _group(tokens, "role", "signal"):
        sig = [v for p, v in _group(tokens, "role", "signal") if "soft" not in p[-1] and not p[-1].startswith("on")]
        dupes = len(sig) - len({str(v).lower() for v in sig})
        signals = ("signaux (%d rôles, %d doublon(s))" % (len(sig), dupes), max(0, 3 - dupes), 3, True)
    elif colors:
        n = len(cluster_colors(_saturated(colors)))
        signals = ("signaux (%d teintes saturées)" % n, 3 if n <= 6 else 2 if n <= 10 else 1 if n <= 14 else 0, 3,
                   True)
    else:
        signals = ("signaux", None, 3, "aucune couleur lue")
    if _group(tokens, "role", "surface"):
        ext = (tokens.get("$extensions") or {}).get("kosmos") or {}
        names = ext.get("surfaces") or [p[-1] for p, _v in _group(tokens, "role", "surface") if p[-1] != "scrim"]
        vals = [v for p, v in _group(tokens, "role", "surface") if p[-1] in names]
    else:
        vals = [v for n, v in scan.get("vars_defined", {}).items() if re.search(r"surface|(?:^|-)bg(?:-|$)", n)]
    levels = sorted({round(to_oklab(c[:3])[0], 4) for v in vals if isinstance(v, str)
                     and (c := parse_color(v)) and c[3] >= 1})
    deltas = [b - a for a, b in zip(levels, levels[1:])]
    if not vals:
        surfaces = ("surfaces", None, 3, "aucune surface déclarée")
    elif len(levels) >= 3:
        ratio = max(deltas) / min(deltas)
        surfaces = ("surfaces (%d paliers, écart max/min %.1f)" % (len(levels), ratio),
                    3 if ratio <= 3.5 else 2 if ratio <= 5 else 1, 3, True)
    else:
        surfaces = ("surfaces (%d palier(s), 3 requis)" % len(levels), 0, 3, True)
    return _parts(ramp, accent, signals, surfaces)


def _families(tokens, scan):
    names = set()
    for _p, v in _group(tokens, "type", "family"):
        first = v if isinstance(v, str) else (v or [""])[0]
        names.add(first.split(",")[0].strip("\"' ").lower())
    names |= {str(f).lower() for f in _items(scan, "font_families")}
    return {n for n in names if n and not n.startswith("<") and not any(k in n for k in _MONO)}


def _ui_weights(tokens, scan):
    """Graisses d'interface : celles du code si le code en déclare, sinon celles des tokens moins les graisses
    réservées à la display (`$extensions.kosmos.graisses_display`)."""
    named = {"bold": 700, "bolder": 700, "normal": 400, "lighter": 300}
    used = {w if isinstance(w, int) else named.get(w, 400) for w in _items(scan, "font_weights")}
    if used:
        return used
    ext = ((tokens or {}).get("$extensions") or {}).get("kosmos") or {}
    display = set(ext.get("graisses_display") or [])
    return {int(v) for _p, v in _group(tokens, "type", "weight") if str(v).isdigit()} - display


def _var_decls(sources, prop):
    """Valeurs des déclarations `prop: …var(…)…` hors fichiers de tokens (les valeurs en dur sont dans le scan)."""
    rx = re.compile(r"(?<![\w-])" + prop + r"\s*:\s*([^;}\n\"'<>]*var\([^;}\n\"'<>]*)")
    return [m.group(1) for _r, t, tok in sources if not tok for m in rx.finditer(t)]


def _e2(tokens, scan, sources):
    defined = scan.get("vars_defined", {})
    fams = _families(tokens, scan)
    weights = _ui_weights(tokens, scan)
    tok_sizes = set(_tok_px(tokens, "type", "size"))
    used_sizes = _items(scan, "font_sizes_px") + [
        v for raw in _var_decls(sources, "font-size") if (v := px_of(raw, defined, font_context=True)) is not None]
    # Avec une échelle de tokens, 16 px est le plancher des champs (pas de zoom forcé sur mobile) : ni compté hors
    # échelle, ni compté parmi les tailles. Sans tokens, 16 px reste une taille de texte comme une autre.
    sizes = sorted(tok_sizes | {s for s in used_sizes if not tok_sizes or s != FIELD_FLOOR_PX})
    if tok_sizes:
        off = [s for s in used_sizes if s not in tok_sizes and s != FIELD_FLOOR_PX]
        off_item = ("%d hors échelle" % len(off), 0 if off else 1, 1, False) if used_sizes else \
            ("tailles hors échelle", None, 1, "aucune taille de texte déclarée dans le code")
    elif sizes:
        off = [s for s in sizes if s != int(s)]
        off_item = ("%d taille(s) fractionnaire(s)" % len(off), 0 if off else 1, 1, False)
    else:
        off_item = ("tailles hors échelle", None, 1, "aucune taille de texte lue")
    pos = [s for s in sizes if s > 0]
    texts = [t for _r, t, tok in sources if not tok]
    spacing = [m.group(1) for t in texts for m in re.finditer(r"letter-spacing\s*:\s*" + _NUMQ + r"\s*(?:px|rem)\b", t)]
    ems = [m.group(1) for t in texts for m in re.finditer(r"letter-spacing\s*:\s*" + _NUMQ + r"\s*(?:em|%)", t)]
    ems += [v for _p, v in _group(tokens, "type", "tracking") if str(v).endswith(("em", "%"))]
    for raw in _var_decls(sources, "letter-spacing"):
        v = (expand_vars(raw, defined) or "").strip().lower()
        if re.fullmatch(_NUMQ + r"\s*(?:px|rem)", v):
            spacing.append(v)
        elif re.fullmatch(_NUMQ + r"\s*(?:em|%)", v):
            ems.append(v)
    ratio = (max(pos) / min(pos)) if pos else 0
    return _parts(
        ("familles (%d)" % len(fams), 2 if len(fams) <= 2 else 0, 2, False) if fams else
        ("familles", None, 2, "aucune police choisie ; « <à choisir> » ne compte pas"),
        ("graisses UI (%d)" % len(weights), 2 if len(weights) <= MAX_UI_WEIGHTS else
         1 if len(weights) == MAX_UI_WEIGHTS + 1 else 0, 2, False) if weights else
        ("graisses UI", None, 2, "aucune graisse lue"),
        ("tailles (%d)" % len(sizes), 2 if len(sizes) <= 10 else 1 if len(sizes) <= 12 else 0, 2, False) if sizes
        else ("tailles", None, 2, "aucune taille de texte lue"),
        off_item,
        ("contraste d'échelle ×%.1f" % ratio, 2 if 2 <= ratio <= 6 else 0, 2, True) if len(pos) >= 2 else
        ("contraste d'échelle", None, 2, "moins de deux tailles en px"),
        ("tracking en em", 1 if not spacing else 0, 1, True) if ems or spacing else
        ("tracking en em", None, 1, "aucun letter-spacing lu"),
        ("capitales rares", 1 if sum(len(re.findall(r"text-transform\s*:\s*uppercase", t)) for t in texts) <= 5
         else 0, 1, True) if texts else ("capitales rares", None, 1, "aucun style hors tokens lu"),
        ("tnum", 1 if any(re.search(r"tabular-nums|tnum", t) for _r, t, _k in sources) else 0, 1, False)
        if sources else ("tnum", None, 1, "aucun fichier de style lu"))


def _e4(tokens, scan, sources):
    radii = sorted(set(_tok_px(tokens, "radius")) | set(_items(scan, "radii_px")))
    steps = [r for r in radii if 0 < r < 100]
    texts = [t for _r, t, tok in sources if not tok]
    defined = scan.get("vars_defined", {})
    widths = []
    for t in texts:
        for m in re.finditer(r"(?<![\w-])border(?:-(?:top|right|bottom|left))?(?:-width)?\s*:\s*([^;}\n\"'<>]+)",
                             t):
            value = expand_vars(m.group(1), defined) or m.group(1)   # variable introuvable : le reste compte
            widths += [w for word in value.split() if (w := px_of(word, {})) is not None and w > 0]
    shadows = {json.dumps(v, sort_keys=True) if not isinstance(v, str) else " ".join(v.split())
               for _p, v in _group(tokens, "shadow")} | set(_items(scan, "shadows"))
    return _parts(
        ("rayons (%d)" % len(radii), 3 if len(radii) <= 7 else 0, 3, False) if radii else
        ("rayons", None, 3, "aucun rayon lu"),
        ("rayons emboîtés", 1 if all(b / a >= 1.3 for a, b in zip(steps, steps[1:])) else 0, 1, True)
        if len(steps) >= 2 else ("rayons emboîtés", None, 1, "moins de deux rayons"),
        ("filets ≤ 1 px", 2 if all(w <= 1 for w in widths) else 0, 2, True) if widths else
        ("filets ≤ 1 px", None, 2, "aucune bordure en px lue"),
        ("ombres (%d)" % len(shadows), 2 if len(shadows) <= 2 else 1 if len(shadows) <= 4 else 0, 2, True)
        if shadows else ("ombres", None, 2, "aucune ombre lue"))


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
    colors_read = bool(scan.get("colors")) or scan.get("hardcoded", {}).get("colors", 0) > 0
    items = [("couleurs via tokens %d %%" % round(cov * 100), max(0, 4 - int((1 - cov) * 10 + 1e-9)), 4, False)
             if colors_read else ("couleurs via tokens", None, 4, "aucune couleur lue"),
             ("px en dur %d %%" % round(share * 100), 2 if share <= 0.05 else 0, 2, False) if hard + refs else
             ("px en dur", None, 2, "aucune valeur en px ni référence de token lue")]
    if ds is None:
        items += [("doc = code", None, 2, "pas de design system"), ("paquet", None, 2, "pas de design system")]
    elif not tokens:
        items += [("doc = code", None, 2, "pas de jetons lus"), ("paquet", None, 2, "pas de jetons lus")]
    else:
        n = len(check_doc(ds, tokens))
        items.append(("doc = code (%d écart(s))" % n, 2 if n == 0 else 1 if n <= 2 else 0, 2, False))
        index, manifest = ds / "components" / "index.js", ds / "manifest.json"
        if index.is_file() and manifest.is_file():
            try:
                have = json.loads(manifest.read_text(encoding="utf-8"))
                want = build_manifest(ds, tokens)
                fresh = (index.read_text(encoding="utf-8") == build_index(ds)
                         and have.get("components") == want["components"] and have.get("tokens") == want["tokens"])
            except (OSError, ValueError):
                fresh = False
            items.append(("paquet complet", 2, 2, False) if fresh else ("paquet périmé", 1, 2, False))
        else:
            items.append(("paquet incomplet (index.js ou manifest.json manquant)", 0, 2, False))
    return _parts(*items)


def _var_durations(decl, defined):
    """Durées tenues dans des var() d'une déclaration transition / animation, délais exclus : rien pour
    `*-delay` ; dans un raccourci, seule la première valeur de temps de chaque segment est une durée (la seconde est
    un délai)."""
    prop, _sep, value = decl.partition(":")
    if prop.strip().lower().endswith("-delay"):
        return []
    segments, depth, start = [], 0, 0
    for i, ch in enumerate(value):
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            segments.append(value[start:i])
            start = i + 1
    segments.append(value[start:])
    out = []
    for seg in segments:
        # Première valeur de temps du segment, littérale (déjà comptée par le scan) ou en var() : c'est la durée.
        for m in re.finditer(r"var\((?:[^()]|\([^()]*\))*\)|(?<![\w.-])\d*\.?\d+(?:ms|s)(?![\w-])", seg, re.I):
            if not m.group(0).startswith("var("):
                break
            ms = duration_ms(m.group(0), defined)
            if ms is not None:
                out.append(float(ms))
                break
    return out


def _e7(tokens, scan, sources):
    durs = set()
    for p, v in _group(tokens, "motion"):
        m = re.fullmatch(_NUMQ + r"\s*(ms|s)", str(v))
        if p[-1].startswith("dur") and m:
            durs.add(float(m.group(1)) * (1000 if m.group(2) == "s" else 1))
    durs |= {float(d) for d in _items(scan, "durations_ms")}
    defined = scan.get("vars_defined", {})
    motion_decl = r"(?<![\w-])(?:transition|animation)[\w-]*\s*:[^;}]*"
    durs |= {ms for _r, t, tok in sources if not tok for decl in re.findall(motion_decl, t)
             for ms in _var_durations(decl, defined)}
    # `linear` sur un indicateur de chargement (spinner, loader, progress, skeleton) n'est pas une courbe d'interface.
    # Sélecteurs lus seulement dans les feuilles de style et les blocs <style>, jamais dans du JS.
    loader_linear = sum(len(re.findall(r"(?<![\w-])linear(?![\w-])", decl)) for r, t, _k in sources
                        if Path(r).suffix.lower() not in JS_EXT
                        for sel, body in _RULE.findall(_style_only(t, Path(r).suffix.lower()))
                        if LOADER.search(sel) for decl in re.findall(motion_decl, body))
    used = {i["value"]: i["count"] for i in scan.get("easings", [])}
    if "linear" in used and used["linear"] <= loader_linear:
        del used["linear"]
    eases = {"cubic-bezier(%s)" % ",".join("%g" % x for x in v) for _p, v in _group(tokens, "motion", "ease")
             if isinstance(v, list)} | set(used)
    amps = []
    for _r, t, _k in sources:
        for m in re.finditer(r"translate(?:[XYZ]|3d)?\(((?:[^()]|\([^()]*\))*)\)", t):
            amps += [abs(v) for arg in m.group(1).split(",") if (v := px_of(arg, defined))]   # 0 : aucun déplacement
    return _parts(
        ("courbes (%d)" % len(eases), 1 if len(eases) <= 1 else 0, 1, False) if eases else
        ("courbes", None, 1, "aucune courbe lue"),
        ("durées (%d)" % len(durs), 2 if len(durs) <= 4 else 1 if len(durs) <= 6 else 0, 2, False) if durs else
        ("durées", None, 2, "aucune durée lue"),
        ("amplitudes ≤ 8 px", 2 if all(a <= 8 for a in amps) else 0, 2, True) if amps else
        ("amplitudes ≤ 8 px", None, 2, "aucun déplacement translate() lu"))


def _reduced_blocks(text):
    for m in re.finditer(r"@media[^{]*prefers-reduced-motion[^{]*\{", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += (text[i] == "{") - (text[i] == "}")
            i += 1
        yield text[m.end():i - 1]


def _a3(tokens, scan, sources):
    durs = {_css_name(p, "dimension") for p, _v in _group(tokens, "motion") if p[-1].startswith("dur")}
    moving = durs or scan.get("durations_ms") or any(
        re.search(r"@keyframes|(?<![\w-])animation\s*:", t) for _r, t, _k in sources)
    found = neutral = False
    covered = set()
    for _r, text, _k in sources:
        for body in _reduced_blocks(text):
            found = True
            for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", body):
                if not any(s.strip() in (":root", "html") or s.strip().startswith("*") for s in sel.split(",")):
                    continue
                covered |= {n for n in durs if re.search(re.escape(n) + r"\s*:", decl)}
                if not durs and re.search(r"--[\w-]*(?:dur|motion|transition)[\w-]*\s*:|(?:animation|transition)"
                                          r"(?:-duration)?\s*:", decl):
                    neutral = True
    if durs:
        neutral = covered == durs        # chaque durée des tokens doit être neutralisée, pas seulement une partie
    if not moving and not found:
        return _parts(("mouvement réduit", None, 4, "aucun mouvement ni durée lus"))
    pts = 4 if neutral else 2 if found else 0
    return _parts(("neutralisé globalement (:root ou *)" if neutral else "règle partielle" if found
                   else "aucune règle prefers-reduced-motion", pts, 4, False))


def _a1(tokens, findings, scan, usage, pairs):
    """`pairs` : le `pair_report` du code. M = paires du code mesurées + rôles de texte vérifiés dans la matrice des
    jetons, U = couleurs de texte restées sans fond. Le max mesuré vaut 10 × M / (M + U), arrondi à l'entier
    inférieur ; le reste est « non vérifié ». Total None seulement si M = 0."""
    failing = {}
    pairs = pairs or {}
    measured, unresolved, presumed = (pairs.get(k, 0) for k in ("measured", "unresolved", "presumed"))
    lost = "%d couleur(s) de texte sans fond trouvé" % unresolved
    try:
        rows = contrast_matrix(tokens) if tokens else []
    except (ValueError, KeyError):
        rows = []
    roles = {r["text"] for r in rows if r["text"].startswith("text.") or r["text"] == "accent.fg"}
    checked = measured + len(roles)
    if not checked:
        why = "ni matrice de tokens ni paire texte/fond mesurable" + (" ; " + lost if unresolved else "")
        return _parts(("contraste du texte", None, 10, why))
    for r in rows:
        if (r["text"].startswith("text.") or r["text"] == "accent.fg") and not r["ok"]:
            failing[r["text"]] = usage.get(_css_name(("role",) + tuple(r["text"].split(".")), "color"), 0)
    counts = {c["value"]: c["count"] for c in scan.get("colors", [])}
    for f in findings:
        m = f.rule == "G01-CONTRAST" and f.where and re.search(r"texte (#[0-9a-f]{6})", f.message)
        if m:
            failing[m.group(1)] = counts.get(m.group(1), 0)
    mx = 10 * checked // (checked + unresolved) if unresolved else 10
    pts = max(0, mx - sum(2 if n > 50 else 1 for n in failing.values()))
    detail = ", ".join("%s ×%d" % (k, v) for k, v in sorted(failing.items())[:5])
    label = "%d rôle(s) en échec" % len(failing) + (" (%s)" % detail if detail else "")
    if presumed:
        label += ", %d paire(s) mesurée(s) sur un fond supposé (page, blanc par défaut)" % presumed
    items = [(label, pts, mx, False)]
    if unresolved:
        items.append(("part non mesurée", None, 10 - mx, lost))
    return _parts(*items)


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
    return _parts(
        ("bordure de champ", round(3 * sum(1 for r in field if r["ok"]) / len(field)), 3, False) if field else
        ("bordure de champ", None, 3, "pas de jetons : contraste des bordures non mesuré"),
        (":focus-visible présent", 3 if present else 0, 3, False) if sources else
        (":focus-visible présent", None, 3, "aucun fichier de style ni de balisage lu"),
        ("anneau ≥ 3:1", 2 if present and all(r["ok"] for r in ring) else 0, 2, False) if ring else
        ("anneau ≥ 3:1", None, 2, "pas de jetons : contraste de l'anneau non mesuré"))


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


def _declared(text, selector, prop, defined):
    out = []
    for sel, body in _RULE.findall(text):
        if selector.search(sel):
            out += [px for m in re.finditer(r"(?<![\w-])" + prop + r"\s*:\s*([^;}]+)", body)
                    if (px := px_of(m.group(1), defined, font_context=prop == "font-size")) is not None]
    return out


def _a5_targets(sources, defined):
    """Texte de champ >= 16 px (au point de rupture mobile s'il existe) et cibles >= 40 px, mesurés dans les styles."""
    fields, mobile_fields, targets = [], [], []
    for _r, text, _k in sources:
        rest, mobile = _mobile_split(text)
        fields += _declared(rest, _FIELD_SEL, "font-size", defined)
        mobile_fields += _declared(mobile, _FIELD_SEL, "font-size", defined)
        targets += (_declared(text, _TARGET_SEL, "min-height", defined)
                    + _declared(text, _TARGET_SEL, "height", defined))
    fields = mobile_fields or fields
    if not fields and not targets:
        return ("cibles et champs", None, 2, "aucune taille de champ ni de cible déclarée")
    bad = [f for f in fields if f < 16] + [t for t in targets if t < 40]
    return ("cibles et champs : %d taille(s) de champ, %d cible(s) mesurée(s), %d sous le seuil"
            % (len(fields), len(targets), len(bad)), 0 if bad else 2, 2, False)


def _a5(tokens, scan, sources):
    defined = scan.get("vars_defined", {})
    bps = [v for v in _items(scan, "breakpoints_px") if v <= 768] + [v for v in _tok_px(tokens, "breakpoint")
                                                                    if v <= 768]
    bps += [v for n, raw in scan.get("vars_defined", {}).items()
            if re.match(r"--(?:bp|breakpoint)", n) and (v := px_of(raw, defined)) is not None and v <= 768]
    return _parts(("breakpoint ≤ 768 px", 2, 2, False) if bps else
                  ("breakpoint ≤ 768 px", None, 2, "aucun point de rupture mobile lu"),
                  _a5_targets(sources, defined))


def _find_tokens_path(root):
    for rel in ("design-system/tokens.json", "tokens.json"):
        if (root / rel).is_file():
            return root / rel
    return None


def _find_tokens(root, tokens):
    if tokens is not None:
        return tokens
    path = _find_tokens_path(root)
    if path is None:
        return None
    try:
        return load(path)
    except (OSError, ValueError):
        return None


def score(root, tokens=None):
    """Grille de QA /100. Un sous-critère sans échantillon mesuré ne rapporte rien (points None, « non vérifié ») ;
    un critère dont rien n'est mesuré passe « à noter », comme E3/E6/E8/A4."""
    root = Path(root).resolve()
    tokens = _find_tokens(root, tokens)
    scan = scan_styles(root)
    sources = _sources(root)
    findings = check_all(root, tokens=tokens)
    pairs = pair_report(root, scan.get("vars_defined", {}))
    usage = Counter()
    for _r, text, tok in sources:
        if not tok:
            usage.update(m.group(1) for m in _VAR_USE.finditer(text))
    auto = {"E1": _e1(tokens, scan, usage), "E2": _e2(tokens, scan, sources), "E4": _e4(tokens, scan, sources),
            "E5": _e5(root, tokens, scan, usage), "E7": _e7(tokens, scan, sources),
            "A1": _a1(tokens, findings, scan, usage, pairs), "A2": _a2(tokens, findings, sources),
            "A3": _a3(tokens, scan, sources), "A5": _a5(tokens, scan, sources)}
    out = {}
    for cid, _title, mx in CRITERES:
        if cid in auto and auto[cid][0] is not None:
            pts, why, measured = auto[cid]
            out[cid] = {"points": min(pts, measured), "max": mx, "max_mesure": measured, "auto": True,
                        "justification": why}
        elif cid in auto:
            out[cid] = {"points": None, "max": mx, "max_mesure": 0, "auto": False, "justification": auto[cid][1]}
        else:
            out[cid] = {"points": None, "max": mx, "max_mesure": 0, "auto": False,
                        "justification": "à noter par la revue"}
    auto_crit = [c for c in out.values() if c["auto"]]
    return {"criteres": out,
            "esthetique_auto": sum(c["points"] for k, c in out.items() if c["auto"] and k[0] == "E"),
            "a11y_auto": sum(c["points"] for k, c in out.items() if c["auto"] and k[0] == "A"),
            "non_verifie": sum(c["max"] - c["max_mesure"] for c in auto_crit),
            "a_noter": [k for k, c in out.items() if not c["auto"]],
            "max_atteignable": _reachable(out),
            "statut": qa_status(_reachable(out))}


SEUIL_LIVRABLE = 85   # seuil « livrable » de la grille /100 (references/design-qa.md)


def _reachable(criteres):
    """Meilleure note possible : max mesuré des critères mesurés + max des critères à noter par la revue. Les points
    « non vérifié » n'en font pas partie."""
    return sum(c["max_mesure"] if c["auto"] else c["max"] for c in criteres.values())


def qa_status(reachable):
    """« non noté » quand le seuil de livraison ne peut plus être tranché : même une note parfaite sur tout ce qui est
    vérifiable (mesuré + à noter) resterait sous 85. Sinon, total à compléter par la revue, points non vérifiés
    listés."""
    return "non noté" if reachable < SEUIL_LIVRABLE else "à compléter par la revue"


def render_qa(root, result, date):
    crit = result["criteres"]
    titles = {cid: title for cid, title, _m in CRITERES}

    def note(c):
        if not c["auto"]:
            return "à noter"
        return "%g" % c["points"] + (" (sur %d mesurés)" % c["max_mesure"] if c["max_mesure"] < c["max"] else "")

    rows = ["| %s | %s | %d | %s | %s |" % (cid, titles[cid], c["max"], note(c), c["justification"])
            for cid, c in crit.items()]
    measured = sum(c["max_mesure"] for c in crit.values() if c["auto"])
    rest = sum(crit[k]["max"] for k in result["a_noter"])
    e_max = sum(c["max_mesure"] for k, c in crit.items() if c["auto"] and k[0] == "E")
    values = {"NOM": root.name, "DATE": date, "TABLEAU": "\n".join(rows),
              "PARTIEL": "%d / %d mesurés" % (result["esthetique_auto"] + result["a11y_auto"], measured),
              "NON_VERIFIE": "%d point(s) non vérifiés par l'outil (sous-critères sans échantillon mesuré)"
                             % result["non_verifie"],
              "RESTE": "%d points à noter (%s)" % (rest, ", ".join("%s %d" % (k, crit[k]["max"])
                                                                   for k in result["a_noter"]) or "aucun"),
              "STATUT": result["statut"],
              "STATUT_DETAIL": ((" : %d point(s) non vérifiés, au mieux %d / 100, sous le seuil de %d : livraison "
                                 "impossible à trancher, la décision revient à l'utilisateur"
                                 % (result["non_verifie"], result["max_atteignable"], SEUIL_LIVRABLE))
                                if result["statut"] == "non noté" else
                                (" (%d point(s) non vérifiés, au mieux %d / 100 ; détail dans le tableau)"
                                 % (result["non_verifie"], result["max_atteignable"]))
                                if result["non_verifie"] else ""),
              "ESTHETIQUE": "%d / %d" % (result["esthetique_auto"], e_max),
              "A11Y": "%d / %d" % (result["a11y_auto"], measured - e_max),
              "A_NOTER": "\n".join("- %s %s (%d pts) : %s" % (
                  k, titles[k], crit[k]["max"], "à noter par la revue" if crit[k]["justification"] ==
                  "à noter par la revue" else "non vérifié par l'outil, à noter par la revue — "
                  + crit[k]["justification"]) for k in result["a_noter"]) or "- rien"}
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
    dest, warn = _report_dest(root, args.out, "docs/design/qa.md", args.write)
    if warn:
        print(f"⚠ {warn}", file=sys.stderr)
    _write(dest, render_qa(root, result, today()), root)
    measured = sum(c["max_mesure"] for c in result["criteres"].values() if c["auto"])
    print(f"QA design : {result['esthetique_auto'] + result['a11y_auto']} / {measured} mesurés "
          f"(accessibilité {result['a11y_auto']}) ; {result['non_verifie']} point(s) non vérifiés ; "
          f"à noter : {', '.join(result['a_noter']) or 'aucun'} ; statut : {result['statut']}")
    print(f"→ {dest}")
    return 0


# --- CLI ------------------------------------------------------------------------------------------------------

_FR_ERRORS = (
    (r"the following arguments are required: (.*)", r"arguments obligatoires manquants : \1"),
    (r"argument (\S+): invalid choice: (.*?) \(choose from (.*)\)",
     r"argument \1 : choix invalide \2 (choix possibles : \3)"),
    (r"unrecognized arguments: (.*)", r"arguments non reconnus : \1"),
    (r"argument (\S+): expected one argument", r"argument \1 : une valeur est attendue"),
    (r"argument (\S+): (.*)", r"argument \1 : \2"),
)


class _Parser(argparse.ArgumentParser):
    """argparse avec usage, aide et erreurs en français."""

    def __init__(self, *args, **kwargs):
        kwargs["add_help"] = False
        super().__init__(*args, **kwargs)
        self.add_argument("-h", "--help", action="help", help="affiche cette aide et quitte")

    def format_usage(self):
        return super().format_usage().replace("usage:", "usage :", 1)

    def format_help(self):
        text = super().format_help().replace("usage:", "usage :", 1)
        return text.replace("positional arguments:", "arguments :").replace("options:", "options :")

    def error(self, message):
        for pattern, repl in _FR_ERRORS:
            if re.match(pattern, message):
                message = re.sub(pattern, repl, message)
                break
        self.print_usage(sys.stderr)
        self.exit(2, "%s : erreur : %s\n" % (self.prog, message))


def parser():
    p = _Parser(
        prog="design", description="Système de design : audit, extraction de tokens, génération de code, graine. "
        "Sous-commandes : audit, tokens, build, seed, doc, package, qa.")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="{audit,tokens,build,seed,doc,package,qa}")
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
    b = sub.add_parser("build", help="génère tokens.css, theme.css, Theme.swift, Theme.kt, theme.rs depuis un tokens.json")
    b.add_argument("tokens")
    b.add_argument("--out", required=True, metavar="DOSSIER")
    b.add_argument("--targets", default=None, help="liste parmi : " + ", ".join(TARGETS)
                   + " (défaut : toutes ; css seulement avec --split)")
    b.add_argument("--split", action="store_true",
                   help="CSS en tokens/<partie>.css + base.css + styles.css, comme seed (fichiers retouchés gardés)")
    b.set_defaults(fn=cmd_build)
    s = sub.add_parser("seed", help="crée un système de design de départ (preset de famille) dans un dossier vide")
    s.add_argument("--famille", required=True, choices=list("abcd"))
    s.add_argument("--name", required=True, metavar="NOM")
    s.add_argument("--out", required=True, metavar="DOSSIER")
    s.set_defaults(fn=cmd_seed)
    d = sub.add_parser("doc", help="régénère le bloc des tokens de DESIGN.md depuis tokens.json")
    d.add_argument("projet", metavar="PROJET")
    d.add_argument("--tokens", metavar="FICHIER", help="jetons DTCG (défaut : <projet>/design-system/tokens.json)")
    d.add_argument("--write", action="store_true", help="écrire dans DESIGN.md (sans : aperçu, rien n'est écrit)")
    d.set_defaults(fn=cmd_doc)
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
    try:
        return args.fn(args)
    except safe_io.UnsafeWrite as e:
        print(f"Écriture refusée : {e}. Rien n'a été écrit à travers ce lien : le supprimer puis relancer.",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
