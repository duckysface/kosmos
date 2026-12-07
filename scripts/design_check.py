#!/usr/bin/env python3
"""Règles d'audit design : accessibilité, anti-« bouillie IA », motion et garde-fous du système. Stdlib uniquement.

    python scripts/design_check.py <dossier> [--tokens fichier.tokens.json] [--json]

Deux familles de règles :
  - règles regex (`RULES`, `check_files`) : un constat par occurrence, avec `chemin/relatif:ligne` ;
  - garde-fous calculés (`check_computed`) : contraste, focus, variables, couverture, échelles, texte trop petit.
`check_all` fusionne les deux et trie les ❌ (bloquants pour la livraison design) avant les ⚠️.
Sources reformulées : web-design-guidelines (a11y), emil-design-eng (motion), impeccable et
design-taste-frontend (anti-slop). Voir NOTICE.md.
"""
import functools
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design_color import composite, contrast, parse_color, to_hex, to_oklab  # noqa: E402
from design_tokens import (SKIP_DIRS, STYLE_EXT, _FUNC, _HEX, _LEN, _is_skipped_file, _read,  # noqa: E402
                           _style_files, _to_px, duration_ms, expand_vars, resolve_var, scan_styles)

BLOCK = "❌"
WARN = "⚠️"
MAX_PER_RULE_FILE = 50
MAX_UI_WEIGHTS = 3          # ADN E2 : trois graisses d'interface au plus (G08 et la QA E2 partagent ce seuil)
WEB_EXT = {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".astro", ".js", ".ts"}
MARKUP_EXT = {".html", ".htm"}
JS_EXT = {".js", ".jsx", ".ts", ".tsx"}
FONT_BLACKLIST = {"inter", "roboto", "open sans", "lato", "montserrat", "poppins", "space grotesk",
                  "plus jakarta sans", "outfit", "instrument sans", "instrument serif", "fraunces",
                  "ibm plex sans"}
LAYOUT_PROPS = ("width", "height", "top", "left", "margin", "padding")
_WEBDESIGN = "web-design-guidelines"
_EMIL = "emil-design-eng"
_SLOP = "impeccable, design-taste-frontend"
_KOSMOS = "kosmos"
_NUMB = r"(-?(?:\d+\.?\d*|\.\d+))"
_TAG = r"(?:=>|[^>]){0,2000}"
_OK_FUNC = re.compile(r"(?<![\w-])ok(?:lch|lab)\(\s*[^()]*\)", re.I)
_FOCUS_VISIBLE = re.compile(r"(?<![\w-])focus-visible(?![\w-])")
# Emoji : pictogrammes (U+1F000–1FAFF) ; dans les symboles divers, dingbats et flèches (U+2600–27BF,
# U+2B00–2BFF), seulement ceux affichés en emoji par défaut (✨, ⚡, ✅…) ou suivis du sélecteur U+FE0F : une
# coche ✓ ✔, une croix ✗ ✘ ou une étoile ★ ☆ seules sont du texte. Une séquence compte pour un seul emoji :
# drapeau (deux indicateurs régionaux), teinte de peau (U+1F3FB–1F3FF), suite liée par U+200D (ZWJ).
_EMOJI_PRES = (r"\u2614\u2615\u2648-\u2653\u267F\u2693\u26A1\u26AA\u26AB\u26BD\u26BE\u26C4\u26C5\u26CE\u26D4"
               r"\u26EA\u26F2\u26F3\u26F5\u26FA\u26FD\u2705\u270A\u270B\u2728\u274C\u274E\u2753-\u2755\u2757"
               r"\u2795-\u2797\u27B0\u27BF\u2B1B\u2B1C\u2B50\u2B55")
_EMOJI_ONE = (r"(?:[\U0001F1E6-\U0001F1FF]{2}|[\U0001F000-\U0001FAFF][\U0001F3FB-\U0001F3FF]?\uFE0F?"
              r"|[%s]\uFE0F?|[\u2600-\u27BF\u2B00-\u2BFF]\uFE0F)" % _EMOJI_PRES)
_EMOJI = re.compile(r"%s(?:\u200D%s)*" % (_EMOJI_ONE, _EMOJI_ONE))
_EMOJI_HOST = re.compile(r"<(/?)(button|h[1-3]|a|li)(?![\w-])[^<>]*>", re.I)
_MOTION_OK = re.compile(r"modal|drawer|toast", re.I)
LOADER = re.compile(r"spinner|loader|progress|skeleton", re.I)   # boucles continues : durée longue et linear admis
_MOTION_DECL = r"(?:transition|animation)(?:-duration)?\s*:[^;{}]*"


@dataclass
class Finding:
    rule: str
    level: str          # "❌" | "⚠️"
    category: str       # "a11y" | "slop" | "motion" | "systeme"
    message: str
    where: str          # "chemin/relatif:ligne" ou ""
    source: str


@dataclass
class Rule:
    id: str
    level: str
    category: str
    pattern: "re.Pattern"
    exts: set
    message: str
    source: str
    test: Optional[Callable] = None   # test(match, texte, ext) -> bool : confirme (ou écarte) une occurrence


# --- aides ----------------------------------------------------------------------------------------------------

def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def _line_text(text, pos):
    a = text.rfind("\n", 0, pos) + 1
    b = text.find("\n", pos)
    return text[a:b if b >= 0 else len(text)]


def _attr(tag, name):
    m = re.search(r"(?<![\w-])" + name + r"\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|\{?([^\s>}]+))", tag, re.I)
    return next((g for g in m.groups() if g is not None), None) if m else None


def _chroma_hue(color_text):
    c = parse_color(color_text)
    if c is None:
        return None
    _, a, b = to_oklab(c[:3])
    return math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _colors_in(text):
    return [m.group(0) for rx in (_HEX, _FUNC, _OK_FUNC) for m in rx.finditer(text)]


def _split_top(text, sep=","):
    out, depth, cur = [], 0, []
    for ch in text:
        depth += (ch == "(") - (ch == ")")
        if ch == sep and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def _layer_lengths(layer):
    bare = re.sub(r"(?:rgba?|hsla?)\([^()]*\)|#[0-9a-fA-F]{3,8}\b", " ", layer)
    return [_to_px(n, u or None) for n, u in
            re.findall(r"(?<![\w.#-])" + _NUMB + r"(px|rem|em)?(?![\w%.-])", bare)]


# --- tests contextuels des règles ----------------------------------------------------------------------------

def _t_div_click(m, text, ext=None):
    tag = m.group(0)
    return re.search(r"\bonclick\s*=", tag, re.I) is not None and not re.search(r"\brole\s*=", tag, re.I)


def _t_img_alt(m, text, ext=None):
    return re.search(r"(?<![\w-])alt\s*=", m.group(0), re.I) is None


def _t_outline(m, text, ext=None):
    return ":focus-visible" not in text


def _t_lang(m, text, ext=None):
    return not re.search(r"\blang\s*=", m.group(0), re.I)


def _t_autocomplete(m, text, ext=None):
    tag = m.group(0)
    kind = (_attr(tag, "type") or "").lower()
    return kind in ("email", "password", "tel") and not re.search(r"\bautocomplete\s*=", tag, re.I)


def _t_label(m, text, ext=None):
    tag = m.group(0)
    if (_attr(tag, "type") or "").lower() in ("hidden", "submit", "button", "reset", "image"):
        return False
    if re.search(r"\baria-label(?:ledby)?\s*=", tag, re.I):
        return False
    ident = _attr(tag, "id")
    if ident and re.search(r"(?:\bfor|\bhtmlFor)\s*=\s*[\"'{]*" + re.escape(ident) + r"(?![\w-])", text):
        return False
    return "<label" not in _line_text(text, m.start()).lower()


def _block_at(text, pos):
    """(sélecteur, corps) du bloc `sel { … }` qui contient `pos` ; ("", "") hors bloc."""
    a = text.rfind("{", 0, pos)
    if a < 0 or text.rfind("}", 0, pos) > a:
        return "", ""
    start = max(text.rfind("{", 0, a), text.rfind("}", 0, a), text.rfind(";", 0, a)) + 1
    b = text.find("}", pos)
    return text[start:a], text[a + 1:b if b >= 0 else len(text)]


def _motion_exempt(decl, selector, body):
    """Durée longue admise : modal, drawer, toast ; ou boucle infinie d'un indicateur de chargement."""
    if _MOTION_OK.search(decl) or _MOTION_OK.search(selector):
        return True
    return LOADER.search(selector) is not None and re.search(r"(?<![\w-])infinite(?![\w-])", body) is not None


def _too_long(value):
    """Une durée (la première de chaque segment ; la seconde est un délai) dépasse-t-elle 500 ms ?"""
    for seg in _split_top(value):
        d = re.search(r"(?<![\w.-])" + _NUMB + r"(ms|s)(?![\w-])", seg)
        if d and float(d.group(1)) * (1000 if d.group(2) == "s" else 1) > 500:
            return True
    return False


def _t_long(m, text, ext=None):
    decl = m.group(0)
    # Exemption par sélecteur seulement dans une feuille de style ou un bloc <style> (jamais un nom de fonction JS).
    selector, body = ("", "") if ext in JS_EXT else _block_at(_style_text(text, ext), m.start())
    if _motion_exempt(decl, selector, body):
        return False
    return _too_long(decl.split(":", 1)[1])


def _t_layout(m, text, ext=None):
    for seg in _split_top(m.group(0).split(":", 1)[1]):
        words = re.findall(r"[a-z-]+", seg.strip().lower())
        if words and any(words[0] == p or words[0].startswith(p + "-") for p in LAYOUT_PROPS):
            return True
    return False


def _t_font(m, text, ext=None):
    families = _split_top(m.group(1))
    return families[0].strip().strip("\"'").strip().lower() in FONT_BLACKLIST


def _t_violet(m, text, ext=None):
    for c in _colors_in(m.group(0)):
        ch = _chroma_hue(c)
        if ch and ch[0] > 0.08 and 270 <= ch[1] <= 330:
            return True
    return False


