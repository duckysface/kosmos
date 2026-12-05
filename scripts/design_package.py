#!/usr/bin/env python3
"""Paquet d'un design system : index des composants, manifest, config de lint d'adhérence, cohérence doc <-> code.

    python scripts/design_audit.py package <ds> [--tokens f.json] [--namespace NOM] [--strict] [--write]

Sans --write : rapport seulement, rien n'est écrit. Avec --write : écrit `components/index.js`, `manifest.json`
et `adherence.oxlintrc.json` dans <ds>. Stdlib uniquement ; aucun réseau.

Répartition du lint : oxlint n'a pas de règle « regex sur le source ». La config écrite porte donc ce qu'oxlint sait
faire (`react/forbid-elements`, `no-restricted-imports`) ; les contrôles par regex (couleurs brutes, px, polices,
props et valeurs d'union) sont des DONNÉES sous `settings.kosmos.adherence`, appliquées par `kosmos design audit`.
"""
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design_check import WARN, Finding  # noqa: E402
from design_color import parse_color, to_hex  # noqa: E402
from design_dtcg import _css_name, contrast_matrix, resolve_value  # noqa: E402

SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".agents"}
CARD_EXT = (".jsx", ".tsx", ".js", ".ts", ".md", ".html", ".css")
SOURCE = "kosmos"
MAX_READ = 2_000_000
KNOWN_EXT = ("d.ts", "jsx", "tsx", "js", "ts", "css", "json", "md", "html", "svg", "png", "jpg", "jpeg", "webp",
             "woff2", "woff")

_UNION_ITEM = re.compile(r"""^\s*(['"])(.*?)\1\s*$""")
_HEX = re.compile(r"(?<![\w&/])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)[^)]*\)")
_LINK_STRIP = re.compile(r"\]\([^)]*\)")
_TICK = re.compile(r"`([^`\n]+)`")
_PATH = re.compile(r"^(?:\.{1,2}/)?[\w@][\w./@-]*\.(?:%s)$" % "|".join(re.escape(e) for e in KNOWN_EXT))
_URL = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//|#)")
# Durées citées dans la doc : « 240 ms », « 0,24 s », et les listes « 120, 240 et 480 ms » (l'unité finale vaut
# pour toute la liste).
_DUR_NUM = r"\d+(?:[.,]\d+)?"
_DUR_RUN = re.compile(r"(?<![\w.,])((?:%s(?:\s*,\s+|\s+et\s+|\s+à\s+|\s*[-–]\s*))*%s)\s*(ms|s)(?![\w])"
                      % (_DUR_NUM, _DUR_NUM))
# Seuils (« ≤ 900 ms », « plus de 500 ms ») et fourchettes (« entre 120 et 420 ms ») : pas des durées citées.
_DUR_BOUND = re.compile(r"(?:[<>≤≥]=?|\bau\s+plus|\bau\s+moins|\bmoins\s+de|\bplus\s+de|\bjusqu['’]\s*à|\bmax(?:imum)?\.?"
                        r"\s*:?)\s*$", re.I)
_DUR_BETWEEN = re.compile(r"\bentre\s*$", re.I)


def _read(path):
    return path.read_bytes()[:MAX_READ].decode("utf-8", errors="replace").replace("\r\n", "\n")


def _rel(ds, path):
    return path.relative_to(ds).as_posix()


def _files(ds, suffixes=None):
    """Fichiers de <ds> (hors dossiers ignorés), triés ; filtrés par suffixe si donné."""
    out = []
    for p in sorted(ds.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(ds).parts):
            continue
        if suffixes is None or p.name.endswith(tuple(suffixes)):
            out.append(p)
    return out


# --- .d.ts ----------------------------------------------------------------------------------------------------

