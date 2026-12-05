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

Composites (DTCG) : `shadow` = objet {color, offsetX, offsetY, blur, spread, inset?} ou liste d'objets (ombres
multiples) ; `border` = {color, width, style}. Jamais une chaîne CSS : les générateurs les rendent eux-mêmes.
L'anneau de focus `role.focus.ring` est l'un ou l'autre : `shadow` -> `box-shadow`, `border` -> `outline`.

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
         "border"}
SHADOW_KEYS = ("color", "offsetX", "offsetY", "blur", "spread")
BORDER_KEYS = ("color", "width", "style")
BORDER_STYLES = {"solid", "dashed", "dotted", "double", "groove", "ridge", "outset", "inset"}
_DIM = re.compile(r"^(-?\d+(?:\.\d+)?)(px|rem)$")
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
    if isinstance(value, list):
        return [resolve_value(tokens, v, _depth) for v in value]
    if isinstance(value, dict):
        return {k: resolve_value(tokens, v, _depth) for k, v in value.items()}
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
    if not any(True for _ in leaves(tokens)):
        return ["jeu de tokens vide : aucun token ($type et $value) n'a été trouvé"]
    for layer, what in (("primitive", "couche 1 : valeurs brutes"),
                        ("role", "couche 2 : rôles consommés par les composants")):
        node = tokens.get(layer)
        if not isinstance(node, dict) or not any(not k.startswith("$") for k in node):
            errs.append("couche « %s » manquante ou vide (%s) : un jeu de tokens Kosmos a deux couches"
                        % (layer, what))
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
        elif ttype == "shadow":
            errs.extend("%s : %s" % (name, e) for e in _shadow_errors(resolved))
        elif ttype == "border":
            errs.extend("%s : %s" % (name, e) for e in _border_errors(resolved))
    ext = (tokens.get("$extensions") or {}).get("kosmos") if isinstance(tokens.get("$extensions"), dict) else None
    if ext is not None:
        errs.extend(_validate_structure(tokens, ext))
    return errs


def _dim_ok(value):
    return isinstance(value, str) and _DIM.match(value.strip()) is not None


def _shadow_errors(value):
    layers = value if isinstance(value, list) else [value]
    if not layers or not all(isinstance(x, dict) for x in layers):
        return ["shadow attend un objet {color, offsetX, offsetY, blur, spread} (ou une liste de tels objets), "
                "pas une chaîne CSS"]
    errs = []
    for i, layer in enumerate(layers, 1):
        where = "couche d'ombre %d" % i if len(layers) > 1 else "ombre"
        missing = [k for k in SHADOW_KEYS if k not in layer]
        if missing:
            errs.append("%s : clé(s) manquante(s) %s" % (where, ", ".join(missing)))
            continue
        if parse_color(str(layer["color"])) is None:
            errs.append("%s : couleur illisible « %s »" % (where, layer["color"]))
        errs += ["%s : %s doit être une dimension en px ou rem (« %s »)" % (where, k, layer[k])
                 for k in SHADOW_KEYS[1:] if not _dim_ok(layer[k])]
        if "inset" in layer and not isinstance(layer["inset"], bool):
            errs.append("%s : inset doit valoir true ou false" % where)
    return errs


def _border_errors(value):
    if not isinstance(value, dict):
        return ["border attend un objet {color, width, style}, pas une chaîne CSS"]
    missing = [k for k in BORDER_KEYS if k not in value]
    if missing:
        return ["clé(s) manquante(s) %s" % ", ".join(missing)]
    errs = []
    if parse_color(str(value["color"])) is None:
        errs.append("couleur illisible « %s »" % value["color"])
    if not _dim_ok(value["width"]):
        errs.append("width doit être une dimension en px ou rem (« %s »)" % value["width"])
    if value["style"] not in BORDER_STYLES:
        errs.append("style inconnu « %s » (choix : %s)" % (value["style"], ", ".join(sorted(BORDER_STYLES))))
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

def _last_color(value):
    """Couleur qui se voit : celle de la dernière couche d'une ombre (l'anneau extérieur d'un focus), celle d'un
    border, ou la dernière couleur d'une chaîne."""
    if isinstance(value, list):
        return _last_color(value[-1]) if value else ""
    if isinstance(value, dict):
        return str(value.get("color", ""))
    found = _COLOR_IN_TEXT.findall(value)
    return found[-1] if found else value


def contrast_matrix(tokens):
    """Rapports de contraste : textes (4,5) puis border.field et focus.ring (3) sur chaque surface listée, puis le
    texte du bouton principal `accent.fg` sur `accent.fill` (4,5)."""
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
    fg, fill = _leaf(tokens, "role.accent.fg"), _leaf(tokens, "role.accent.fill")
    if fg is not None and fill is not None:
        fill_value = resolve_value(tokens, fill["$value"])
        ratio = contrast(resolve_value(tokens, fg["$value"]), fill_value, surface=fill_value)
        rows.append({"text": "accent.fg", "surface": "accent.fill", "ratio": ratio, "ok": ratio >= TEXT_MIN})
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