def _t_glow(m, text, ext=None):
    for layer in _split_top(m.group(1)):
        lens = _layer_lengths(layer)
        if len(lens) >= 3 and lens[2] >= 24:
            for c in _colors_in(layer):
                ch = _chroma_hue(c)
                if ch and ch[0] >= 0.1:
                    return True
    return False


def _t_emoji(m, text, ext=None):
    """L'emoji est-il dans le texte d'un bouton, d'un titre h1–h3, d'un lien ou d'un élément de liste ? On remonte
    au plus 500 caractères : une balise ouvrante de ces éléments doit y rester ouverte."""
    before = text[max(0, m.start() - 500):m.start()]
    if before.rfind("<") > before.rfind(">"):          # dans une balise (attribut), pas dans le texte
        return False
    open_tags = []
    for t in _EMOJI_HOST.finditer(before):
        name = t.group(2).lower()
        if not t.group(1):
            open_tags.append(name)
        elif name in open_tags:
            del open_tags[len(open_tags) - 1 - open_tags[::-1].index(name)]
    return bool(open_tags)


def _t_gradient_text(m, text, ext=None):
    body = m.group(0)
    return (re.search(r"(?<![\w-])(?:-webkit-)?background-clip\s*:\s*text(?![\w-])", body, re.I) is not None
            and re.search(r"(?<![\w-])(?:repeating-)?(?:linear|radial|conic)-gradient\(", body, re.I) is not None)


def _t_bounce(m, text, ext=None):
    return float(m.group(1)) > 1 or float(m.group(2)) > 1


def _rx(p, flags=re.I):
    return re.compile(p, flags)


RULES = [
    Rule("A11Y-ZOOM", BLOCK, "a11y", _rx(r"user-scalable\s*=\s*(?:no|0)\b|maximum-scale\s*=\s*1(?:\.0*)?(?![\d.])"),
         WEB_EXT, "Zoom bloqué par le viewport : l'utilisateur doit pouvoir agrandir la page.", _WEBDESIGN),
    Rule("A11Y-PASTE", BLOCK, "a11y", _rx(r"on-?paste\s*=\s*(?:\{[^}]*?|\"[^\"]*?|'[^']*?)preventDefault"),
         WEB_EXT, "Collage interdit dans un champ : laisser coller (mots de passe, codes).", _WEBDESIGN),
    Rule("A11Y-IMG-ALT", WARN, "a11y", _rx(r"<img\b" + _TAG + ">"),
         WEB_EXT, "Image sans attribut alt (alt=\"\" si elle est décorative).", _WEBDESIGN, _t_img_alt),
    Rule("A11Y-DIV-CLICK", WARN, "a11y", _rx(r"<(?:div|span)\b" + _TAG + ">"),
         WEB_EXT, "div/span cliquable sans role : utiliser <button> ou ajouter role, tabindex et clavier.",
         _WEBDESIGN, _t_div_click),
    Rule("A11Y-OUTLINE", WARN, "a11y", _rx(r"outline\s*:\s*(?:none|0)(?![\w.-])"),
         STYLE_EXT, "outline supprimé sans :focus-visible dans le fichier : le focus clavier disparaît.",
         _WEBDESIGN, _t_outline),
    Rule("A11Y-LANG", WARN, "a11y", _rx(r"<html\b[^>]*>"), MARKUP_EXT,
         "<html> sans attribut lang : lecteurs d'écran et césure en dépendent.", _WEBDESIGN, _t_lang),
    Rule("A11Y-AUTOCOMPLETE", WARN, "a11y", _rx(r"<input\b" + _TAG + ">"), WEB_EXT,
         "Champ email/password/tel sans autocomplete.", _WEBDESIGN, _t_autocomplete),
    Rule("A11Y-LABEL", WARN, "a11y", _rx(r"<input\b" + _TAG + ">"), WEB_EXT,
         "Champ sans nom accessible (aria-label, <label for> ou <label> parent).", _WEBDESIGN, _t_label),
    Rule("MOTION-ALL", WARN, "motion", _rx(r"transition\s*:\s*all\b"), STYLE_EXT,
         "transition: all anime des propriétés non voulues : lister les propriétés.", _EMIL),
    Rule("MOTION-SCALE0", WARN, "motion", _rx(r"scale\(\s*0(?:\.0+)?\s*\)"), STYLE_EXT,
         "scale(0) : un élément ne naît pas de rien, partir de 0.95 avec l'opacité.", _EMIL),
    Rule("MOTION-LONG", WARN, "motion", _rx(_MOTION_DECL), STYLE_EXT,
         "Durée > 500 ms pour une interface : viser 100 à 300 ms (hors modal, drawer, toast).", _EMIL, _t_long),
    Rule("MOTION-LAYOUT", WARN, "motion", _rx(r"transition(?:-property)?\s*:[^;{}]*"), STYLE_EXT,
         "Transition d'une propriété de mise en page : animer transform et opacity.", _EMIL, _t_layout),
    Rule("SLOP-FONT", WARN, "slop", _rx(r"font-?family\s*:\s*[\"']?([^;}{\n]*)"), STYLE_EXT,
         "Police par défaut des interfaces génériques : choisir une famille qui porte la marque.", _SLOP, _t_font),
    Rule("SLOP-VIOLET-GRADIENT", WARN, "slop", _rx(r"linear-gradient\((?:[^()]|\([^()]*\))*\)"), STYLE_EXT,
         "Dégradé violet/indigo (teinte 270-330°, chroma > 0,08) : signature d'interface générique.", _SLOP,
         _t_violet),
    Rule("SLOP-GLOW", WARN, "slop", _rx(r"box-shadow\s*:\s*([^;}{]*)"), STYLE_EXT,
         "Halo coloré diffus (flou ≥ 24 px, couleur saturée) : préférer une ombre sobre.", _SLOP, _t_glow),
    Rule("SLOP-EMOJI-ICON", WARN, "slop", _EMOJI, WEB_EXT,
         "Emoji utilisé comme icône (bouton, titre, lien ou élément de liste) : utiliser un jeu d'icônes.", _SLOP,
         _t_emoji),
    Rule("SLOP-GRADIENT-TEXT", WARN, "slop", _rx(r"\{[^{}]*\}"), STYLE_EXT,
         "Texte en dégradé (background-clip: text) : signature d'interface générique, préférer une couleur pleine.",
         _SLOP, _t_gradient_text),
    Rule("SLOP-BOUNCE", WARN, "slop",
         _rx(r"cubic-bezier\(\s*[^,()]+,\s*" + _NUMB + r"\s*,\s*[^,()]+,\s*" + _NUMB + r"\s*\)"), STYLE_EXT,
         "Courbe à rebond (y > 1) : effet gadget, préférer une décélération nette.", _SLOP, _t_bounce),
]


# --- règles regex ---------------------------------------------------------------------------------------------

def _files(root):
    root = Path(root)
    for path in _style_files(root):
        text = _read(path)
        if text is not None:
            yield path.relative_to(root).as_posix(), path.suffix.lower(), text


_ANY_COMMENT = re.compile(r"/\*.*?\*/|<!--.*?-->", re.S)
# JS/TS : seulement un commentaire bloc en début de ligne, juste après `{` (JSX `{/* */}`) ou après la fin d'une
# instruction (`;`) ; ailleurs, `/*` peut être dans une chaîne (`"src/*.js"`).
_JS_COMMENT = re.compile(r"(^[ \t]*|[{;][ \t]*)(/\*.*?\*/)", re.S | re.M)


def _blank(s):
    return re.sub(r"[^\n]", " ", s)


def _rule_text(raw, ext):
    """Texte vu par les règles regex : commentaires remplacés par des espaces, sauts de ligne gardés."""
    if ext in JS_EXT:
        return _JS_COMMENT.sub(lambda m: m.group(1) + _blank(m.group(2)), raw)
    return _ANY_COMMENT.sub(lambda m: _blank(m.group(0)), raw)


BRAND_DOCS = ("DESIGN.md", "docs/design/brand.md")


def _documented_text(root):
    """Texte de DESIGN.md et docs/design/brand.md du projet (en minuscules) : une police réflexe qui y est nommée est
    un choix documenté, pas un réflexe."""
    parts = []
    for rel in BRAND_DOCS:
        path = Path(root) / rel
        if path.is_file():
            parts.append(_read(path) or "")
    return "\n".join(parts).lower()


def _font_documented(m, documented):
    if not documented:
        return False
    name = _split_top(m.group(1))[0].strip().strip("\"'").strip().lower()
    return re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", documented) is not None


def check_files(root):
    """Applique les règles regex à chaque fichier de style/markup de `root`. Les commentaires `/* */` et `<!-- -->`
    sont remplacés par des espaces (sauts de ligne gardés ; en JS/TS, voir `_JS_COMMENT`) ; les commentaires `//`
    restent (risque avec les URL)."""
    out = []
    documented = _documented_text(root)
    for rel, ext, raw in _files(root):
        text = _rule_text(raw, ext)
        for rule in RULES:
            if ext not in rule.exts:
                continue
            n = 0
            for m in rule.pattern.finditer(text):
                if rule.test is not None and not rule.test(m, text, ext):
                    continue
                if rule.id == "SLOP-FONT" and _font_documented(m, documented):
                    continue
                out.append(Finding(rule.id, rule.level, rule.category, rule.message,
                                   "%s:%d" % (rel, _line_of(text, m.start())), rule.source))
                n += 1
                if n >= MAX_PER_RULE_FILE:
                    break
    return out


# --- garde-fous calculés --------------------------------------------------------------------------------------

_BODY_RX = re.compile(r"\{([^{}]*)\}")
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_CSS_EXT = {".css", ".scss", ".sass", ".less", ".html", ".htm", ".vue", ".svelte", ".astro"}


