#!/usr/bin/env python3
"""Couleurs et contrastes : analyse de couleurs CSS, contraste WCAG 2, distance OKLab. Stdlib uniquement.

    python scripts/design_color.py contrast "#fff" "#000"

Formules : luminance relative et rapport de contraste de WCAG 2 ; OKLab de Björn Ottosson.
Une couleur avec transparence est toujours composée sur sa surface réelle avant tout calcul de contraste.
"""
import math
import re
import sys

_NAMED = {"white": (255.0, 255.0, 255.0, 1.0), "black": (0.0, 0.0, 0.0, 1.0),
          "transparent": (0.0, 0.0, 0.0, 0.0)}
_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?"
_FUNC = re.compile(r"^(rgba?|hsla?|oklch)\(\s*(.*?)\s*\)$", re.I)
_WHITE = (255.0, 255.0, 255.0)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _alpha(tok):
    tok = tok.strip()
    v = float(tok[:-1]) / 100.0 if tok.endswith("%") else float(tok)
    return _clamp(v, 0.0, 1.0)


def _from_hex(h):
    if not re.fullmatch(r"[0-9a-f]+", h) or len(h) not in (3, 4, 6, 8):
        return None
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h)
    vals = [int(h[i:i + 2], 16) for i in range(0, len(h), 2)]
    a = vals[3] / 255.0 if len(vals) == 4 else 1.0
    return (float(vals[0]), float(vals[1]), float(vals[2]), a)


def _linear_to_srgb(c):
    c = _clamp(c, 0.0, 1.0)
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _srgb_to_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _hsl_to_rgb(h, s, l):
    h = (h % 360.0) / 360.0
    s, l = _clamp(s, 0, 1), _clamp(l, 0, 1)
    if s == 0:
        return (l * 255.0,) * 3
    q = l * (1 + s) if l < 0.5 else l + s - l * s
    p = 2 * l - q

    def hue(t):
        t %= 1.0
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    return tuple(hue(h + d) * 255.0 for d in (1 / 3, 0, -1 / 3))


def _oklab_to_rgb(L, a, b):
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return tuple(_linear_to_srgb(c) * 255.0 for c in (r, g, bl))


def _parts(body):
    """Découpe 'a, b, c' ou 'a b c / d' en (canaux, alpha ou None)."""
    alpha = None
    if "/" in body:
        body, alpha = body.split("/", 1)
    toks = [t for t in re.split(r"[\s,]+", body.strip()) if t]
    if alpha is None and len(toks) == 4:
        alpha = toks.pop()
    return toks, (alpha.strip() if alpha is not None else None)


def _channel(tok, scale):
    """Nombre ou pourcentage ; un pourcentage vaut `scale` à 100 %."""
    return float(tok[:-1]) / 100.0 * scale if tok.endswith("%") else float(tok)


def _hue(tok):
    m = re.fullmatch("(" + _NUM + ")(deg|grad|rad|turn)?", tok)
    if not m:
        raise ValueError(tok)
    v, unit = float(m.group(1)), (m.group(2) or "deg")
    return v * {"deg": 1.0, "grad": 0.9, "rad": 180 / math.pi, "turn": 360.0}[unit]


def parse_color(text):
    """Analyse une couleur CSS -> (r, g, b, a) avec r,g,b dans 0-255 et a dans 0-1, ou None."""
    if not isinstance(text, str):
        return None
    t = text.strip().lower()
    if t in _NAMED:
        return _NAMED[t]
    if t.startswith("#"):
        return _from_hex(t[1:])
    m = _FUNC.match(t)
    if not m:
        return None
    fn, body = m.group(1), m.group(2)
    try:
        toks, alpha = _parts(body)
        a = _alpha(alpha) if alpha is not None else 1.0
        if len(toks) != 3:
            return None
        if fn.startswith("rgb"):
            rgb = tuple(_clamp(_channel(x, 255.0), 0, 255) for x in toks)
        elif fn.startswith("hsl"):
            # Saturation et luminosité : pourcentages (un nombre nu est lu comme un pourcentage).
            s = float(toks[1].rstrip("%")) / 100.0
            l = float(toks[2].rstrip("%")) / 100.0
            rgb = _hsl_to_rgb(_hue(toks[0]), s, l)
        else:
            L = _channel(toks[0], 1.0)
            c = _channel(toks[1], 0.4)
            h = math.radians(_hue(toks[2]))
            rgb = _oklab_to_rgb(L, c * math.cos(h), c * math.sin(h))
        return (float(rgb[0]), float(rgb[1]), float(rgb[2]), a)
    except (ValueError, IndexError):
        return None


