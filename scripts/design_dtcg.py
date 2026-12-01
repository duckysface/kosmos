#!/usr/bin/env python3
"""Tokens DTCG : chargement, validation, générateurs (CSS, Tailwind, Swift, Kotlin) et matrice de contraste.

Stdlib uniquement ; aucun réseau. Format : Design Tokens Community Group (`$type` / `$value`), avec les
références `{groupe.nom}` et une extension `$extensions.kosmos`.

Structure d'un preset (obligatoire dès que `$extensions.kosmos` est présent) :
  - `primitive` (couche 1 : valeurs brutes) ; `role` (couche 2 : `surface.*`, `text.{strong,body,secondary,
    muted,faint}`, `border.{hairline,default,field}`, `accent.{fill,fg}`, `signal.*`, `focus.ring`) ;
    `type`, `space`, `radius`, `shadow`, `motion`, `breakpoint`.
  - `$extensions.kosmos` = {famille, theme: "dark"|"light", surfaces: [noms de `role.surface.*` où le texte
    apparaît], forbidden: {"text.muted": ["active"], ...}}.

`forbidden` (facultatif) exprime « interdit sur cette surface » : `contrast_matrix` saute les couples listés.
Format : {"text.muted": {"surfaces": ["active"], "raison": "…"}} ; la `raison` est obligatoire et non vide
(`validate` refuse l'entrée sinon). Clés possibles : `text.<nom>`, `border.field`, `focus.ring`.

Polices : ce sont des rôles (`type.family.*`) avec repli système, jamais une police en dur ; la police réelle
est choisie au cadrage.

Conventions de nommage CSS : `primitive.gray.900` -> `--gray-900` ; `role.text.muted` -> `--color-text-muted` ;
`role.focus.ring` -> `--focus-ring` ; `type.size.14` -> `--type-size-14` ; `radius.card` -> `--radius-card` ;
`motion.dur-2` -> `--dur-2` ; `motion.ease` -> `--ease-out` ; `breakpoint.mobile` -> `--bp-mobile`.
Les clés ne contiennent pas de point (DTCG) : 12,5 s'écrit `12-5`.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design_color import contrast, parse_color  # noqa: E402

TYPES = {"color", "dimension", "duration", "fontFamily", "fontWeight", "cubicBezier", "number", "shadow",
         "outline"}
_REF = re.compile(r"\{([^{}]+)\}")
_COLOR_IN_TEXT = re.compile(r"#[0-9a-fA-F]{3,8}\b|(?:rgb|hsl|oklch|oklab)a?\([^)]*\)", re.I)
_GENERIC_FONTS = {"system-ui", "sans-serif", "serif", "monospace", "ui-monospace", "ui-sans-serif",
                  "ui-serif", "ui-rounded", "cursive", "fantasy"}
_NUMBER = re.compile(r"^(-?\d+(?:\.\d+)?)(?:px)?$")
_MAX_DEPTH = 10
TEXT_MIN, NONTEXT_MIN = 4.5, 3.0

_REQUIRED_LEAVES = (
    ["role.text." + n for n in ("strong", "body", "secondary", "muted", "faint")]
    + ["role.border." + n for n in ("hairline", "default", "field")]
    + ["role.accent.fill", "role.accent.fg", "role.focus.ring"]
    + ["type.family." + n for n in ("display", "ui", "mono")]
    + ["motion.ease"] + ["motion.dur-%d" % i for i in range(1, 5)]
    + ["breakpoint.mobile", "breakpoint.wide"])
_REQUIRED_GROUPS = ["primitive", "role.surface", "role.signal", "type.size", "type.weight", "type.tracking",
                    "space", "radius", "shadow"]


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# --- parcours -------------------------------------------------------------------------------------------------

def _is_leaf(node):
    return isinstance(node, dict) and ("$value" in node or "$type" in node)


def leaves(tokens, _prefix=()):
    """Génère (chemin, noeud) pour chaque feuille ; les clés `$...` d'un groupe sont ignorées."""
    for key, node in tokens.items():
        if key.startswith("$"):
            continue
        if _is_leaf(node):
            yield _prefix + (key,), node
        elif isinstance(node, dict):
            yield from leaves(node, _prefix + (key,))


def _get(tokens, dotted):
    node = tokens
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _leaf(tokens, dotted):
    node = _get(tokens, dotted)
    return node if _is_leaf(node) and "$value" in node else None