def _blocks(text):
    """Blocs `sélecteur { corps }` sans accolade imbriquée -> (sélecteur, début du corps, corps). Le sélecteur va de
    la dernière accolade (ou du bloc précédent) jusqu'à `{`. Temps linéaire : une expression qui capture aussi le
    sélecteur revenait en arrière sur chaque position d'un long texte sans accolade (HTML de 150 Ko : 2 min)."""
    prev = 0
    for m in _BODY_RX.finditer(text):
        start = max(text.rfind("}", prev, m.start()), text.rfind("{", prev, m.start()), prev - 1) + 1
        prev = m.end()
        if start < m.start():
            yield text[start:m.start()], m.start(1), m.group(1)


def _blank_comments(text):
    """Remplace les commentaires CSS par des espaces (les sauts de ligne restent : les numéros de ligne tiennent)."""
    return _COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _resolve_value(value, defined):
    """Valeur d'une déclaration sans !important, variables CSS résolues (ou leur valeur de repli) ; telle quelle si
    une variable reste introuvable."""
    value = re.sub(r"\s*!important\s*$", "", value.strip().rstrip(";").strip(), flags=re.I)
    resolved = expand_vars(value, defined)
    return (resolved if resolved else value).strip()


def _resolve_rgba(value, defined):
    """Couleur (r, g, b, a) d'une déclaration, transparence comprise ; None si illisible."""
    value = _resolve_value(value, defined)
    return parse_color(value) if value else None


def _resolve_color(value, defined):
    """Comme `_resolve_rgba`, mais seulement pour une couleur opaque."""
    c = _resolve_rgba(value, defined)
    return c if c and c[3] >= 1 else None


def _is_large(body):
    sm = re.search(r"(?<![\w-])font-size\s*:\s*" + _NUMB + r"(px|rem|em)", body)
    if not sm:
        return False
    px = _to_px(sm.group(1), sm.group(2))
    wm = re.search(r"(?<![\w-])font-weight\s*:\s*(\d{3}|bold)", body)
    bold = bool(wm) and (wm.group(1) == "bold" or int(wm.group(1)) >= 700)
    return px >= 24 or (px >= 18.66 and bold)


_MARKUP_STYLE = {".html", ".htm", ".vue", ".svelte", ".astro"}
_STYLE_TAG = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.I | re.S)
_DISABLED = re.compile(r":disabled|\[disabled|\[aria-disabled|\.is-disabled(?![\w-])|\.disabled(?![\w-])", re.I)
_NOT_TEXT_COLOR = {"inherit", "currentcolor", "transparent", "initial", "unset", "revert", "revert-layer"}
_PSEUDO = re.compile(r"::?[\w-]+(?:\([^()]*\))?")
_DARK = re.compile(r"(?<![\w-])color-scheme\s*:\s*[^;}]*\bdark\b"
                   r"|name\s*=\s*[\"']color-scheme[\"'][^>]*\bdark\b", re.I)
_BG_DECL = re.compile(r"(?<![\w-])background(?:-color)?\s*:\s*([^;]+)")
_FG_DECL = re.compile(r"(?<![\w-])color\s*:\s*([^;]+)")
_PAGE_SELECTORS = ("body", "html", ":root", "main")
_NO_BG = {"none", "transparent", "inherit", "initial", "unset", "revert", "revert-layer"}
_WHITE = (255, 255, 255, 1.0)
PRESUMED_NOTE = "(fond supposé : page)"


def _style_only(text, ext):
    """Dans un fichier de balisage, ne garde que le contenu des <style> (le reste devient des espaces, les sauts de
    ligne restent) : les sélecteurs ne ramassent pas de HTML."""
    if ext not in _MARKUP_STYLE:
        return text
    out, pos = [], 0
    for m in _STYLE_TAG.finditer(text):
        out += [re.sub(r"[^\n]", " ", text[pos:m.start(1)]), m.group(1)]
        pos = m.end(1)
    out.append(re.sub(r"[^\n]", " ", text[pos:]))
    return "".join(out)


@functools.lru_cache(maxsize=8)
def _style_text(text, ext):
    """`_style_only` en cache : la règle MOTION-LONG le demande à chaque occurrence d'un même fichier."""
    return _style_only(text, ext)


def _norm_selector(sel):
    sel = re.sub(r"\s*([>+~])\s*", r" \1 ", sel.split(";")[-1].strip())
    return re.sub(r"\s+", " ", sel).strip()


def _ancestors(sel):
    """Sélecteurs ancêtres écrits dans le sélecteur lui-même, du plus proche au plus lointain :
    `.footer .links a` -> `.footer .links`, `.footer`. Un frère (`+`, `~`) n'est pas un ancêtre."""
    parts, out = sel.split(), []
    while parts:
        parts.pop()
        while parts and parts[-1] in ("+", "~"):
            parts.pop()
            if parts:
                parts.pop()
        if parts and parts[-1] == ">":
            parts.pop()
        if parts:
            out.append(" ".join(parts))
    return out


def _bg_kind(value, defined):
    """("none", None) : pas de fond ; ("color", rgba) ; ("unresolved", None) : dégradé, image ou valeur illisible."""
    v = _resolve_value(value, defined)
    low = v.lower()
    if "gradient" in low or "url(" in low:
        return "unresolved", None
    if low in _NO_BG:
        return "none", None
    c = parse_color(v)
    if c is None:
        found = [p for w in _split_top(v, " ") if w.strip() and (p := parse_color(w.strip()))]
        if len(found) != 1:
            return "unresolved", None
        c = found[0]
    return ("none", None) if c[3] <= 0 else ("color", c)


def _css_rules(root):
    """(règles, sombre) : règles = [(rel, texte, début du corps, corps, sélecteurs normalisés)] ; sombre : un
    `color-scheme: dark` est déclaré quelque part."""
    rules, dark = [], False
    for rel, ext, text in _files(root):
        if ext not in _CSS_EXT:
            continue
        clean = _blank_comments(text)
        dark = dark or _DARK.search(clean) is not None
        for selector, body_start, body in _blocks(_style_only(clean, ext)):
            sels = [s for s in (_norm_selector(p) for p in _split_top(selector))
                    if s and not s.startswith("@") and not re.fullmatch(r"from|to|[\d.]+%", s)]
            if sels:
                rules.append((rel, text, body_start, body, sels))
    return rules, dark


def _background(levels, defined, dark):
    """Fond opaque résolu à partir des valeurs de fond, du plus proche au plus lointain.
    -> (rgb, blanc supposé) ; (None, False) si le fond n'est pas mesurable. « Blanc supposé » : aucun niveau, page
    comprise, ne pose de fond opaque et le blanc du navigateur sert de base."""
    layers, base = [], None
    for value in levels:
        kind, c = _bg_kind(value, defined)
        if kind == "unresolved":
            return None, False
        if kind == "none":
            continue
        if c[3] >= 1:
            base = c
            break
        layers.append(c)
    assumed = base is None
    if assumed:
        if dark:
            return None, False
        base = _WHITE
    rgb = base[:3]
    for c in reversed(layers):
        rgb = composite(c, rgb)
    return rgb, assumed


# --- fond posé par un ancêtre HTML -----------------------------------------------------------------------------
# Quand ni la règle ni les ancêtres écrits dans son sélecteur ne posent de fond opaque, le fond vient du balisage :
# on lit les fichiers HTML (stdlib `html.parser`), on trouve les éléments visés par le sélecteur du texte (formes
# simples : balise, .classe, #id, [attr], [attr=v], composés, descendant, enfant `>`) et on remonte leurs
# ancêtres jusqu'au premier fond opaque. Toute autre forme : élément non trouvé, donc « non vérifié » si la page
# seule tranche mal.

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track",
         "wbr"}
_STATE = re.compile(r":(?:hover|focus|focus-visible|focus-within|active|visited|target|disabled|enabled|checked"
                    r"|invalid|valid|required|optional|placeholder-shown|read-only|read-write|indeterminate)"
                    r"(?![\w-])", re.I)
_PSEUDO_EL = re.compile(r"::[\w-]+(?:\([^()]*\))?|:(?:before|after|first-line|first-letter)(?![\w-])", re.I)
_POS_DECL = re.compile(r"(?<![\w-])position\s*:\s*([\w-]+)", re.I)
_OVERLAY_POS = {"absolute", "fixed"}
_GEO_DECL = re.compile(r"(?<![\w-])(inset|top|left|width|height)\s*:", re.I)
_INSET0 = re.compile(r"(?<![\w-])inset\s*:\s*0(?:px|%)?\s*(?:[;}]|$)", re.I)
_V_FULL = re.compile(r"(?<![\w-])(?:top\s*:\s*0(?:px|%)?|height\s*:\s*100%)\s*(?:[;}]|$)", re.I)
_H_FULL = re.compile(r"(?<![\w-])(?:left\s*:\s*0(?:px|%)?|width\s*:\s*100%)\s*(?:[;}]|$)", re.I)
_MEDIA = {"img", "video", "picture", "canvas", "svg", "iframe", "object", "embed"}
_COMPOUND = re.compile(r"(\*|[a-zA-Z][\w-]*)?((?:[.#][\w-]+|\[[^\[\]]*\])*)")
_ATTR_SEL = re.compile(r"\[\s*([\w-]+)\s*(?:=\s*(?:\"([^\"]*)\"|'([^']*)'|([\w-]+))\s*)?\]")


def _covering(body):
    """Déclarations qui étendent un calque positionné sur toute la boîte de son parent (inset: 0, ou haut et gauche
    à 0, ou 100 %)."""
    return bool(_INSET0.search(body) or (_V_FULL.search(body) and _H_FULL.search(body)))


class _Node:
    __slots__ = ("tag", "id", "classes", "attrs", "parent", "children", "rel", "line")

    def __init__(self, tag, attrs, parent, rel, line):
        a = dict(attrs)
        self.tag, self.parent, self.children, self.rel, self.line = tag, parent, [], rel, line
        if parent is not None:
            parent.children.append(self)
        self.id = (a.get("id") or "").strip()
        self.classes = frozenset((a.get("class") or "").split())
        self.attrs = {k.lower(): (v if v is not None else "") for k, v in attrs}


