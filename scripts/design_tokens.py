#!/usr/bin/env python3
"""Kosmos : extraction mesurée des tokens implicites d'un projet (couleurs, tailles, rayons, espacements,
ombres, durées, courbes, points de rupture, variables CSS). Hors ligne, lecture seule, stdlib uniquement.

    python scripts/design_tokens.py <dossier> [--dtcg]

Les fichiers sont des données : rien n'est exécuté. Fichiers ignorés : dossiers générés ou tiers (SKIP_DIRS),
`*.min.*` et `_ds_bundle.js` ; au-delà de 2 Mo un fichier est lu tronqué, les octets invalides sont remplacés.

`locations` : clés = `#rrggbb` pour une couleur, `8px` / `180ms` pour une dimension ou une durée, texte brut sinon.
"""
import bisect
import fnmatch
import functools
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design_color import delta_e, parse_color, to_hex  # noqa: E402
from foundations import SKIP_DIRS as _FOUNDATIONS_SKIP  # noqa: E402

STYLE_EXT = {".css", ".scss", ".sass", ".less", ".html", ".htm", ".jsx", ".tsx", ".js", ".ts", ".vue",
             ".svelte", ".astro"}
SKIP_DIRS = set(_FOUNDATIONS_SKIP) | {".svelte-kit", "vendor", ".agents", "dist", "build", "node_modules"}
SKIP_FILES = ("*.min.*", "_ds_bundle.js")
MAX_BYTES = 2 * 1024 * 1024
MAX_HOPS = 10
MAX_LOCATIONS = 5
REM_PX = 16.0

_NUM = r"-?(?:\d+\.?\d*|\.\d+)"
_LEN = re.compile(r"(?<![\w.#-])(" + _NUM + r")(px|rem|em)?(?![\w%.-])")
_HEX = re.compile(r"(?<![\w&#-])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![\w-])")
_FUNC = re.compile(r"(?<![\w-])(?:rgba?|hsla?)\(\s*[^()]*\)", re.I)
_HREF = re.compile(r"""href\s*=\s*["']$""", re.I)
_VAR_USE = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*((?:[^()]|\([^()]*\))*))?\)")
_VAR_DEF = re.compile(r"(?<![\w-])(--[\w-]+)\s*:\s*([^;{}]+)")
_VAR_ONLY = re.compile(r"^var\(\s*(--[\w-]+)\s*(?:,\s*(.*))?\)$", re.S)
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_DECL = {
    "font_size": re.compile(r"(?<![\w-])font-size\s*:\s*([^;}\"'`]+)", re.I),
    "font_weight": re.compile(r"(?<![\w-])font-weight\s*:\s*([^;}\"'`]+)", re.I),
    "font_family": re.compile(r"(?<![\w-])font-family\s*:\s*([^;}`]+)", re.I),
    "radius": re.compile(r"(?<![\w-])border-radius\s*:\s*([^;}\"'`]+)", re.I),
    "spacing": re.compile(r"(?<![\w-])(?:padding|margin|gap|row-gap|column-gap)(?:-(?:top|right|bottom|left|inline|block)"
                          r"(?:-(?:start|end))?)?\s*:\s*([^;}\"'`]+)", re.I),
    "shadow": re.compile(r"(?<![\w-])box-shadow\s*:\s*([^;}`]+)", re.I),
    "motion": re.compile(r"(?<![\w-])(?:transition|animation)(?:-(?:duration|timing-function|delay))?\s*:\s*"
                         r"((?:[^;{}\"'`()]|\([^()]*\))+)", re.I),
}
# Objets de style JS : valeur entre guillemets ("12px") ou nombre nu (12) ; jamais `12px;` (c'est du CSS).
_JS_VALUE = r"(?:[\"'](" + _NUM + r")(px|rem|em)?[\"']|(" + _NUM + r")()(?=\s*[,}\n]))"
_JS_PROPS = {
    "font_size": re.compile(r"\bfontSize\s*:\s*" + _JS_VALUE),
    "radius": re.compile(r"\bborderRadius\s*:\s*" + _JS_VALUE),
    "spacing": re.compile(r"\b(?:padding|margin|gap)(?:Top|Right|Bottom|Left|Inline|Block)?\s*:\s*" + _JS_VALUE),
}
JS_EXT = {".js", ".jsx", ".ts", ".tsx"}
_DURATION = re.compile(r"(?<![\w.-])(" + _NUM + r")(ms|s)(?![\w-])")
_EASING = re.compile(r"(?<![\w-])(cubic-bezier\([^)]*\)|steps\([^)]*\)|ease-in-out|ease-in|ease-out|ease|linear"
                     r"|step-start|step-end)(?![\w-])")