def resolve_value(tokens, value, _depth=0):
    """Remplace les références `{a.b}` par leur valeur (récursivement, 10 sauts au plus)."""
    if _depth > _MAX_DEPTH:
        raise ValueError("référence circulaire ou trop profonde")
    if not isinstance(value, str):
        return value

    def target(dotted):
        node = _leaf(tokens, dotted)
        if node is None:
            raise ValueError("référence inconnue : {%s}" % dotted)
        return resolve_value(tokens, node["$value"], _depth + 1)

    whole = _REF.fullmatch(value)
    if whole:
        return target(whole.group(1))
    return _REF.sub(lambda m: str(target(m.group(1))), value)


# --- validation -----------------------------------------------------------------------------------------------

def validate(tokens):
    """Liste d'erreurs en français ([] si le jeu de tokens est valide)."""
    errs = []
    if not isinstance(tokens, dict):
        return ["le fichier de tokens doit être un objet JSON"]
    for key, node in tokens.items():
        if not key.startswith("$") and not isinstance(node, dict):
            errs.append("%s : valeur nue (attendu un groupe ou un token avec $type et $value)" % key)
    for path, node in leaves(tokens):
        name = ".".join(path)
        ttype, value = node.get("$type"), node.get("$value")
        if "$type" not in node:
            errs.append("%s : $type manquant" % name)
            continue
        if "$value" not in node:
            errs.append("%s : $value manquant" % name)
            continue
        if ttype not in TYPES:
            errs.append("%s : $type inconnu « %s »" % (name, ttype))
            continue
        if ttype != "color" and isinstance(value, str) and parse_color(value) is not None:
            errs.append("%s : type deviné interdit — la valeur « %s » se lit comme une couleur mais $type "
                        "vaut « %s » (déclarer $type: color)" % (name, value, ttype))
            continue
        try:
            resolved = resolve_value(tokens, value)
        except ValueError as exc:
            errs.append("%s : %s" % (name, exc))
            continue
        if ttype == "color" and parse_color(resolved) is None:
            errs.append("%s : couleur illisible « %s »" % (name, resolved))
        elif ttype == "fontWeight" and (isinstance(resolved, bool) or not isinstance(resolved, (int, float))):
            errs.append("%s : fontWeight doit être un nombre" % name)
        elif ttype == "cubicBezier" and not (isinstance(resolved, list) and len(resolved) == 4):
            errs.append("%s : cubicBezier attend 4 nombres" % name)
        elif ttype == "fontFamily" and not isinstance(resolved, (list, str)):
            errs.append("%s : fontFamily attend une liste (rôle + replis système)" % name)
    ext = (tokens.get("$extensions") or {}).get("kosmos") if isinstance(tokens.get("$extensions"), dict) else None
    if ext is not None:
        errs.extend(_validate_structure(tokens, ext))
    return errs


def _validate_structure(tokens, ext):
    errs = []
    for dotted in _REQUIRED_LEAVES:
        if _leaf(tokens, dotted) is None:
            errs.append("structure : token obligatoire manquant « %s »" % dotted)
    for dotted in _REQUIRED_GROUPS:
        node = _get(tokens, dotted)
        if not isinstance(node, dict) or not any(not k.startswith("$") for k in node):
            errs.append("structure : groupe obligatoire manquant ou vide « %s »" % dotted)
    if not isinstance(ext, dict):
        return errs + ["$extensions.kosmos doit être un objet"]
    if not ext.get("famille"):
        errs.append("$extensions.kosmos.famille manquante")
    if ext.get("theme") not in ("dark", "light"):
        errs.append("$extensions.kosmos.theme doit valoir « dark » ou « light »")
    surfaces = ext.get("surfaces")
    if not isinstance(surfaces, list) or not surfaces:
        errs.append("$extensions.kosmos.surfaces doit lister au moins une surface")
        surfaces = []
    for s in surfaces:
        if _leaf(tokens, "role.surface." + str(s)) is None:
            errs.append("$extensions.kosmos.surfaces : surface inconnue « %s »" % s)
    forbidden = ext.get("forbidden", {})
    if not isinstance(forbidden, dict):
        errs.append("$extensions.kosmos.forbidden doit être un objet {rôle: [surfaces]}")
    else:
        for key, entry in forbidden.items():
            if _leaf(tokens, "role." + key) is None:
                errs.append("$extensions.kosmos.forbidden : rôle inconnu « %s »" % key)
            if not isinstance(entry, dict):
                errs.append("$extensions.kosmos.forbidden.%s : attendu {surfaces: [...], raison: \"...\"}" % key)
                continue
            if not str(entry.get("raison", "")).strip():
                errs.append("$extensions.kosmos.forbidden.%s : « raison » obligatoire (justifier l'interdit)" % key)
            names = entry.get("surfaces")
            if not isinstance(names, list) or not names:
                errs.append("$extensions.kosmos.forbidden.%s : « surfaces » doit être une liste non vide" % key)
                continue
            for s in names:
                if s not in surfaces:
                    errs.append("$extensions.kosmos.forbidden : « %s » n'est pas dans surfaces" % s)
    return errs