class _Tree(HTMLParser):
    """Arbre minimal (balise, id, classes, parent, ligne) ; une balise fermante sans ouvrante est ignorée, une
    fermante referme ce qui reste ouvert au-dessus d'elle."""

    def __init__(self, rel):
        super().__init__(convert_charrefs=True)
        self.rel, self.nodes, self.stack = rel, [], []

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, attrs, self.stack[-1] if self.stack else None, self.rel, self.getpos()[0])
        self.nodes.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.nodes.append(_Node(tag, attrs, self.stack[-1] if self.stack else None, self.rel, self.getpos()[0]))

    def handle_endtag(self, tag):
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k].tag == tag:
                del self.stack[k:]
                break


@functools.lru_cache(maxsize=64)
def _html_nodes(rel, text):
    """Éléments d'un fichier HTML, lus une seule fois par audit (le cache garde le texte comme clé)."""
    tree = _Tree(rel)
    try:
        tree.feed(text)
        tree.close()
    except Exception:          # HTML trop cassé pour le parseur : ses éléments ne comptent pas
        return ()
    return tuple(tree.nodes)


_LINK_TAG = re.compile(r"<link\b[^>]*>", re.I)
_IMPORT = re.compile(r"@import\s+(?:url\(\s*)?[\"']?([^\"')\s;]+)", re.I)


def _html_tree(root):
    """-> (éléments de tous les fichiers HTML, rang de chargement de chaque feuille de style).

    Le rang suit les <link rel="stylesheet"> des pages, chaque @import passant avant la feuille qui l'importe ;
    une feuille jamais liée n'a pas de rang (son ordre dans la cascade n'est pas connu)."""
    nodes, links, sheets = [], [], {}
    for rel, ext, text in _files(root):
        if ext in MARKUP_EXT:
            nodes.extend(_html_nodes(rel, text))
            for tag in _LINK_TAG.findall(_blank_comments(_ANY_COMMENT.sub(" ", text))):
                if re.search(r"\brel\s*=\s*[\"']?stylesheet\b", tag, re.I):
                    href = _attr(tag, "href")
                    if href:
                        links.append((rel, href))
        elif ext in _CSS_EXT:
            sheets[rel] = text
    rank = {}

    def target(base, href):
        href = href.split("?")[0].split("#")[0]
        if not href or re.match(r"[a-z][\w+.-]*:|//", href, re.I):
            return None
        parts = [] if href.startswith("/") else base.split("/")[:-1]
        for piece in href.lstrip("/").split("/"):
            if piece == "..":
                if not parts:
                    return None
                parts.pop()
            elif piece not in ("", "."):
                parts.append(piece)
        return "/".join(parts)

    def visit(sheet, seen):
        if sheet is None or sheet in rank or sheet in seen or sheet not in sheets:
            return
        seen.add(sheet)
        for href in _IMPORT.findall(_blank_comments(sheets[sheet])):
            visit(target(sheet, href), seen)
        rank[sheet] = len(rank)

    for page, href in links:
        visit(target(page, href), set())
    return nodes, rank


def _parse_selector(sel):
    """Sélecteur simple -> [(combinateur vers la gauche, (balise, id, classes, attributs))] ; None pour toute autre
    forme (pseudo-classe, frère, attribut autre que [a] ou [a=v], échappement…)."""
    sel = re.sub(r"(?i):root(?![\w-])", "html", sel)
    out, comb = [], " "
    for tok in sel.split():
        if tok == ">":
            if not out or comb == ">":
                return None
            comb = ">"
            continue
        m = _COMPOUND.fullmatch(tok)
        if tok in ("+", "~") or not m:
            return None
        rest = re.sub(r"\[[^\[\]]*\]", "", m.group(2))
        ids = re.findall(r"#([\w-]+)", rest)
        if len(ids) > 1:
            return None
        attrs = []
        for a in re.findall(r"\[[^\[\]]*\]", m.group(2)):
            am = _ATTR_SEL.fullmatch(a)
            if not am:
                return None
            value = next((g for g in am.groups()[1:] if g is not None), None)
            attrs.append((am.group(1).lower(), value))
        tag = (m.group(1) or "").lower()
        out.append((comb, ("" if tag == "*" else tag, ids[0] if ids else "",
                           frozenset(re.findall(r"\.([\w-]+)", rest)), tuple(attrs))))
        comb = " "
    return out if out and comb == " " else None


def _specificity(parts):
    return tuple(map(sum, zip(*[(bool(c[1]), len(c[2]) + len(c[3]), bool(c[0])) for _comb, c in parts])))


def _compound_ok(node, c):
    tag, id_, classes, attrs = c
    return ((not tag or node.tag == tag) and (not id_ or node.id == id_) and classes <= node.classes
            and all(k in node.attrs and (v is None or node.attrs[k] == v) for k, v in attrs))


def _keys(node):
    return frozenset(["#" + node.id] if node.id else []) | {"." + c for c in node.classes} | {node.tag}


def _keys_of(compound):
    tag, id_, classes, _attrs = compound
    return frozenset(["#" + id_] if id_ else []) | {"." + c for c in classes} | ({tag} if tag else set())


class _Dom:
    """Éléments du balisage indexés par id, classe et balise : un sélecteur ne teste que les éléments qui portent sa
    partie la plus à droite et dont les ancêtres portent les id, classes et balises de ses autres parties ; chaque
    correspondance (élément, sélecteur, rang) est mémorisée."""

    def __init__(self, nodes):
        self.nodes, self.by_id, self.by_class, self.by_tag, self.memo = nodes, {}, {}, {}, {}
        self.kept = []                           # sélecteurs déjà vus, gardés en vie : leur id() reste unique
        self.above = {}                          # id(élément) -> clés (#id, .classe, balise) de ses ancêtres
        for n in nodes:                          # ordre du document : le parent est vu avant ses enfants
            p = n.parent
            self.above[id(n)] = (self.above[id(p)] | _keys(p)) if p is not None else frozenset()
            if n.id:
                self.by_id.setdefault(n.id, []).append(n)
            for c in n.classes:
                self.by_class.setdefault(c, []).append(n)
            self.by_tag.setdefault(n.tag, []).append(n)

    def candidates(self, parts):
        tag, id_, classes, _attrs = parts[-1][1]
        if id_:
            return self.by_id.get(id_, ())
        if classes:
            return min((self.by_class.get(c, ()) for c in classes), key=len)
        if tag:
            return self.by_tag.get(tag, ())
        return self.nodes

    def matches(self, node, parts, k=None):
        k = len(parts) - 1 if k is None else k
        key = (id(node), id(parts), k)
        if key not in self.memo:
            comb, c = parts[k]
            ok = _compound_ok(node, c)
            if ok and k > 0:
                p = node.parent
                if comb == ">":
                    ok = p is not None and self.matches(p, parts, k - 1)
                else:
                    ok = False
                    while p is not None and not ok:
                        ok, p = self.matches(p, parts, k - 1), p.parent
            self.memo[key] = ok
        return self.memo[key]

    def select(self, parts):
        self.kept.append(parts)
        need = frozenset().union(*(_keys_of(c) for _comb, c in parts[:-1]))
        return [n for n in self.candidates(parts) if need <= self.above[id(n)] and self.matches(n, parts)]

    def by_node(self, entries):
        """{id(élément): [entrées dont le sélecteur le vise]}, dans l'ordre des entrées."""
        out = {}
        for e in entries:
            for n in self.select(e[2]):
                out.setdefault(id(n), []).append(e)
        return out


def _inline(node, decl):
    """Dernière valeur de `decl` dans l'attribut style="" d'un élément ; None s'il n'y en a pas."""
    found = decl.findall(node.attrs.get("style", ""))
    return found[-1] if found else None


def _html_selector(sel):
    """Sélecteur d'un texte, sans état (:hover…) ni pseudo-élément, analysé ; None s'il reste une forme non prise en
    charge."""
    return _parse_selector(_norm_selector(_STATE.sub("", _PSEUDO_EL.sub("", sel))))


def _decl_rules(rules, defined, decl, mode="base"):
    """Déclarations `decl` applicables à un élément du balisage : [(spécificité, ordre, sélecteur analysé, valeur,
    incertain)]. `mode` : "base" (élément au repos : ni état :hover…, ni pseudo-élément), "state" (états compris,
    comptés dans la spécificité), "pseudo" (seulement ::before / ::after, rapportés à leur élément). Une forme non
    prise en charge (attribut, :not()…) dont le reste vise l'élément rend la valeur incertaine (un fond `none`
    incertain ne change rien et ne compte pas)."""
    out = []
    for i, (_rel, _text, _start, body, sels) in enumerate(rules):
        found = decl.findall(body)
        if not found:
            continue
        for s in sels:
            states, pseudo_el = len(_STATE.findall(s)), _PSEUDO_EL.search(s) is not None
            if (mode == "pseudo") != pseudo_el or (mode == "base" and states):
                continue
            plain = _norm_selector(_STATE.sub("", _PSEUDO_EL.sub("", s)))
            parts = _parse_selector(plain)
            unsure = parts is None
            if unsure:
                if decl is _BG_DECL and _bg_kind(found[-1], defined)[0] == "none":
                    continue
                parts = _parse_selector(_norm_selector(re.sub(r"\[[^\]]*\]", "", _PSEUDO.sub("", plain))))
                if parts is None:
                    continue
            a, b, c = _specificity(parts)
            out.append(((a, b + states, c), i, parts, found[-1], unsure))
    return out


def _side_light(rgb):
    """Couleur claire : plus de contraste avec le noir qu'avec le blanc."""
    h = to_hex(rgb)
    return contrast(h, "#000000") > contrast(h, "#ffffff")