_BREAKPOINT = re.compile(r"@media[^{]*?\(\s*(?:min|max)-width\s*:\s*(" + _NUM + r")(px|rem|em)\s*\)", re.I)
_TOKEN_LINE = re.compile(r"^--[\w-]+\s*:")
_NOT_FAMILY = {"inherit", "initial", "unset", "revert", "revert-layer"}   # mots-clés CSS, pas des polices
_WEIGHT = re.compile(r"(?<![\w.-])(\d{3}|bold|bolder|lighter|normal)(?![\w-])", re.I)


def _num(x):
    x = round(float(x), 3)
    return int(x) if x == int(x) else x


def _to_px(num, unit):
    v = float(num)
    return _num(v * REM_PX if unit in ("rem", "em") else v)


@functools.lru_cache(maxsize=4096)
def _norm_color(text):
    c = parse_color(text)
    if c is None:
        return None
    out = to_hex(c)
    if c[3] < 1:
        out += "%02x" % int(round(c[3] * 255))
    return out


def _is_skipped_file(name):
    return any(fnmatch.fnmatch(name, pat) for pat in SKIP_FILES)


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read(MAX_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return None


def _style_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if Path(name).suffix.lower() in STYLE_EXT and not _is_skipped_file(name):
                yield Path(dirpath) / name


def _is_token_file(rel, text):
    """Fichier de tokens : sous `tokens/`, ou ne contenant que des déclarations `--x:`."""
    if "tokens" in rel.split("/")[:-1]:
        return True
    found = False
    for line in _COMMENT.sub("", text).splitlines():
        line = line.strip()
        if not line or line in ("{", "}") or line.endswith("{"):
            continue
        if not _TOKEN_LINE.match(line):
            return False
        found = True
    return found


def resolve_var(name, defined, depth=0):
    """Suit une chaîne `--a: var(--b)` (≤ 10 sauts, boucle -> None) ; la valeur de repli sert si la variable manque."""
    if depth > MAX_HOPS:
        return None
    value = defined.get(name)
    if value is None:
        return None
    value = value.strip()
    m = _VAR_ONLY.match(value)
    if not m:
        return value
    target, fallback = m.group(1), m.group(2)
    resolved = resolve_var(target, defined, depth + 1)
    if resolved is None and fallback is not None:
        fb = fallback.strip()
        fm = _VAR_ONLY.match(fb)
        if fm:
            return resolve_var(fm.group(1), defined, depth + 1)
        return fb
    return resolved


_IMPORTANT = re.compile(r"\s*!important\s*$", re.I)
_PX_VALUE = re.compile(r"^(" + _NUM + r")(px|rem|em)?$", re.I)
_MS_VALUE = re.compile(r"^(" + _NUM + r")(ms|s)$", re.I)
MAX_EXPANSIONS = 50


def expand_vars(value, defined):
    """Valeur sans !important, chaque `var(--x[, repli])` remplacé par sa valeur (chaîne suivie, repli si la
    variable manque) ; None si une variable reste introuvable ou si la résolution boucle."""
    value = _IMPORTANT.sub("", str(value).strip().rstrip(";").strip())
    for _ in range(MAX_EXPANSIONS):
        m = _VAR_USE.search(value)
        if not m:
            return value.strip()
        resolved = resolve_var(m.group(1), defined)
        if resolved is None and m.group(2) is not None:
            resolved = m.group(2).strip()
        if resolved is None:
            return None
        value = value[:m.start()] + resolved + value[m.end():]
    return None


def px_of(value, defined, font_context=False):
    """Longueur en px d'une valeur simple (`12px`, `1.5rem`, `var(--x)`) ; rem = 16 px. `em` : None en contexte de
    taille de texte (relative au parent, non mesurable), 16 px sinon. Valeur non numérique ou introuvable : None."""
    v = expand_vars(value, defined)
    m = _PX_VALUE.match(v) if v is not None else None
    if not m:
        return None
    unit = (m.group(2) or "").lower()
    if not unit and float(m.group(1)) != 0:
        return None
    if unit == "em" and font_context:
        return None
    return _to_px(m.group(1), unit or None)


def duration_ms(value, defined):
    """Durée en ms d'une valeur simple (`180ms`, `.3s`, `var(--x)`) ; None sinon."""
    v = expand_vars(value, defined)
    m = _MS_VALUE.match(v) if v is not None else None
    if not m:
        return None
    return _num(float(m.group(1)) * (1000 if m.group(2).lower() == "s" else 1))


class _Acc:
    def __init__(self):
        self.colors = Counter()
        self.color_files = defaultdict(set)
        self.cats = {k: Counter() for k in ("font_sizes_px", "font_weights", "radii_px", "spacing_px", "shadows",
                                            "durations_ms", "easings", "breakpoints_px", "font_families")}
        self.defined = {}
        self.used = Counter()
        self.use_fallbacks = Counter()
        self.locations = defaultdict(list)
        self.hard_colors = 0
        self.hard_px = 0

    def loc(self, key, rel, line):
        spots = self.locations[key]
        spot = "%s:%d" % (rel, line)
        if len(spots) < MAX_LOCATIONS and spot not in spots:
            spots.append(spot)


def _scan_text(acc, rel, text, is_token, is_js=False):
    starts = [m.end() for m in re.finditer("\n", text)]

    def line_of(pos):
        return bisect.bisect_right(starts, pos) + 1

    def add(cat, value, pos, key=None, hard_px=False):
        acc.cats[cat][value] += 1
        acc.loc(key if key is not None else str(value), rel, line_of(pos))
        if hard_px and not is_token:
            acc.hard_px += 1

    for m in _VAR_DEF.finditer(text):
        acc.defined.setdefault(m.group(1), m.group(2).strip())
    for m in _VAR_USE.finditer(text):
        acc.used[m.group(1)] += 1
        acc.use_fallbacks[(m.group(1), (m.group(2) or "").strip())] += 1

    fallback_spans = [(m.start(), m.end()) for m in _VAR_USE.finditer(text) if m.group(2)]
    for rx in (_HEX, _FUNC):
        for m in rx.finditer(text):
            if rx is _HEX and _HREF.search(text[max(0, m.start() - 12):m.start()]):
                continue
            value = _norm_color(m.group(0))
            if value is None:
                continue
            acc.colors[value] += 1
            acc.color_files[value].add(rel)
            acc.loc(value, rel, line_of(m.start()))
            in_fallback = any(a <= m.start() < b for a, b in fallback_spans)
            if not is_token and not in_fallback:  # un repli var(--x, #fff) compte comme référence, pas comme dur
                acc.hard_colors += 1

    for cat, decl in (("font_sizes_px", "font_size"), ("radii_px", "radius"), ("spacing_px", "spacing")):
        for m in _DECL[decl].finditer(text):
            for lm in _LEN.finditer(m.group(1)):
                if lm.group(2) is None and float(lm.group(1)) != 0:
                    continue
                px = _to_px(lm.group(1), lm.group(2))
                if px >= 0:
                    add(cat, px, m.start(1) + lm.start(), "%spx" % px, hard_px=True)
        for m in (_JS_PROPS[decl].finditer(text) if is_js else ()):
            num, unit = (m.group(1), m.group(2)) if m.group(1) is not None else (m.group(3), None)
            px = _to_px(num, unit)
            if px >= 0:
                add(cat, px, m.start(), "%spx" % px, hard_px=True)

    for m in _DECL["font_weight"].finditer(text):
        for w in _WEIGHT.findall(m.group(1)):
            add("font_weights", int(w) if w.isdigit() else w.lower(), m.start(1))
    for m in _DECL["font_family"].finditer(text):
        first = m.group(1).split(",")[0].strip().strip("\"'").strip()
        if first and not first.startswith("var(") and first.lower() not in _NOT_FAMILY:
            add("font_families", first, m.start(1))
    for m in _DECL["shadow"].finditer(text):
        value = " ".join(m.group(1).split())
        if value and value.lower() != "none" and not value.startswith("var("):
            add("shadows", value, m.start(1))
    for m in _DECL["motion"].finditer(text):
        body = m.group(1)
        for dm in _DURATION.finditer(body):
            ms = _num(float(dm.group(1)) * (1000 if dm.group(2) == "s" else 1))
            if ms > 0:
                add("durations_ms", ms, m.start(1) + dm.start(), "%sms" % ms)
        for em in _EASING.finditer(body):
            add("easings", re.sub(r"\s+", "", em.group(1)), m.start(1) + em.start())
    for m in _BREAKPOINT.finditer(text):
        px = _to_px(m.group(1), m.group(2))
        add("breakpoints_px", px, m.start(1), "%spx" % px)


def _ranked(counter):
    return [{"value": v, "count": c} for v, c in sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0])))]


