"""Gera os arquivos da logo do Expresso ES em vetor (texto convertido em curvas)."""
import math, sys
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen

FONTE = sys.argv[1]
SAIDA = sys.argv[2]
f = instantiateVariableFont(TTFont(FONTE), {"wght": 900, "wdth": 100})
gs = f.getGlyphSet(); cmap = f.getBestCmap(); upm = f["head"].unitsPerEm
hmtx = f["hmtx"]

def texto(s, tam, x0, base, track=-0.035):
    """Devolve (path d, largura, (ymin, ymax)) do texto em px."""
    esc = tam / upm
    pen = SVGPathPen(gs)
    x = 0.0
    bp = BoundsPen(gs)
    for i, ch in enumerate(s):
        g = cmap[ord(ch)]
        t = (esc, 0, 0, -esc, x0 + x, base)
        gs[g].draw(TransformPen(pen, t))
        gs[g].draw(TransformPen(bp, t))
        x += hmtx[g][0] * esc + (track * tam if i < len(s) - 1 else 0)
    xmin, ymin, xmax, ymax = bp.bounds
    return pen.getCommands(), x, (ymin, ymax, xmin, xmax)

CORES = {
    "cor":    dict(fundo_simb="#13203D", f1="#5B8DEF", f2="#FFFFFF", f3="#D2477F", texto="#13203D", tag="#D2477F", tag_txt="#FFFFFF"),
    "branco": dict(fundo_simb="#1F4FA8", f1="#A9C4FA", f2="#FFFFFF", f3="#F08DB8", texto="#FFFFFF", tag="#F08DB8", tag_txt="#13203D"),
    "preto":  dict(fundo_simb="#000000", f1="#FFFFFF", f2="#FFFFFF", f3="#FFFFFF", texto="#000000", tag="#000000", tag_txt="#FFFFFF"),
}

def simbolo(c, x=0, y=0, s=1.0, com_fundo=True):
    def poly(pts, cor):
        return '<polygon fill="%s" points="%s"/>' % (cor, " ".join(f"{x+px*s:.2f},{y+py*s:.2f}" for px, py in pts))
    out = f'<rect x="{x}" y="{y}" width="{100*s}" height="{100*s}" rx="{22*s}" fill="{c["fundo_simb"]}"/>' if com_fundo else ""
    out += poly([(30,22),(84,22),(79,36),(25,36)], c["f1"])
    out += poly([(24,43),(68,43),(63,57),(19,57)], c["f2"])
    out += poly([(18,64),(78,64),(73,78),(13,78)], c["f3"])
    return out

def horizontal(c):
    S = 168; gap = 36; tam = 132
    base = S/2 + tam*0.36
    d1, w1, (ymin, ymax, xmin1, _) = texto("Expresso", tam, S + gap, base)
    # tag ES
    tam2 = 92; tx = S + gap + w1 + 26
    d2, w2, (y2min, y2max, x2min, x2max) = texto("ES", tam2, tx + 22, base, track=-0.02)
    top, bot = y2min - 12, y2max + 14
    sk = math.tan(math.radians(12)) * (bot - top)
    xl, xr = x2min - 18, x2max + 18
    tag = f'<polygon fill="{c["tag"]}" points="{xl+sk:.1f},{top:.1f} {xr+sk:.1f},{top:.1f} {xr:.1f},{bot:.1f} {xl:.1f},{bot:.1f}"/>'
    W = xr + sk + 4; H = S
    return W, H, simbolo(c, 0, 0, S/100) + f'<path fill="{c["texto"]}" d="{d1}"/>' + tag + f'<path fill="{c["tag_txt"]}" d="{d2}"/>'

def svg(W, H, corpo, titulo):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" width="{W:.0f}" height="{H:.0f}" role="img" aria-label="{titulo}">'
            f'<title>{titulo}</title>{corpo}</svg>')

import os
os.makedirs(SAIDA, exist_ok=True)
for nome, c in CORES.items():
    W, H, corpo = horizontal(c)
    open(f"{SAIDA}/expresso-es-logo-{nome}.svg", "w").write(svg(W, H, corpo, "Expresso ES"))
    open(f"{SAIDA}/expresso-es-simbolo-{nome}.svg", "w").write(svg(100, 100, simbolo(c), "Expresso ES"))
# avatar redondo (sem cantos) para redes sociais
c = CORES["cor"]
open(f"{SAIDA}/expresso-es-avatar.svg", "w").write(svg(400, 400,
    f'<rect width="400" height="400" fill="{c["fundo_simb"]}"/>' + simbolo(c, 25, 20, 3.6, com_fundo=False), "Expresso ES"))
print("ok", W, H)