def pair_report(root, defined):
    """Contraste texte/fond du code, fond résolu par la cascade (sans DOM : seuls les sélecteurs écrits comptent).

    Fond d'une règle qui pose `color` : son propre fond, sinon une autre règle au même sélecteur (puis sans
    pseudo-classe), sinon un ancêtre écrit dans le sélecteur. Si aucun de ces niveaux ne pose de fond opaque, le
    balisage HTML tranche : chaque élément visé par le sélecteur est mesuré sur le fond de ses ancêtres (le pire
    est retenu, avec sa ligne HTML). Sans élément trouvé : la page (body, html, :root, main), sinon blanc si aucun
    `color-scheme: dark` ; mais un texte du même côté que la page (clair sur clair, sombre sur sombre) reste non
    vérifié. Fond ou texte semi-transparent : composé sur le niveau suivant.
    -> {"measured", "unresolved" (texte sans fond trouvé), "presumed" (aucun fond déclaré, blanc supposé),
    "findings"}."""
    rules, dark = _css_rules(root)
    by_sel = {}
    for i, (_rel, _text, _start, body, sels) in enumerate(rules):
        bgs = _BG_DECL.findall(body)
        if bgs:
            for s in sels:
                by_sel.setdefault(s, []).append((i, bgs[-1]))

    def last_bg(sel, skip=None):
        found = [v for i, v in by_sel.get(sel, []) if i != skip]
        return found[-1] if found else None

    nodes, rank = _html_tree(root)

    def after(j, k):
        """La règle j vient-elle après la règle k dans la cascade ? None si l'ordre de leurs fichiers est inconnu."""
        fj, fk = rules[j][0], rules[k][0]
        if fj == fk:
            return j > k
        if fj in rank and fk in rank:
            return rank[fj] > rank[fk]
        return None

    def cascade(r):
        """Clé de cascade : spécificité, puis rang de chargement du fichier (inconnu : avant), puis position."""
        return (r[0], rank.get(rules[r[1]][0], -1), r[1])

    def winner(hits, same):
        """Valeur qui gagne parmi les règles qui visent un élément ; "?" si une règle incertaine s'en mêle, ou si deux
        valeurs différentes à égalité de spécificité viennent de fichiers dont l'ordre n'est pas connu."""
        if not hits:
            return None
        if any(r[4] for r in hits):
            return "?"
        best = max(hits, key=cascade)
        for r in hits:
            if r is not best and r[0] == best[0] and after(best[1], r[1]) is None and not same(r[3], best[3]):
                return "?"
        return best[3]

    dom = _Dom(nodes)
    if nodes:
        bg_at = dom.by_node(_decl_rules(rules, defined, _BG_DECL))
        fg_at = dom.by_node(_decl_rules(rules, defined, _FG_DECL, "state"))
        pos_at = dom.by_node(_decl_rules(rules, defined, _POS_DECL))
        geo_at = dom.by_node(_decl_rules(rules, defined, _GEO_DECL))
        cover_at = dom.by_node([r for r in _decl_rules(rules, defined, _BG_DECL, "pseudo")
                                if _bg_kind(r[3], defined)[0] != "none" and _covering(rules[r[1]][3])
                                and any(p.lower() in _OVERLAY_POS for p in _POS_DECL.findall(rules[r[1]][3]))])
    else:
        bg_at = fg_at = pos_at = geo_at = cover_at = {}
    same_bg = lambda a, b: _resolve_value(a, defined).lower() == _resolve_value(b, defined).lower()  # noqa: E731
    same_pos = lambda a, b: a.strip().lower() == b.strip().lower()  # noqa: E731
    pos_of, cover_of, node_bg = {}, {}, {}

    def positioned(node):
        """Calque qui couvre son parent : position absolute ou fixed, étendu sur toute sa boîte (style="" compris).
        None : la position dépend d'un ordre de fichiers inconnu."""
        key = id(node)
        if key not in pos_of:
            inline = _inline(node, _POS_DECL)
            pos = inline if inline is not None else winner(pos_at.get(key, []), same_pos)
            if pos == "?":
                pos_of[key] = None
            else:
                geo = ";".join(rules[r[1]][3] for r in geo_at.get(key, [])) + ";" + node.attrs.get("style", "")
                pos_of[key] = pos is not None and pos.strip().lower() in _OVERLAY_POS and _covering(geo)
        return pos_of[key]

    def covered(node, skip):
        """Un calque posé par-dessus le fond de `node` (ou peut-être posé) : enfant positionné (absolute, fixed) qui
        est un média ou a un fond, ou ::before / ::after positionné avec un fond (photo de héros, voile…)."""
        key = (id(node), id(skip))
        if key not in cover_of:
            cover_of[key] = id(node) in cover_at or any(
                c is not skip and positioned(c) is not False and (c.tag in _MEDIA or html_bg(c) is not None)
                for c in node.children)
        return cover_of[key]

    def html_bg(node):
        """Fond posé sur un élément : style="" d'abord, sinon la règle qui gagne la cascade ; "?" : incertain."""
        key = id(node)
        if key not in node_bg:
            inline = _inline(node, _BG_DECL)
            if inline is not None:
                node_bg[key] = "?" if _bg_kind(inline, defined)[0] == "unresolved" else inline
            else:
                node_bg[key] = winner(bg_at.get(key, []), same_bg)
        return node_bg[key]

    def from_html(node, element):
        """Niveaux de fond d'un élément du balisage, de lui-même à la racine ; None si un niveau est incertain."""
        levels, page, n, below = [], False, node, None
        while n is not None:
            v = element if n is node and element is not None and _inline(n, _BG_DECL) is None else html_bg(n)
            if v == "?" or covered(n, below):
                return None                     # fond incertain ou recouvert d'un calque : non mesurable
            if v is not None:
                levels.append(v)
                if opaque_or_unknown(v):
                    return levels
            page = page or n.tag in ("html", "body")
            n, below = n.parent, n
        if not page:                            # fragment sans <body> : la page reste derrière
            levels += [v for v in (last_bg(s) for s in _PAGE_SELECTORS) if v is not None]
        return levels

    def opaque_or_unknown(value):
        kind, c = _bg_kind(value, defined)
        return kind == "unresolved" or (kind == "color" and c[3] >= 1)

    out, measured, unresolved, presumed = [], 0, 0, 0
    for i, (rel, text, start, body, sels) in enumerate(rules):
        fg = _FG_DECL.search(body)
        if not fg:
            continue
        own = _BG_DECL.findall(body)
        for sel in sels:
            if _DISABLED.search(sel):
                continue
            raw = _resolve_value(fg.group(1), defined)
            if raw.lower() in _NOT_TEXT_COLOR:
                continue
            text_c = parse_color(raw) if raw else None
            if text_c is None:                 # couleur illisible ($scss, variable absente) : pas mesurée
                unresolved += 1
                continue
            if text_c[3] <= 0:
                continue
            bare = _norm_selector(_PSEUDO.sub("", sel)) or sel
            need = 3.0 if _is_large(body) else 4.5
            # Un seul niveau pour l'élément lui-même : la règle qui gagne remplace les autres fonds (pas d'empilement).
            element = next((v for v in (own[-1] if own else None, last_bg(sel, i),
                                        last_bg(bare, i) if bare != sel else None) if v is not None), None)
            near = [element] + [last_bg(a) for a in _ancestors(bare)]
            candidates = []                    # [(fond, blanc supposé, élément HTML ou None)]
            if any(v is not None and opaque_or_unknown(v) for v in near) or sel in _PAGE_SELECTORS:
                levels = [v for v in near + [last_bg(s, i) for s in _PAGE_SELECTORS] if v is not None]
                candidates.append(_background(levels, defined, dark) + (None,))
            else:
                # Le sélecteur ne dit pas sur quoi le texte est posé : le balisage tranche.
                parts = _html_selector(sel) if nodes else None
                targets = dom.select(parts) if parts else []
                spec = _specificity(parts) if parts else (0, 0, 0)
                spec = (spec[0], spec[1] + len(_STATE.findall(sel)), spec[2])
                shown = False
                for node in targets:
                    if "disabled" in node.attrs or node.attrs.get("aria-disabled") == "true":
                        continue                # élément désactivé : exempté, comme `:disabled`
                    # Une autre règle qui pose `color` sur cet élément peut l'emporter : plus spécifique, ou aussi
                    # spécifique et plus loin dans la cascade (même fichier, ou fichier chargé après). Si l'ordre
                    # des deux fichiers n'est pas connu, la couleur affichée est incertaine.
                    if _inline(node, _FG_DECL) is not None:
                        continue                # style="color:…" remplace toute règle de feuille
                    over, tie = False, False
                    for r in fg_at.get(id(node), []):
                        if r[1] == i or (r[0][1] != _specificity(r[2])[1] and not _STATE.search(sel)):
                            continue
                        if r[0] < spec:
                            continue
                        later = True if r[0] > spec else after(r[1], i)
                        if later:
                            over, tie = over or not r[4], tie or r[4]
                        elif later is None:
                            tie = True
                    if over:
                        continue
                    shown = True
                    if tie:
                        candidates.append((None, False, node))
                        continue
                    levels = from_html(node, element)
                    candidates.append((_background(levels, defined, dark) if levels is not None else (None, False))
                                      + (node,))
                if targets and not shown:
                    continue                    # couleur remplacée sur chaque élément trouvé : elle ne s'affiche pas
                if not targets:
                    levels = [v for v in near + [last_bg(s, i) for s in _PAGE_SELECTORS] if v is not None]
                    bg, assumed = _background(levels, defined, dark)
                    # Texte et page du même côté (clair sur clair, sombre sur sombre) : le texte est sans doute posé
                    # sur un conteneur que l'on n'a pas trouvé. La page seule ne tranche pas.
                    if bg is not None and _side_light(text_c[:3]) == _side_light(bg):
                        bg = None
                    candidates.append((bg, assumed, None))
            worst, unknown = None, False
            for bg, assumed, node in candidates:
                if bg is None:
                    unknown = True
                    continue
                fg_rgb = text_c[:3] if text_c[3] >= 1 else composite(text_c, bg)
                a, b = to_hex(fg_rgb), to_hex(bg)
                ratio = contrast(a, b)
                if worst is None or ratio < worst[0]:
                    worst = (ratio, a, b, assumed, node)
            if worst is None or (unknown and worst[0] >= need):
                unresolved += 1                 # un élément au moins sans fond mesurable : jamais ✅ par défaut
                continue
            ratio, a, b, assumed, node = worst
            measured += 1
            presumed += assumed
            if ratio < need:
                where = " (élément : %s:%d)" % (node.rel, node.line) if node is not None else ""
                note = " " + PRESUMED_NOTE if assumed else ""
                out.append(Finding("G01-CONTRAST", BLOCK, "a11y",
                                   "Contraste %.2f:1 < %s:1 entre le texte %s et le fond %s.%s%s"
                                   % (ratio, need, a, b, where, note),
                                   "%s:%d" % (rel, _line_of(text, start + fg.start())), _KOSMOS))
    return {"measured": measured, "unresolved": unresolved, "presumed": presumed, "findings": out}