def _split_members(body):
    """Découpe le corps d'une interface en membres (séparés par ; hors imbrication, ou par fin de ligne)."""
    members, depth, cur = [], 0, ""
    for i, ch in enumerate(body):
        if ch in "({[<":
            depth += 1
        elif ch in ")}]>" and not (ch == ">" and body[i - 1:i] == "="):
            depth -= 1
        if ch == ";" and depth <= 0:
            members.append(cur)
            cur = ""
        elif (ch == "\n" and depth <= 0 and cur.strip() and not cur.rstrip().endswith(("|", ":", "&", ","))
              and not re.match(r"[|&]", body[i + 1:].lstrip())):
            members.append(cur)
            cur = ""
        else:
            cur += ch
    members.append(cur)
    return [m.strip() for m in members if m.strip()]


def _union_values(type_text):
    values = []
    for item in type_text.strip().lstrip("|").split("|"):
        m = _UNION_ITEM.match(item)
        if not m:
            return None
        values.append(m.group(2))
    return values or None


def read_dts(path):
    """{component, group, props: {nom: [valeurs d'union] | "type"}, replaces: [balises], starting_point}."""
    path = Path(path)
    text = _read(path)
    iface = re.search(r"export\s+interface\s+(\w+?)(?:Props)?\s*(?:extends[^{]*)?\{", text)
    name = iface.group(1) if iface else path.name.split(".")[0]
    props = {}
    if iface:
        depth, i = 1, iface.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        body = re.sub(r"/\*.*?\*/|//[^\n]*", "", text[iface.end():i - 1], flags=re.S)
        for member in _split_members(body):
            m = re.match(r"(?:readonly\s+)?['\"]?([\w$-]+)['\"]?\s*\??\s*:\s*(.+)$", member, re.S)
            if m:
                props[m.group(1)] = _union_values(m.group(2)) or "type"
    doc = " ".join(re.findall(r"/\*\*(.*?)\*/", text, flags=re.S)[:1])
    replaces = []
    for m in re.finditer(r"@replaces\b([^\n@]*)", doc):
        replaces += re.findall(r"<\s*([A-Za-z][\w-]*)", m.group(1))
    group = re.search(r"@group\s+([\w-]+)", doc)
    return {"component": name, "group": group.group(1) if group else "", "props": props,
            "replaces": replaces, "starting_point": "@startingPoint" in doc}


def components(ds):
    """Composants de <ds>/components : read_dts + `dts` (chemin) ; `group` = @group, sinon dossier parent."""
    ds = Path(ds)
    out = []
    for p in _files(ds, (".d.ts",)):
        parts = p.relative_to(ds).parts
        if parts[0] != "components":
            continue
        info = read_dts(p)
        if not info["group"]:
            info["group"] = parts[1] if len(parts) > 2 else ""
        info["dts"] = p
        out.append(info)
    return sorted(out, key=lambda c: (c["group"], c["component"]))


def rust_components(ds):
    """Composants Leptos (`components/**/*.rs`) : listés, jamais mesurés (index, lint et manifeste ne lisent que le JSX)."""
    ds = Path(ds)
    return [_rel(ds, p) for p in _files(ds, (".rs",)) if p.relative_to(ds).parts[0] == "components"]


def _source_file(c):
    stem = c["dts"].name[:-len(".d.ts")]
    for ext in (".jsx", ".tsx", ".js"):
        if (c["dts"].parent / (stem + ext)).is_file():
            return stem + ext
    return stem + ".jsx"


# --- index ----------------------------------------------------------------------------------------------------

def build_index(ds):
    ds = Path(ds)
    lines = ["// Généré par kosmos design package : ne pas éditer à la main."]
    for c in components(ds):
        rel = (c["dts"].parent / _source_file(c)).relative_to(ds / "components").as_posix()
        lines.append('export { %s } from "./%s";' % (c["component"], rel))
    return "\n".join(lines) + "\n"


# --- tokens / manifest ----------------------------------------------------------------------------------------

def typed_tokens(tokens):
    """[(chemin, $type effectif, valeur)] : $type du token ou hérité du groupe ; sans type, le token est ignoré."""
    out = []

    def walk(node, path, inherited):
        kind = node.get("$type", inherited)
        if "$value" in node:
            if kind:
                out.append((path, kind, node["$value"]))
            return
        for key, child in node.items():
            if not key.startswith("$") and isinstance(child, dict):
                walk(child, path + (key,), kind)

    for key, child in tokens.items():
        if not key.startswith("$") and isinstance(child, dict):
            walk(child, (key,), None)
    return out