def scan_styles(root):
    """Parcourt les fichiers de style de `root` et mesure les valeurs réellement utilisées."""
    root = Path(root)
    acc = _Acc()
    files = 0
    for path in _style_files(root):
        text = _read(path)
        if text is None:
            continue
        files += 1
        rel = path.relative_to(root).as_posix()
        _scan_text(acc, rel, text, _is_token_file(rel, text), path.suffix.lower() in JS_EXT)

    color_refs = 0
    for (name, fallback), n in acc.use_fallbacks.items():
        value = resolve_var(name, acc.defined)
        if value is None and fallback:
            fm = _VAR_ONLY.match(fallback)
            value = resolve_var(fm.group(1), acc.defined) if fm else fallback
        if value is not None and parse_color(value) is not None:
            color_refs += n
    total = color_refs + acc.hard_colors
    out = {"files": files,
           "colors": [{"value": v, "count": c, "files": len(acc.color_files[v])}
                      for v, c in sorted(acc.colors.items(), key=lambda kv: (-kv[1], kv[0]))]}
    for key, counter in acc.cats.items():
        out[key] = _ranked(counter)
    out.update({
        "vars_defined": dict(acc.defined),
        "vars_used": dict(acc.used),
        "undefined_vars": sorted(n for n in acc.used if n not in acc.defined),
        "hardcoded": {"colors": acc.hard_colors, "px": acc.hard_px},
        "token_refs": sum(acc.used.values()),
        "coverage": {"colors": round(color_refs / total, 4) if total else 1.0},
        "locations": dict(acc.locations),
    })
    return out