def _pair_findings(root, defined):
    return pair_report(root, defined)["findings"]


def measured_pairs(root, defined):
    """Nombre de paires texte/fond mesurées dans le code (0 : contraste du code non vérifié)."""
    return pair_report(root, defined)["measured"]


def _token_findings(tokens):
    """Rôles de tokens sous leur seuil ; None si le jeu de tokens n'a pas de $extensions.kosmos."""
    from design_dtcg import contrast_matrix
    try:
        rows = contrast_matrix(tokens)
    except (ValueError, KeyError):
        return None
    out = []
    for r in rows:
        if r["ok"]:
            continue
        field = r["text"] in ("border.field", "focus.ring")
        out.append(Finding("G02-FIELD" if field else "G01-CONTRAST", BLOCK, "a11y",
                           "%s sur %s : %.2f:1 (minimum %s:1)." % (r["text"], r["surface"], r["ratio"],
                                                                  "3" if field else "4,5"), "", _KOSMOS))
    return out


def _interactive(text, ext):
    return ext in WEB_EXT and re.search(
        r"<(?:button|select|textarea)\b|<input\b|<a\s[^>]*\bhref\b|\bonclick\s*=|role\s*=\s*[\"']button",
        text, re.I) is not None


def _small_findings(root, defined):
    """Texte < 12 px : variables résolues ; `em` ignoré (taille relative au parent, non mesurable)."""
    out, seen = [], set()
    decl = re.compile(r"(?<![\w-])font-?size\s*:\s*([^;}\n]+)", re.I)
    for rel, _ext, text in _files(root):
        clean = _blank_comments(text)
        for m in decl.finditer(clean):
            value = expand_vars(m.group(1), defined)
            if value is None:
                continue
            for lm in _LEN.finditer(value):
                if lm.group(2) in (None, "em"):
                    continue
                px = _to_px(lm.group(1), lm.group(2))
                if px <= 0 or px >= 12:
                    continue
                if px == 11 and _tracked_caps(clean, m):
                    continue
                where = "%s:%d" % (rel, _line_of(text, m.start()))
                if where not in seen:
                    seen.add(where)
                    out.append(Finding("G09-SMALL", WARN, "a11y",
                                       "Texte de %g px : plancher à 12 px (11 px seulement en capitales espacées)."
                                       % px, where, _KOSMOS))
    return out


def _tracked_caps(clean, m):
    """Le bloc qui contient cette déclaration met-il en capitales avec un tracking >= 0,06em ?"""
    a = clean.rfind("{", 0, m.start())
    b = clean.find("}", m.end())
    body = clean[a + 1:b if b >= 0 else len(clean)] if a >= 0 else ""
    ls = re.search(r"letter-spacing\s*:\s*" + _NUMB + r"(em|px|rem)", body)
    if not ls or not re.search(r"text-transform\s*:\s*uppercase", body):
        return False
    return float(ls.group(1)) >= 0.06 if ls.group(2) == "em" else _to_px(ls.group(1), ls.group(2)) / 11 >= 0.06


def _undefined_findings(scan, root):
    """Variable utilisée sans définition : bloquante seulement si au moins un usage n'a pas de repli."""
    out = []
    for name in scan.get("undefined_vars", []):
        rx = re.compile(r"var\(\s*" + re.escape(name) + r"\s*\)")
        for rel, _ext, text in _files(root):
            m = rx.search(_blank_comments(text))
            if m:
                out.append(Finding("G05-UNDEFINED", BLOCK, "systeme",
                                   "Variable %s utilisée sans définition ni valeur de repli." % name,
                                   "%s:%d" % (rel, _line_of(text, m.start())), _KOSMOS))
                break
    return out


_OUTLINE_STYLE = re.compile(r"(?<![\w-])(?:solid|dashed|dotted|double|groove|ridge|inset|outset|auto)(?![\w-])", re.I)


def _focus_outline_findings(files, defined):
    """`outline: var(--x)` dans un bloc :focus-visible alors que --x vaut une ombre (ou n'a pas de style de trait) :
    la déclaration est invalide au calcul, l'outline tombe à `none` et le focus disparaît."""
    out = []
    for rel, _ext, text in files:
        clean = _blank_comments(text)
        for selector, start, body in _blocks(clean):
            if not _FOCUS_VISIBLE.search(selector):
                continue
            # seulement `outline: var(--x)` seul : avec un style écrit à côté (`var(--w) solid`), la valeur est valide
            for d in re.finditer(r"(?<![\w-])outline\s*:\s*var\(\s*(--[\w-]+)\s*(?:,[^;}]*)?\)"
                                 r"\s*(?:!important\s*)?(?=[;}]|$)", body):
                value = resolve_var(d.group(1), defined)
                if value is None or _OUTLINE_STYLE.search(value):
                    continue
                kind = "une ombre (box-shadow)" if "," in value or len(_layer_lengths(value)) >= 3 else \
                    "une valeur sans style de trait"
                out.append(Finding("G03-FOCUS", BLOCK, "a11y",
                                   "Focus invisible : outline: var(%s) alors que %s vaut %s ; l'outline tombe à none. "
                                   "Écrire box-shadow: var(%s) (avec outline: 2px solid transparent)."
                                   % (d.group(1), d.group(1), kind, d.group(1)),
                                   "%s:%d" % (rel, _line_of(text, start + d.start())), _KOSMOS))
    return out


_TIME = re.compile(r"^" + _NUMB + r"(ms|s)$", re.I)
_INLINE_STYLE = re.compile(r"(?<![\w-])style\s*=\s*(\"[^\"]*\"|'[^']*')", re.I)
_QUOTES = "\"'`"


def _slot_duration(segment, defined):
    """Durée d'un segment de `transition`/`animation` : le premier jeton temporel, variables résolues.
    -> ms ; "unresolved" si une variable illisible tient une place qui pourrait être la durée (avant tout jeton
    temporel) ; None si le segment n'a pas de durée. Une variable illisible après la durée (courbe, délai) ne compte
    pas."""
    for word in _split_top(segment.strip().strip(_QUOTES), " "):
        word = word.strip().strip(_QUOTES)
        if _TIME.match(word):
            return duration_ms(word, {})
        if word.lower().startswith("var("):
            value = expand_vars(word, defined)
            if value is None:
                return "unresolved"
            times = [w for w in value.split() if _TIME.match(w)]
            if times:
                return duration_ms(times[0], {})
    return None


def _motion_zones(root):
    """Zones où chercher les déclarations de mouvement : (rel, texte, début de la zone, zone, sélecteur, corps).
    Règles CSS et blocs <style> avec leur sélecteur ; fichiers JS/TS (CSS-in-JS, styles en ligne) et attributs
    `style="…"` du balisage sans sélecteur (aucune exemption par sélecteur)."""
    for rel, text, start, body, sels in _css_rules(root)[0]:
        yield rel, text, start, body, ", ".join(sels), body
    for rel, ext, text in _files(root):
        if ext in JS_EXT:
            yield rel, text, 0, _rule_text(text, ext), "", ""
        elif ext in _MARKUP_STYLE:
            for m in _INLINE_STYLE.finditer(_rule_text(text, ext)):
                yield rel, text, m.start(1), m.group(1), "", ""


def motion_var_report(root, defined):
    """Durées passées par des variables (`transition: opacity var(--dur) ease`) -> {"findings" : MOTION-LONG, un
    seul par ligne ; "unresolved" : déclarations dont une variable illisible tient la place de la durée}. Les durées
    écrites en dur restent à la règle regex : une déclaration déjà trop longue en dur n'est pas reprise ici."""
    out, seen, unresolved = [], set(), 0
    rx = re.compile(r"(?<![\w-])" + _MOTION_DECL, re.I)
    for rel, text, start, zone, selector, body in _motion_zones(root):
        for d in rx.finditer(zone):
            decl = d.group(0)
            raw = decl.split(":", 1)[1]
            if "var(" not in raw or _too_long(raw) or _motion_exempt(decl, selector, body):
                continue
            slots = [_slot_duration(seg, defined) for seg in _split_top(raw)]
            if not any(s not in (None, "unresolved") and s > 500 for s in slots):
                unresolved += "unresolved" in slots
                continue
            where = "%s:%d" % (rel, _line_of(text, start + d.start()))
            if where not in seen:
                seen.add(where)
                out.append(Finding("MOTION-LONG", WARN, "motion",
                                   "Durée > 500 ms (via une variable) pour une interface : viser 100 à 300 ms "
                                   "(hors modal, drawer, toast).", where, _EMIL))
    return {"findings": out, "unresolved": unresolved}


_EYEBROW = re.compile(r"eyebrow|kicker|overline|tagline|badge-top", re.I)
_EYEBROW_EXT = {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".astro"}
MAX_EYEBROWS = 3