# --- contraste ------------------------------------------------------------------------------------------------

def _last_color(text):
    """Dernière couleur d'une valeur (anneau de focus : la couleur de l'anneau extérieur)."""
    found = _COLOR_IN_TEXT.findall(text)
    return found[-1] if found else text


def contrast_matrix(tokens):
    """Rapports de contraste : textes (4,5) puis border.field et focus.ring (3) sur chaque surface listée."""
    ext = (tokens.get("$extensions") or {}).get("kosmos") if isinstance(tokens.get("$extensions"), dict) else None
    if not ext:
        raise ValueError("contrast_matrix : $extensions.kosmos absent (famille, theme, surfaces requis)")
    forbidden = {k: v.get("surfaces", []) for k, v in ext.get("forbidden", {}).items()}
    surfaces = [(s, resolve_value(tokens, tokens["role"]["surface"][s]["$value"])) for s in ext["surfaces"]]
    rows = []

    def add(label, fg, minimum):
        for name, bg in surfaces:
            if name in forbidden.get(label, []):
                continue
            ratio = contrast(_last_color(fg), bg, surface=bg)
            rows.append({"text": label, "surface": name, "ratio": ratio, "ok": ratio >= minimum})

    for name, node in tokens["role"]["text"].items():
        if name != "faint" and not name.startswith("$"):
            add("text." + name, resolve_value(tokens, node["$value"]), TEXT_MIN)
    for label in ("border.field", "focus.ring"):
        add(label, resolve_value(tokens, _leaf(tokens, "role." + label)["$value"]), NONTEXT_MIN)
    return rows


# --- CSS ------------------------------------------------------------------------------------------------------

def _css_name(path, ttype):
    group, rest = path[0], path[1:]
    if group == "primitive":
        return "--" + "-".join(rest)
    if group == "role":
        return ("--color-" if ttype == "color" else "--") + "-".join(rest)
    if group == "motion":
        return "--ease-out" if rest == ("ease",) else "--" + "-".join(rest)
    if group == "breakpoint":
        return "--bp-" + "-".join(rest)
    return "--" + "-".join(path)


def _css_ref(tokens, dotted):
    node = _leaf(tokens, dotted)
    return "var(%s)" % _css_name(tuple(dotted.split(".")), node["$type"])


def _css_font(items):
    if isinstance(items, str):
        return items
    return ", ".join(i if i in _GENERIC_FONTS else '"%s"' % i for i in items)


def _num(x):
    return ("%g" % x) if isinstance(x, float) else str(x)


def _css_value(tokens, node):
    value, ttype = node["$value"], node["$type"]
    if ttype == "fontFamily":
        return _css_font(value)
    if ttype == "cubicBezier":
        return "cubic-bezier(%s)" % ", ".join(_num(x) for x in value)
    if isinstance(value, str):
        return _REF.sub(lambda m: _css_ref(tokens, m.group(1)), value)
    return _num(value)


def build_css(tokens):
    layer1, layer2 = [], []
    for path, node in leaves(tokens):
        line = "  %s: %s;" % (_css_name(path, node["$type"]), _css_value(tokens, node))
        (layer1 if path[0] == "primitive" else layer2).append(line)
    reduced = "".join("--dur-%d:1ms;" % i for i in range(1, 5))
    return "\n".join(
        ["/* Couche 1 : primitives (valeurs brutes, jamais utilisées directement par les composants) */",
         ":root {"] + layer1 + ["}", "",
         "/* Couche 2 : rôles et échelles (ce que les composants consomment ; les rôles pointent la couche 1) */",
         ":root {"] + layer2 + ["}", "",
         "@media (prefers-reduced-motion: reduce){:root{%s}}" % reduced, ""])


# --- Tailwind -------------------------------------------------------------------------------------------------