def to_hex(rgb):
    """(r, g, b) 0-255 -> '#rrggbb' en minuscules."""
    return "#" + "".join("%02x" % int(round(_clamp(c, 0, 255))) for c in rgb[:3])


def composite(fg_rgba, bg_rgb):
    """Compose une couleur (r, g, b, a) sur un fond opaque (r, g, b)."""
    r, g, b, a = fg_rgba
    return tuple(c * a + k * (1 - a) for c, k in zip((r, g, b), bg_rgb[:3]))


def luminance(rgb):
    """Luminance relative WCAG 2 d'un (r, g, b) 0-255."""
    r, g, b = (_srgb_to_linear(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _opaque(text, surface_rgb):
    p = parse_color(text)
    if p is None:
        raise ValueError("couleur illisible : %r" % (text,))
    return composite(p, surface_rgb)


def _ratio(l1, l2):
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def contrast(a, b, surface="#ffffff"):
    """Rapport de contraste WCAG entre a et b (composés sur `surface` si alpha < 1), tronqué à 2 décimales."""
    s = parse_color(surface)
    if s is None:
        raise ValueError("couleur illisible : %r" % (surface,))
    bg = _opaque(b, s[:3])           # le fond est composé sur la surface...
    fg = _opaque(a, bg)              # ...puis le texte sur ce fond
    # Troncature (jamais d'arrondi vers le haut) : 4,495 ne doit pas passer pour 4,5.
    return math.floor(_ratio(luminance(fg), luminance(bg)) * 100 + 1e-9) / 100


def to_oklab(rgb):
    """(r, g, b) 0-255 -> (L, a, b) OKLab."""
    r, g, b = (max(0.0, _srgb_to_linear(c)) for c in rgb[:3])
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def delta_e(a, b):
    """Distance euclidienne dans OKLab entre deux couleurs (composées sur blanc si transparentes)."""
    la = to_oklab(_opaque(a, _WHITE))
    lb = to_oklab(_opaque(b, _WHITE))
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(la, lb)))


def best_text_on(fill):
    """'#000000' ou '#ffffff' : le texte au meilleur contraste sur `fill`."""
    lf = luminance(_opaque(fill, _WHITE))
    return "#000000" if _ratio(lf, 0.0) >= _ratio(lf, 1.0) else "#ffffff"


def min_gray_for(bg, target=4.5):
    """Gris neutre le plus proche du fond qui atteint `target` (vers le clair si le fond est sombre)."""
    lb = luminance(_opaque(bg, _WHITE))
    toward_light = _ratio(lb, 1.0) > _ratio(lb, 0.0)
    # Du côté du fond vers l'extrémité : le premier gris suffisant est le plus proche du fond.
    levels = range(256) if toward_light else range(255, -1, -1)
    for v in levels:
        if _ratio(luminance((v, v, v)), lb) >= target:
            return to_hex((v, v, v))
    return "#ffffff" if toward_light else "#000000"


def _main(argv):
    if len(argv) >= 4 and argv[1] == "contrast":
        try:
            print(contrast(argv[2], argv[3], *argv[4:5]))
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
        return 0
    print("Usage : design_color.py contrast <texte> <fond> [surface]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
