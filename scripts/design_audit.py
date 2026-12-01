#!/usr/bin/env python3
"""Commande `design` : audit, extraction de tokens, génération de code et graine d'un système de design.

    python scripts/design_audit.py audit <dossier> [--tokens f.json] [--out f.md] [--json] [--strict] [--write]
    python scripts/design_audit.py tokens <dossier> [--out f.json] [--write]
    python scripts/design_audit.py build <tokens.json> --out <dossier> [--targets css,tailwind,swift,kotlin]
    python scripts/design_audit.py seed --famille a|b|c|d --name NOM --out <dossier>
    python scripts/design_audit.py package <ds> [--tokens f.json] [--namespace NOM] [--strict] [--write]

La source n'est jamais modifiée : sur un export de design brut, rien n'est écrit sans --out ou --write.
Codes de sortie : 0 ok · 1 échec en mode --strict · 2 erreur d'usage ou jetons invalides. Stdlib uniquement.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from design_check import BLOCK, RULES, WARN, check_all  # noqa: E402
from design_dtcg import (build_css, build_kotlin, build_swift, build_tailwind, contrast_matrix,  # noqa: E402
                         load, validate)
from design_tokens import cluster_colors, scan_styles, to_dtcg  # noqa: E402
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
        body = ["/* Généré par design-to-dev à partir de tokens.json : ne pas éditer à la main. */", ":root {"]
        body += lines + ["}"]
        if key == "motion" and reduced:
            body += ["", reduced]
        out[key] = "\n".join(body) + "\n"
    return out


BASE_CSS = """/* Règles de base du système de design. */
body {
  font-variant-numeric: tabular-nums;
}

:focus-visible {
  outline: var(--focus-ring);
  outline-offset: var(--focus-offset, 2px);
}
"""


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
    ds = out / "design-system"
    _write(ds / "tokens.json", json.dumps(tokens, ensure_ascii=False, indent=2) + "\n")
    for key, text in split_css(build_css(tokens)).items():
        _write(ds / "tokens" / f"{key}.css", text)
    _write(ds / "tokens" / "base.css", BASE_CSS)
    _write(ds / "styles.css", "".join(f'@import "./tokens/{n}.css";\n' for n in (*CSS_PARTS, "base")))
    values = {"NOM": args.name, "FAMILLE": args.famille.upper(), "MATRICE": matrix_markdown(tokens)}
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
              "Copier le design system dans un projet (design-to-dev) puis relancer.", file=sys.stderr)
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


# --- CLI ------------------------------------------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(
        prog="design", description="Système de design : audit, extraction de tokens, génération de code, graine. "
        "Sous-commandes : audit, tokens, build, seed, package.")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="{audit,tokens,build,seed,package}")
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
    return p


def main(argv):
    args = parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