def build_tailwind(tokens):
    """Bloc `@theme inline` : chaque entrée pointe une variable CSS, aucune valeur n'est dupliquée."""
    lines = []
    for path, node in leaves(tokens):
        group, rest, ttype = path[0], "-".join(path[1:]), node["$type"]
        src = _css_name(path, ttype)
        if group == "role" and ttype == "color":
            lines.append("  %s: var(%s);" % (src, src))
        elif group == "radius":
            lines.append("  --radius-%s: var(%s);" % (rest, src))
        elif group == "shadow":
            lines.append("  --shadow-%s: var(%s);" % (rest, src))
        elif group == "motion" and path[1] == "ease":
            lines.append("  --ease-out: var(--ease-out);")
        elif group == "breakpoint":
            lines.append("  --breakpoint-%s: var(%s);" % (rest, src))
        elif path[:2] == ("type", "family"):
            lines.append("  --font-%s: var(%s);" % (path[2], src))
        elif path[:2] == ("type", "size"):
            lines.append("  --text-%s: var(%s);" % (path[2], src))
        elif path[:2] == ("type", "weight"):
            lines.append("  --font-weight-%s: var(%s);" % (path[2], src))
        elif path[:2] == ("type", "tracking"):
            lines.append("  --tracking-%s: var(%s);" % (path[2], src))
    return "\n".join(["@theme inline {"] + lines + ["}", ""])


# --- Swift / Kotlin -------------------------------------------------------------------------------------------

def _ident(path):
    """Chemin -> identifiant camelCase (`role.text.muted` -> textMuted, `type.size.12-5` -> typeSize12_5)."""
    path = path[1:] if path[0] == "role" else path
    out, prev_digit = "", False
    for piece in (p for seg in path for p in seg.split("-") if p):
        is_digit = piece.isdigit()
        out += ("_" if (is_digit and prev_digit) else "") + (piece if not out else piece[0].upper() + piece[1:])
        prev_digit = is_digit
    return out


def _rgba(tokens, node):
    r, g, b, a = parse_color(resolve_value(tokens, node["$value"]))
    return r, g, b, a


def _numeric(tokens, node):
    """Valeur numérique d'un token dimension (px) ou ``None`` (clamp(), rem, etc.)."""
    if node["$type"] != "dimension":
        return None
    m = _NUMBER.match(str(resolve_value(tokens, node["$value"])).strip())
    return float(m.group(1)) if m else None


def _durations_ms(node):
    m = re.match(r"^(\d+(?:\.\d+)?)ms$", str(node["$value"]))
    return float(m.group(1)) if m else None


def build_swift(tokens, name="KosmosTheme"):
    lines = ["import SwiftUI", "", "enum %s {" % name]
    for path, node in leaves(tokens):
        ident = _ident(path)
        if path[0] == "role" and node["$type"] == "color":
            r, g, b, a = _rgba(tokens, node)
            lines.append("    static let %s = Color(red: %.4f, green: %.4f, blue: %.4f, opacity: %.2f)"
                         % (ident, r / 255, g / 255, b / 255, a))
        elif path[0] in ("type", "space", "radius", "breakpoint") and _numeric(tokens, node) is not None:
            lines.append("    static let %s: CGFloat = %s" % (ident, _num_clean(_numeric(tokens, node))))
        elif path[0] == "motion" and node["$type"] == "duration" and _durations_ms(node) is not None:
            lines.append("    static let %s: Double = %s" % (ident, _num_clean(_durations_ms(node) / 1000)))
    return "\n".join(lines + ["}", ""])


def build_kotlin(tokens, package="design"):
    lines = ["package %s" % package, "",
             "import androidx.compose.ui.graphics.Color", "import androidx.compose.ui.unit.dp", "",
             "object KosmosTheme {"]
    for path, node in leaves(tokens):
        ident = _ident(path)
        if path[0] == "role" and node["$type"] == "color":
            r, g, b, a = _rgba(tokens, node)
            argb = (int(round(a * 255)) << 24) | (int(round(r)) << 16) | (int(round(g)) << 8) | int(round(b))
            lines.append("    val %s = Color(0x%08X)" % (ident, argb))
        elif path[0] in ("type", "space", "radius", "breakpoint") and _numeric(tokens, node) is not None:
            lines.append("    val %s = %s.dp" % (ident, _num_clean(_numeric(tokens, node))))
        elif path[0] == "motion" and node["$type"] == "duration" and _durations_ms(node) is not None:
            lines.append("    const val %sMs = %d" % (ident, round(_durations_ms(node))))
    return "\n".join(lines + ["}", ""])


def _num_clean(x):
    return str(int(x)) if float(x).is_integer() else repr(round(x, 4))