def _ext(tokens):
    ext = tokens.get("$extensions")
    ext = ext.get("kosmos") if isinstance(ext, dict) else None
    return ext if isinstance(ext, dict) else {}


def _package_json(ds):
    try:
        data = json.loads(_read(ds / "package.json"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def resolve_namespace(ds, tokens, namespace=None):
    """--namespace, sinon $extensions.kosmos.namespace, sinon `name` de package.json, sinon nom du dossier."""
    if namespace:
        return namespace
    ns = _ext(tokens).get("namespace")
    if ns:
        return str(ns)
    return str(_package_json(Path(ds)).get("name") or Path(ds).resolve().name)


def contrast_error(tokens):
    """Motif pour lequel la matrice de contraste n'a pas pu être calculée, ou None."""
    try:
        contrast_matrix(tokens)
    except (ValueError, KeyError) as e:
        return str(e) or e.__class__.__name__
    return None


def build_manifest(ds, tokens, namespace=None):
    ds = Path(ds)
    themes = _ext(tokens).get("theme", [])
    themes = [themes] if isinstance(themes, str) else list(themes)
    breakpoints = {"-".join(path[1:]): value for path, _kind, value in typed_tokens(tokens)
                   if path[0] == "breakpoint"}
    try:
        contrast = contrast_matrix(tokens)
    except (ValueError, KeyError):
        contrast = []
    comps = components(ds)
    cards = [_rel(ds, p) for p in _files(ds, CARD_EXT) if "@dsCard" in _read(p)]
    return {
        "namespace": resolve_namespace(ds, tokens, namespace),
        "version": str(_package_json(ds).get("version") or "0.1.0"),
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        "components": [{"name": c["component"], "group": c["group"], "props": c["props"],
                        "replaces": c["replaces"]} for c in comps],
        "startingPoints": [c["component"] for c in comps if c["starting_point"]],
        "cards": cards,
        "tokens": [{"name": _css_name(path, kind), "kind": kind} for path, kind, _v in typed_tokens(tokens)],
        "themes": themes,
        "breakpoints": breakpoints,
        "contrast": contrast,
    }


# --- lint -----------------------------------------------------------------------------------------------------

def build_lint(ds, tokens):
    comps = components(Path(ds))
    forbid = {}
    for c in comps:
        for tag in c["replaces"]:
            forbid.setdefault(tag, []).append(c["component"])
    rules = {}
    if forbid:
        rules["react/forbid-elements"] = ["error", {"forbid": [
            {"element": tag, "message": "Utiliser <%s> du design system à la place de <%s>."
             % (" ou ".join(names), tag)} for tag, names in sorted(forbid.items())]}]
    rules["no-restricted-imports"] = ["error", {"patterns": [{
        "group": ["**/components/*/*", "**/components/**/*.jsx", "**/components/**/*.tsx"],
        "message": "Import interne interdit : importer depuis components/index.js."}]}]
    families = [_css_name(p, kind) for p, kind, _v in typed_tokens(tokens) if p[:2] == ("type", "family")]
    adherence = [
        {"id": "ADH-HEX", "level": "error", "pattern": r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b",
         "exclude": ["tokens/**"], "message": "Couleur hexadécimale brute : utiliser un token."},
        {"id": "ADH-PX", "level": "error", "pattern": r"\b\d+(?:\.\d+)?px\b", "exclude": ["tokens/**"],
         "message": "Valeur en px brute : utiliser un token d'espacement, de taille ou de rayon."},
        {"id": "ADH-COLOR-FN", "level": "error", "pattern": r"\b(?:rgba?|hsla?|oklch|oklab)\(",
         "exclude": ["tokens/**"], "message": "Fonction de couleur hors tokens/ : utiliser un token."},
        {"id": "ADH-FONT", "level": "error", "pattern": r"font-family\s*:(?!\s*var\()",
         "exclude": ["tokens/**"], "allowedVars": families,
         "message": "Police hors des rôles type.family.* : utiliser var(--type-family-...)."},
    ]
    comp_data = {}
    for c in comps:
        comp_data[c["component"]] = c["props"]
        adherence.append({"id": "ADH-PROPS-" + c["component"].upper(), "level": "error",
                          "component": c["component"], "allowedProps": sorted(c["props"]),
                          "unionValues": {k: v for k, v in c["props"].items() if isinstance(v, list)},
                          "message": "Prop ou valeur non déclarée dans %s." % c["dts"].name})
    return {"$schema": "./node_modules/oxlint/configuration_schema.json", "plugins": ["react", "import"],
            "rules": rules,
            "overrides": [{"files": ["components/**"], "rules": {"no-restricted-imports": "off", "react/forbid-elements": "off"}}],
            "settings": {"kosmos": {
                "note": "oxlint n'exprime pas les contrôles par regex : `kosmos design audit` applique les "
                        "contrôles listés sous « adherence » (tous en erreur).",
                "components": comp_data, "adherence": adherence}}}


# --- doc <-> code ---------------------------------------------------------------------------------------------

def _doc_files(ds):
    docs = [p for p in _files(ds) if p.parent == ds and p.name.lower() == "readme.md"]
    return docs + _files(ds, (".prompt.md",))


def _hex_values(tokens):
    known = set()
    for _path, kind, value in typed_tokens(tokens):
        if kind != "color":
            continue
        try:
            rgba = parse_color(resolve_value(tokens, value))
        except ValueError:
            continue
        if rgba:
            known.add(to_hex(rgba))
    return known


def _front_name(text):
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    if not m:
        return None, 0
    for i, line in enumerate(m.group(1).split("\n"), start=2):
        n = re.match(r"name:\s*['\"]?([^'\"\n]+?)['\"]?\s*$", line)
        if n:
            return n.group(1), i
    return None, 0


def _ms(number, unit):
    v = float(number.replace(",", ".")) * (1000 if unit.lower() == "s" else 1)
    return int(v) if v == int(v) else round(v, 3)


def _token_durations(tokens):
    """{ms : chemin} des tokens de type duration dont la valeur se résout en ms ou s."""
    out = {}
    for path, kind, value in typed_tokens(tokens):
        if kind != "duration":
            continue
        try:
            m = re.fullmatch(r"\s*(%s)\s*(ms|s)\s*" % _DUR_NUM, str(resolve_value(tokens, value)), re.I)
        except ValueError:
            continue
        if m:
            out.setdefault(_ms(m.group(1), m.group(2)), ".".join(path))
    return out


def _doc_durations(text):
    """[(ms, n° de ligne)] des durées citées hors blocs de code."""
    out, fenced = [], False
    for n, line in enumerate(text.split("\n"), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        line = _LINK_STRIP.sub("](", line)
        for m in _DUR_RUN.finditer(line):
            before = line[:m.start()]
            if _DUR_BOUND.search(before):
                continue
            if _DUR_BETWEEN.search(before) and re.search(r"\set\s", m.group(1)):
                continue
            for num in re.findall(_DUR_NUM, m.group(1)):
                ms = _ms(num, m.group(2))
                if ms > 1:
                    out.append((ms, n))
    return out


def _comment_lines(text):
    """[(n° de ligne, texte)] des commentaires `//` et `/* */`."""
    out = []
    for m in re.finditer(r"/\*.*?\*/|//[^\n]*", text, flags=re.S):
        start = text.count("\n", 0, m.start())
        for k, part in enumerate(m.group(0).split("\n")):
            out.append((start + k + 1, part))
    return out


def check_doc(ds, tokens, namespace=None):
    ds = Path(ds)
    ns = resolve_namespace(ds, tokens, namespace)
    found = []

    def add(rule, message, where):
        found.append(Finding(rule, WARN, "systeme", message, where, SOURCE))

    docs = _doc_files(ds)
    known = _hex_values(tokens)
    for p in docs:
        for n, line in enumerate(_read(p).split("\n"), start=1):
            for m in _HEX.finditer(_LINK_STRIP.sub("](", line)):
                rgba = parse_color(m.group(0))
                if rgba and to_hex(rgba) not in known:
                    add("DOC-HEX", "couleur %s citée mais absente des tokens" % m.group(0),
                        "%s:%d" % (_rel(ds, p), n))
    if docs:
        durations = _token_durations(tokens)
        cited = {p: _doc_durations(_read(p)) for p in docs}
        said = {ms for pairs in cited.values() for ms, _n in pairs}
        for ms, path in sorted(durations.items()):
            if ms not in said:
                add("DOC-DUR", "durée %s (%g ms) des tokens absente de la doc" % (path, ms), _rel(ds, docs[0]))
        for p, pairs in cited.items():
            for ms, n in pairs:
                if ms not in durations:
                    add("DOC-DUR", "durée %g ms citée mais absente des tokens" % ms, "%s:%d" % (_rel(ds, p), n))
    skill = ds / "SKILL.md"
    if skill.is_file():
        raw, line_no = _front_name(_read(skill))
        stem = re.sub(r"-(?:design|ds)$", "", (raw or "").strip().lower())
        if stem and stem != ns.lower():
            add("DOC-NAME", "ancien nom « %s » dans SKILL.md (namespace : %s)" % (stem, ns),
                "SKILL.md:%d" % line_no)
            word = re.compile(r"(?<![\w])%s(?![\w])" % re.escape(stem), re.I)
            for p in docs:
                for n, line in enumerate(_read(p).split("\n"), start=1):
                    if word.search(line):
                        add("DOC-NAME", "ancien nom « %s » cité (namespace : %s)" % (stem, ns),
                            "%s:%d" % (_rel(ds, p), n))
            for p in _files(ds, (".jsx", ".d.ts")):
                for n, line in _comment_lines(_read(p)):
                    if word.search(line):
                        add("DOC-NAME", "ancien nom « %s » dans un commentaire (namespace : %s)" % (stem, ns),
                            "%s:%d" % (_rel(ds, p), n))
    for p in docs:
        fenced = False
        for n, line in enumerate(_read(p).split("\n"), start=1):
            if line.lstrip().startswith("```"):
                fenced = not fenced
                continue
            if fenced:
                continue
            cited = [m.group(1) for m in _LINK.finditer(line)]
            cited += [t.strip() for t in _TICK.findall(line) if _PATH.match(t.strip())]
            for ref in cited:
                ref = ref.split("#", 1)[0].split("?", 1)[0]
                if not ref or _URL.match(ref) or any(ch in ref for ch in "*<>{}"):
                    continue
                if not any((base / ref.lstrip("/")).exists() for base in (p.parent, ds)):
                    add("DOC-MISSING", "fichier cité introuvable : %s" % ref, "%s:%d" % (_rel(ds, p), n))
    for c in components(ds):
        stem = c["dts"].name[:-len(".d.ts")]
        if not (c["dts"].parent / (stem + ".prompt.md")).is_file():
            add("PKG-NO-PROMPT", "composant %s sans %s.prompt.md" % (c["component"], stem), _rel(ds, c["dts"]))
    return found


# --- rapport --------------------------------------------------------------------------------------------------

def render_report(ds, manifest, findings, planned, warnings=()):
    lines = ["Paquet design system — %s" % Path(ds).resolve().name, "",
             "Résumé : %d composant(s), %d token(s), %d point(s) de départ, %d carte(s), %d constat(s) %s"
             % (len(manifest["components"]), len(manifest["tokens"]), len(manifest["startingPoints"]),
                len(manifest["cards"]), len(findings), WARN),
             "namespace « %s », version %s, thèmes : %s" % (manifest["namespace"], manifest["version"],
                                                           ", ".join(manifest["themes"]) or "aucun"), "",
             "Constats :"]
    lines += ["  %s %s %s%s" % (f.level, f.rule, f.message, " (%s)" % f.where if f.where else "")
              for f in findings] or ["  aucun"]
    lines += [x for w in warnings for x in ("", "Avertissement : " + w)]
    lines += ["", "À écrire avec --write :"] + ["  %s" % p for p in planned]
    return "\n".join(lines)