def _css_dim(value):
    m = _DIM.match(str(value).strip())
    return "0" if m and float(m.group(1)) == 0 else str(value).strip()


def _css_color(tokens, value):
    return _REF.sub(lambda m: _css_ref(tokens, m.group(1)), str(value))


def css_shadow(tokens, value):
    """Ombre DTCG (objet ou liste) -> valeur `box-shadow` ; un spread nul est omis, comme en CSS écrit à la main."""
    out = []
    for layer in (value if isinstance(value, list) else [value]):
        parts = ["inset"] if layer.get("inset") else []
        parts += [_css_dim(layer["offsetX"]), _css_dim(layer["offsetY"]), _css_dim(layer["blur"])]
        if _css_dim(layer["spread"]) != "0":
            parts.append(_css_dim(layer["spread"]))
        out.append(" ".join(parts + [_css_color(tokens, layer["color"])]))
    return ", ".join(out)


def css_border(tokens, value):
    """Border DTCG -> valeur `outline` / `border` (`2px solid var(--x)`)."""
    return "%s %s %s" % (_css_dim(value["width"]), value["style"], _css_color(tokens, value["color"]))


def _css_value(tokens, node):
    value, ttype = node["$value"], node["$type"]
    if ttype == "shadow":
        return css_shadow(tokens, value)
    if ttype == "border":
        return css_border(tokens, value)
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


def _dim_px(value):
    m = _DIM.match(str(value).strip())
    return float(m.group(1)) * (16 if m.group(2) == "rem" else 1)


def _swift_color(rgba):
    r, g, b, a = rgba
    return "Color(red: %.4f, green: %.4f, blue: %.4f, opacity: %.2f)" % (r / 255, g / 255, b / 255, a)


def _kotlin_color(rgba):
    r, g, b, a = rgba
    return "Color(0x%08X)" % ((int(round(a * 255)) << 24) | (int(round(r)) << 16) | (int(round(g)) << 8)
                             | int(round(b)))


def _layers(tokens, node):
    value = resolve_value(tokens, node["$value"])
    return value if isinstance(value, list) else [value]


def build_swift(tokens, name="KosmosTheme"):
    lines = ["import SwiftUI", "", "enum %s {" % name]
    for path, node in leaves(tokens):
        ident = _ident(path)
        if node["$type"] == "shadow":
            items = ["KosmosShadow(color: %s, x: %s, y: %s, blur: %s, spread: %s, inset: %s)" % (
                _swift_color(parse_color(layer["color"])),
                *(_num_clean(_dim_px(layer[k])) for k in SHADOW_KEYS[1:]),
                "true" if layer.get("inset") else "false") for layer in _layers(tokens, node)]
            lines.append("    static let %s = [%s]" % (ident, ", ".join(items)))
        elif node["$type"] == "border":
            v = resolve_value(tokens, node["$value"])
            lines.append('    static let %s = KosmosBorder(color: %s, width: %s, style: "%s")'
                         % (ident, _swift_color(parse_color(v["color"])), _num_clean(_dim_px(v["width"])),
                            v["style"]))
        elif path[0] == "role" and node["$type"] == "color":
            r, g, b, a = _rgba(tokens, node)
            lines.append("    static let %s = Color(red: %.4f, green: %.4f, blue: %.4f, opacity: %.2f)"
                         % (ident, r / 255, g / 255, b / 255, a))
        elif path[0] in ("type", "space", "radius", "breakpoint") and _numeric(tokens, node) is not None:
            lines.append("    static let %s: CGFloat = %s" % (ident, _num_clean(_numeric(tokens, node))))
        elif path[0] == "motion" and node["$type"] == "duration" and _durations_ms(node) is not None:
            lines.append("    static let %s: Double = %s" % (ident, _num_clean(_durations_ms(node) / 1000)))
    lines += ["}", "",
              "struct KosmosShadow { let color: Color; let x: CGFloat; let y: CGFloat; let blur: CGFloat; "
              "let spread: CGFloat; let inset: Bool }",
              "struct KosmosBorder { let color: Color; let width: CGFloat; let style: String }"]
    return "\n".join(lines + [""])