def _eyebrow_findings(files):
    """Sur-titres en série : plus de 3 éléments d'un même fichier de balisage dont la classe nomme un sur-titre
    (eyebrow, kicker, overline, tagline, badge-top). Un constat par fichier. Les sur-titres stylés seulement en CSS
    (capitales espacées placées avant un titre) ne sont pas comptés : non vérifié."""
    out = []
    for rel, ext, raw in files:
        if ext not in _EYEBROW_EXT:
            continue
        text = _rule_text(raw, ext)
        hits = []
        for tag in re.finditer(r"<[A-Za-z][\w.-]*\b" + _TAG + ">", text):
            cls = " ".join(v for v in (_attr(tag.group(0), "class"), _attr(tag.group(0), "className")) if v)
            if _EYEBROW.search(cls):
                hits.append(tag.start())
        if len(hits) > MAX_EYEBROWS:
            out.append(Finding("SLOP-EYEBROWS", WARN, "slop",
                               "%d sur-titres (eyebrow, kicker…) dans un même fichier : au plus %d, sinon le procédé "
                               "devient un tic." % (len(hits), MAX_EYEBROWS),
                               "%s:%d" % (rel, _line_of(text, hits[0])), _SLOP))
    return out


# --- contrôles natifs : listes déroulantes (<select>) et curseurs (type="range") ------------------------------
# Quatre causes de « styles qui ne s'appliquent pas » (references/design-craft.md § 3.1) : liste de sélecteurs qui
# mêle deux moteurs (la règle entière est jetée), pseudo-éléments ::-webkit-slider-* sans appearance: none,
# <select> et curseur laissés au style du système, page sombre sans color-scheme: dark.

_VENDOR_EL = re.compile(r"::-(webkit|moz|ms)-[\w-]+", re.I)
_PICKER = re.compile(r"::picker\(\s*select\s*\)", re.I)
_APPEARANCE = re.compile(r"(?<![\w-])(?:-webkit-|-moz-)?appearance\s*:\s*([\w-]+)", re.I)
_APPEARANCE_NONE = re.compile(r"(?<![\w-])(?:-webkit-)?appearance\s*:\s*none(?![\w-])", re.I)
_WEBKIT_RANGE = re.compile(r"::-webkit-slider-(?:thumb|runnable-track)(?![\w-])", re.I)
_THUMB = re.compile(r"::-(?:webkit-slider|moz-range)-thumb(?![\w-])", re.I)
_ACCENT = re.compile(r"(?<![\w-])accent-color\s*:\s*(?!auto\b)[^;}\s]", re.I)
_NOT_RANGE_ACCENT = re.compile(r"checkbox|radio|progress", re.I)
# `select` en sélecteur de type : pas `.select`, `#select`, `[select]` ni `x-select` (attributs retirés avant).
_SELECT_SEL = re.compile(r"(?:^|[\s>+~(,])select(?![\w-])", re.I)
_RANGE_TYPE = re.compile(r"\[\s*type\s*=\s*[\"']?range[\"']?\s*(?:[is]\s*)?\]", re.I)
_RANGE_EL = re.compile(r"::-(?:webkit-slider|moz-range)-[\w-]+", re.I)
# color-scheme sombre seulement : `light dark` suit le système et laisse la liste claire sur un système clair.
_DARK_ONLY = re.compile(r"(?<![\w-])color-scheme\s*:\s*(?:only\s+)?dark\s*(?:!important\s*)?(?=[;}\"']|$)"
                        r"|name\s*=\s*[\"']color-scheme[\"'][^>]*content\s*=\s*[\"'](?:only\s+)?dark[\"']"
                        r"|content\s*=\s*[\"'](?:only\s+)?dark[\"'][^>]*name\s*=\s*[\"']color-scheme[\"']", re.I | re.M)
_QUOTED = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'")
_OPTION_SEL = re.compile(r"(?<![\w-])option(?![\w-])", re.I)
_SELECT_TAG = re.compile(r"<select\b" + _TAG + ">", re.I)
_INPUT_TAG = re.compile(r"<input\b" + _TAG + ">", re.I)
_FORM_MARKUP = WEB_EXT | {".rs"}


def _nested_rules(text):
    """Règles `sélecteurs { déclarations }` les plus internes, at-rules comprises (@supports, @media, CSS
    imbriqué) -> [(sélecteur, début du corps, corps, préludes des blocs englobants)]."""
    out, stack, prev = [], [], 0
    scan = _QUOTED.sub(lambda q: re.sub(r"[^\n]", " ", q.group(0)), text)   # accolades des chaînes ignorées
    for m in re.finditer(r"[{}]", scan):
        if m.group(0) == "{":
            prelude = text[prev:m.start()]
            prelude = prelude[prelude.rfind(";") + 1:].strip()
            if stack:
                stack[-1][2] = True
            stack.append([prelude, m.end(), False])
        elif stack:
            prelude, start, has_child = stack.pop()
            if not has_child and prelude and not prelude.startswith("@"):
                out.append((prelude, start, text[start:m.start()], [s[0] for s in stack]))
        prev = m.end()
    return out