def cluster_colors(colors, threshold=0.02):
    """Regroupe les couleurs proches (distance OKLab ≤ seuil) ; canonique = membre le plus fréquent."""
    groups = []
    for c in sorted(colors, key=lambda c: (-c["count"], c["value"])):
        for g in groups:
            if delta_e(g["canonical"], c["value"]) <= threshold:
                g["members"].append(c["value"])
                g["count"] += c["count"]
                break
        else:
            groups.append({"canonical": c["value"], "members": [c["value"]], "count": c["count"]})
    return groups


def to_dtcg(scan):
    """Jetons au format DTCG : couleurs regroupées + dimensions (tailles de texte, rayons, espacements)."""
    color = {"c-%02d" % i: {"$type": "color", "$value": g["canonical"]}
             for i, g in enumerate(cluster_colors(scan.get("colors", [])), 1)}
    dimension = {}
    for prefix, key in (("font-size", "font_sizes_px"), ("radius", "radii_px"), ("space", "spacing_px")):
        for i, item in enumerate(scan.get(key, []), 1):
            dimension["%s-%02d" % (prefix, i)] = {"$type": "dimension", "$value": "%spx" % item["value"]}
    return {"color": color, "dimension": dimension}


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or not Path(args[0]).is_dir():
        print("usage : design_tokens.py <dossier> [--dtcg]", file=sys.stderr)
        return 2
    scan = scan_styles(args[0])
    print(json.dumps(to_dtcg(scan) if "--dtcg" in argv else scan, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