def build_kotlin(tokens, package="design"):
    lines = ["package %s" % package, "",
             "import androidx.compose.ui.graphics.Color", "import androidx.compose.ui.unit.Dp",
             "import androidx.compose.ui.unit.dp", "",
             "data class KosmosShadow(val color: Color, val x: Dp, val y: Dp, val blur: Dp, val spread: Dp, "
             "val inset: Boolean = false)",
             "data class KosmosBorder(val color: Color, val width: Dp, val style: String)", "",
             "object KosmosTheme {"]
    for path, node in leaves(tokens):
        ident = _ident(path)
        if node["$type"] == "shadow":
            items = ["KosmosShadow(%s, %s%s)" % (
                _kotlin_color(parse_color(layer["color"])),
                ", ".join("%s.dp" % _num_clean(_dim_px(layer[k])) for k in SHADOW_KEYS[1:]),
                ", inset = true" if layer.get("inset") else "") for layer in _layers(tokens, node)]
            lines.append("    val %s = listOf(%s)" % (ident, ", ".join(items)))
        elif node["$type"] == "border":
            v = resolve_value(tokens, node["$value"])
            lines.append('    val %s = KosmosBorder(%s, %s.dp, "%s")'
                         % (ident, _kotlin_color(parse_color(v["color"])), _num_clean(_dim_px(v["width"])),
                            v["style"]))
        elif path[0] == "role" and node["$type"] == "color":
            r, g, b, a = _rgba(tokens, node)
            argb = (int(round(a * 255)) << 24) | (int(round(r)) << 16) | (int(round(g)) << 8) | int(round(b))
            lines.append("    val %s = Color(0x%08X)" % (ident, argb))
        elif path[0] in ("type", "space", "radius", "breakpoint") and _numeric(tokens, node) is not None:
            lines.append("    val %s = %s.dp" % (ident, _num_clean(_numeric(tokens, node))))
        elif path[0] == "motion" and node["$type"] == "duration" and _durations_ms(node) is not None:
            lines.append("    const val %sMs = %d" % (ident, round(_durations_ms(node))))
    return "\n".join(lines + ["}", ""])


# --- Rust ---------------------------------------------------------------------------------------------------

def _rust_name(path):
    """Chemin -> constante en SCREAMING_SNAKE_CASE (`role.text.muted` -> TEXT_MUTED, `space.8` -> SPACE_8)."""
    path = path[1:] if path[0] == "role" else path
    return "_".join(p for seg in path for p in re.split(r"[-.]", seg) if p).upper()


def _rust_float(x):
    return repr(round(float(x), 4))


def build_rust(tokens):
    """theme.rs : constantes (couleurs de rôle, tailles, espaces, rayons, seuils, durées) pour Leptos, Dioxus, egui ou Slint.
    Couleurs : struct `Rgba` (octets 0-255). Les ombres, bordures et familles de police restent dans tokens/*.css."""
    lines = ["// kosmos:tokens — fichier généré par `design build --targets rust` : ne pas modifier à la main.",
             "// Les composants Leptos utilisent les variables CSS de tokens/*.css ; ce module sert aux interfaces natives",
             "// (Dioxus, egui, Slint) et aux calculs. Tailles en pixels (f32), durées en millisecondes (u32).",
             "#![allow(dead_code)]", "",
             "#[derive(Clone, Copy, Debug, PartialEq, Eq)]",
             "pub struct Rgba {", "    pub r: u8,", "    pub g: u8,", "    pub b: u8,", "    pub a: u8,", "}", "",
             "impl Rgba {", "    pub const fn new(r: u8, g: u8, b: u8, a: u8) -> Self {", "        Self { r, g, b, a }",
             "    }", "}", ""]
    taken = set()

    def const(path, suffix=""):
        """Nom unique : le plus court d'abord ; sur collision, chemin complet (avec « role »), puis numéro."""
        full = "_".join(p for seg in path for p in re.split(r"[-.]", seg) if p).upper() + suffix
        for cand in (_rust_name(path) + suffix, full):
            if cand not in taken:
                taken.add(cand)
                return cand
        n = 2
        while "%s_%d" % (full, n) in taken:
            n += 1
        taken.add("%s_%d" % (full, n))
        return "%s_%d" % (full, n)

    for path, node in leaves(tokens):
        if path[0] == "role" and node["$type"] == "color":
            r, g, b, a = _rgba(tokens, node)
            lines.append("pub const %s: Rgba = Rgba::new(%d, %d, %d, %d);"
                         % (const(path), round(r), round(g), round(b), round(a * 255)))
        elif path[0] in ("type", "size", "space", "radius", "breakpoint") and _numeric(tokens, node) is not None:
            lines.append("pub const %s: f32 = %s;" % (const(path), _rust_float(_numeric(tokens, node))))
        elif path[0] == "motion" and node["$type"] == "duration" and _durations_ms(node) is not None:
            lines.append("pub const %s: u32 = %d;" % (const(path, "_MS"), round(_durations_ms(node))))
    return "\n".join(lines + [""])


def _num_clean(x):
    return str(int(x)) if float(x).is_integer() else repr(round(x, 4))