def _rs_files(root):
    """Fichiers Rust qui contiennent une macro view! (Leptos) : leur balisage compte comme une page."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.lower().endswith(".rs") and not _is_skipped_file(name):
                path = Path(dirpath) / name
                text = _read(path)
                if text and "view!" in text:
                    yield path.relative_to(root).as_posix(), ".rs", text


def _tag_type(tag):
    return (_attr(tag, "type") or "").strip("\"'{} ").lower()


def _class_rx(tags):
    """Une seule expression pour les classes portées par ces balises (`.a`, `.b`…), ou None."""
    classes = sorted({c for _r, _x, _p, t in tags for c in (_attr(t, "class") or _attr(t, "className") or "")
                      .strip("\"'{} ").split() if re.fullmatch(r"[\w-]+", c)})
    return re.compile(r"\.(?:%s)(?![\w-])" % "|".join(map(re.escape, classes))) if classes else None


def form_report(root, defined=None):
    """Listes déroulantes et curseurs : constats FORM-* et ce qui a été lu (pour « non vérifié »).
    -> {"findings", "selects", "ranges", "page" ("dark", "light" ou None si le fond de page n'est pas mesuré),
    "styles" (nombre de règles CSS lues)}."""
    root = Path(root)
    defined = defined or {}
    rules, dark_declared = [], False
    files = list(_files(root))
    for rel, ext, text in files:
        if ext in _MARKUP_STYLE or ext in _CSS_EXT:
            dark_declared = dark_declared or _DARK_ONLY.search(_blank_comments(text)) is not None
        if ext not in _CSS_EXT:
            continue
        for prelude, start, body, outer in _nested_rules(_style_only(_blank_comments(text), ext)):
            sels = [s.strip() for s in _split_top(prelude) if s.strip()]
            rules.append((rel, text, start, body, sels, outer))
    out = []

    def where(rel, text, pos):
        return "%s:%d" % (rel, _line_of(text, pos))

    # 1. Liste de sélecteurs qui mêle deux moteurs : un sélecteur inconnu invalide toute la règle.
    for rel, text, start, body, sels, outer in rules:
        vendors = {v.lower() for s in sels for v in _VENDOR_EL.findall(s)}
        if len(vendors) > 1:
            out.append(Finding("FORM-VENDOR-MIX", BLOCK, "systeme",
                               "Règle ignorée par tous les navigateurs : séparer les sélecteurs (%s mêlés dans une "
                               "même liste ; chaque navigateur rejette la règle entière à cause du sélecteur qu'il ne "
                               "connaît pas)." % ", ".join("::-%s-…" % v for v in sorted(vendors)),
                               where(rel, text, start), _KOSMOS))
            continue
        picker = [s for s in sels if _PICKER.search(s)]
        guarded = any(o.lower().startswith("@supports") and "base-select" in o.lower()
                      and not re.search(r"(?<![\w-])not(?![\w-])", o, re.I) for o in outer)
        others = [d for d in re.findall(r"(?<![\w-])([\w-]+)\s*:", body) if d.lower() not in
                  ("appearance", "-webkit-appearance")]
        if picker and len(picker) < len(sels) and not guarded and others:
            out.append(Finding("FORM-VENDOR-MIX", BLOCK, "systeme",
                               "Règle ignorée par les navigateurs qui ne connaissent pas ::picker(select) : séparer "
                               "les sélecteurs, ou placer la règle dans @supports (appearance: base-select).",
                               where(rel, text, start), _KOSMOS))

    # Balisage : <select> et curseurs (HTML, JSX, Vue, Svelte, Astro, macro view! de Leptos).
    selects, ranges = [], []
    for rel, ext, raw in files + list(_rs_files(root)):
        if ext not in _FORM_MARKUP:
            continue
        text = _rule_text(raw, ext) if ext != ".rs" else raw
        if ext == ".rs":
            first = text.find("view!")
            text = re.sub(r"[^\n]", " ", text[:first]) + text[first:]
        for m in _SELECT_TAG.finditer(text):
            selects.append((rel, raw, m.start(), m.group(0)))
        for m in _INPUT_TAG.finditer(text):
            if _tag_type(m.group(0)) == "range":
                ranges.append((rel, raw, m.start(), m.group(0)))

    def tag_has(tags, rx):
        return any(rx.search(" ".join(v for v in (_attr(t, "class"), _attr(t, "className"), _attr(t, "style"))
                                      if v)) for _r, _x, _p, t in tags)

    # 2. Bouton ou rail WebKit stylé sans appearance: none (Chrome, Edge, Safari gardent le rendu natif).
    webkit = [(rel, text, start, body, sels) for rel, text, start, body, sels, _o in rules
              if any(_WEBKIT_RANGE.search(s) for s in sels) and ":" in body]
    range_cls = _class_rx(ranges)

    def range_target(s):
        """Sélecteur qui vise un curseur : type=range, pseudo-élément de curseur, classe portée par un curseur du
        balisage, `input` ou `*` nus."""
        s = s.strip()
        return (_RANGE_TYPE.search(s) is not None or _RANGE_EL.search(s) is not None
                or (range_cls is not None and range_cls.search(s) is not None)
                or re.fullmatch(r"input|\*", s, re.I) is not None)
    if webkit:
        bases = {_WEBKIT_RANGE.sub("", s).strip() for _r, _t, _s, _b, sels in webkit for s in sels}
        bases.discard("")
        ok = any(_APPEARANCE_NONE.search(body) and any(range_target(s) or s.strip() in bases for s in sels)
                 for _rel, _t, _s, body, sels, _o in rules) or tag_has(ranges, re.compile(r"appearance-none|"
                                                                                           r"appearance\s*:\s*none"))
        if not ok:
            rel, text, start, _b, _s = webkit[0]
            out.append(Finding("FORM-RANGE-APPEARANCE", WARN, "systeme",
                               "Curseur : le style du bouton ou du rail (::-webkit-slider-…) est ignoré par Chrome, "
                               "Edge et Safari sans appearance: none (et -webkit-appearance: none) sur le curseur et "
                               "sur ::-webkit-slider-thumb.", where(rel, text, start), _KOSMOS))

    # 3. <select> laissé au style du système.
    if selects:
        select_cls = _class_rx(selects)

        def select_target(s):
            s = re.sub(r"\[[^\]]*\]", "", _PICKER.sub("", s))
            return _SELECT_SEL.search(s) is not None or (select_cls is not None and select_cls.search(s) is not None)
        styled = any((_APPEARANCE.search(body) and any(select_target(s) for s in sels))
                     or (any(_OPTION_SEL.search(s) for s in sels) and ":" in body)
                     for _rel, _t, _s, body, sels, _o in rules) or tag_has(selects, re.compile(
                         r"appearance-none|appearance\s*:"))
        if not styled:
            rel, raw, pos, _tag = selects[0]
            out.append(Finding("FORM-SELECT-NATIVE", WARN, "systeme",
                               "Liste déroulante <select> laissée au style du système : aucune règle ne pose "
                               "appearance sur select ni ne colore option ; la liste ouverte garde les couleurs et "
                               "la police du système.", where(rel, raw, pos), _KOSMOS))

    # 4. Curseur sans accent-color ni bouton stylé.
    if ranges:
        # accent-color est hérité : il compte sauf sur une règle qui ne vise que cases, boutons radio ou progress.
        styled = any(any(_THUMB.search(s) for s in sels) and ":" in body
                     or (_ACCENT.search(body) and not all(_NOT_RANGE_ACCENT.search(s) for s in sels))
                     for _rel, _t, _s, body, sels, _o in rules) or tag_has(ranges, re.compile(
                         r"(?<![\w-])accent-[\w\[]|accent-color\s*:"))
        if not styled:
            rel, raw, pos, _tag = ranges[0]
            out.append(Finding("FORM-RANGE-NATIVE", WARN, "systeme",
                               "Curseur (type=\"range\") sans style : ni accent-color ni bouton stylé "
                               "(::-webkit-slider-thumb, ::-moz-range-thumb) ; il garde la couleur du système.",
                               where(rel, raw, pos), _KOSMOS))

    # 5. Page sombre sans color-scheme: dark. Fond de page mesuré seulement hors at-rule ; sinon non vérifié.
    page, page_bg = None, None
    for _rel, _t, _s, body, sels, outer in rules:
        if outer:
            continue
        bgs = _BG_DECL.findall(body)
        if bgs and any(_norm_selector(s) in _PAGE_SELECTORS for s in sels):
            page_bg = bgs[-1]
    if page_bg is not None:
        kind, c = _bg_kind(page_bg, defined)
        if kind == "color" and c[3] >= 1:
            page = "light" if _side_light(c[:3]) else "dark"
    if selects and page == "dark" and not dark_declared:
        rel, raw, pos, _tag = selects[0]
        out.append(Finding("FORM-COLOR-SCHEME", WARN, "a11y",
                           "Page sombre avec une liste déroulante, sans color-scheme: dark : la liste ouverte, les "
                           "barres de défilement et les champs natifs restent clairs. Ajouter :root { color-scheme: "
                           "dark; }.", where(rel, raw, pos), _KOSMOS))
    return {"findings": out, "selects": len(selects), "ranges": len(ranges), "page": page,
            "dark_declared": dark_declared, "webkit": len(webkit), "styles": len(rules)}


def check_computed(scan, tokens=None, root=None, forms=None):
    """Garde-fous issus du scan. `root` (facultatif) active les contrôles qui relisent le texte :
    paires color/background, focus, variables sans repli, 11 px en capitales, mouvement réduit.
    Avec `root`, les paires en dur sont mesurées même avec des tokens. Sans `root`, G01 (paires), G03, G05, G07 et l'exemption des 11 px en capitales sont ignorés."""
    out = []
    from_tokens = _token_findings(tokens) if tokens else None
    if from_tokens is not None:
        out += from_tokens
    if root is not None:
        # Les paires color/background écrites en dur sont mesurées même quand le projet a des tokens : la matrice
        # ne voit que les rôles, pas le code. Une même paire n'est signalée qu'une fois (première occurrence).
        seen = set()
        for f in _pair_findings(root, scan.get("vars_defined", {})):
            key = re.search(r"texte (#[0-9a-f]{6}) et le fond (#[0-9a-f]{6})", f.message)
            key = key.groups() if key else f.message
            if key not in seen:
                seen.add(key)
                out.append(f)

    if root is not None:
        files = list(_files(root))
        if (any(_interactive(t, e) for _r, e, t in files)
                and not any(_FOCUS_VISIBLE.search(t) for _r, _e, t in files)):
            out.append(Finding("G03-FOCUS", BLOCK, "a11y",
                               "Aucun :focus-visible alors que le projet a des éléments interactifs.", "", _KOSMOS))
        out += _focus_outline_findings(files, scan.get("vars_defined", {}))
        out += motion_var_report(root, scan.get("vars_defined", {}))["findings"]
        out += _undefined_findings(scan, root)
        moving = scan.get("durations_ms") or any(
            re.search(r"@keyframes|(?<![\w-])animation\s*:", t) for _r, _e, t in files)
        if moving and not any("prefers-reduced-motion" in t for _r, _e, t in files):
            out.append(Finding("G07-REDUCED", WARN, "motion",
                               "Transitions ou animations sans bloc prefers-reduced-motion.", "", _KOSMOS))
        out += _small_findings(root, scan.get("vars_defined", {}))
        out += _eyebrow_findings(files)
        out += (forms if forms is not None else form_report(root, scan.get("vars_defined", {})))["findings"]
    else:
        for item in scan.get("font_sizes_px", []):
            if 0 < item["value"] < 12:
                loc = scan.get("locations", {}).get("%gpx" % item["value"], [""])
                out.append(Finding("G09-SMALL", WARN, "a11y",
                                   "Texte de %g px : plancher à 12 px." % item["value"], loc[0], _KOSMOS))

    cov = scan.get("coverage", {}).get("colors", 1.0)
    if cov < 0.8:
        out.append(Finding("G04-HARDCODED", WARN, "systeme",
                           "Couleurs en dur : %d %% seulement passent par des tokens (cible 80 %%)." % round(cov * 100),
                           "", _KOSMOS))
    reasons = []
    for key, label, cap in (("radii_px", "rayons", 7), ("font_sizes_px", "tailles de texte", 10)):
        if len(scan.get(key, [])) > cap:
            reasons.append("%d %s (max %d)" % (len(scan[key]), label, cap))
    weights = [w for w in scan.get("font_weights", []) if isinstance(w["value"], int)]
    if len(weights) > MAX_UI_WEIGHTS:
        reasons.append("%d graisses (max %d, ADN E2)" % (len(weights), MAX_UI_WEIGHTS))
    half = sorted({i["value"] for k in ("font_sizes_px", "spacing_px", "radii_px") for i in scan.get(k, [])
                   if abs(i["value"] * 2 - round(i["value"] * 2)) < 1e-9 and i["value"] != int(i["value"])})
    if half:
        reasons.append("valeurs fractionnaires : %s px" % ", ".join("%g" % v for v in half[:5]))
    if reasons:
        out.append(Finding("G08-SCALE", WARN, "systeme", "Échelle dispersée : " + " ; ".join(reasons) + ".",
                           "", _KOSMOS))
    return out


def check_all(root, tokens_path=None, tokens=None, forms=None):
    """Règles regex + garde-fous calculés, triés ❌ puis ⚠️ (ordre stable). `tokens` : jeu déjà chargé.
    `forms` : un `form_report` déjà calculé (sinon il est calculé ici)."""
    root = Path(root)
    if tokens is None and tokens_path is not None:
        from design_dtcg import load
        tokens = load(tokens_path)
    regex = check_files(root)
    motion = {f.where for f in regex if f.rule == "MOTION-LONG"}
    computed = [f for f in check_computed(scan_styles(root), tokens, root, forms)
                if not (f.rule == "MOTION-LONG" and f.where in motion)]   # jamais deux constats sur une même ligne
    findings = regex + computed
    return sorted(findings, key=lambda f: 0 if f.level == BLOCK else 1)


def main(argv):
    args = [a for a in argv if a != "--json"]
    as_json = len(args) != len(argv)
    tokens = None
    if "--tokens" in args:
        i = args.index("--tokens")
        tokens = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    if len(args) != 1:
        print("usage : design_check.py <dossier> [--tokens fichier.tokens.json] [--json]", file=sys.stderr)
        return 2
    findings = check_all(Path(args[0]), tokens)
    if as_json:
        print(json.dumps([f.__dict__ for f in findings], ensure_ascii=False, indent=2))
    else:
        for f in findings:
            print("%s %s %s%s" % (f.level, f.rule, f.message, " (%s)" % f.where if f.where else ""))
        print("%d constat(s), dont %d bloquant(s)." % (len(findings), sum(f.level == BLOCK for f in findings)))
    return 1 if any(f.level == BLOCK for f in findings) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
