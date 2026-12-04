"""Leva plantas e pedras para a paleta do splash do menu.

Uso: python splash_flora.py <outdir> [--sheet previa.png]

Cada pixel opaco vira a cor mais próxima (CIELAB) da paleta de
`sprites/menu/aerial_valley.png`, desde que a paleta tenha uma cor parecida
(`TOL`). Cor sem equivalente (roxo e rosa de flor, branco) fica como está: o
splash não tem essas cores e a flor é a identidade da árvore.

Antes da troca, alguns sprites passam por um ajuste (`PRE`): o arbusto roxo vira
moita laranja/vermelha, as pedras cinza esquentam, a copa do buriti puxa para o
verde-azulado das palmeiras do splash.
"""
import argparse
import colorsys
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SPLASH = ROOT / "sprites/menu/aerial_valley.png"
TOL = 26.0  # distância em LAB acima da qual a cor original fica

# sprite (relativo à raiz do repositório de assets) -> ajuste antes da paleta
SPRITES = {
    "arvore_buruti.png": "palma",
    "arvore_buriti2.png": "palma",
    "sprites/Natureza/arvore_buruti.png": "palma",
    "sprites/Natureza/arvore_buriti2.png": "palma",
    "sprites/Natureza/arbusto.png": "moita",
    "sprites/Natureza/arbusto_florido.png": "moita_flor",
    "sprites/Natureza/arvore_seca_caida.png": None,
    "sprites/Natureza/rocha_01.png": "pedra",
    "sprites/Natureza/rocha_02.png": "pedra",
    "sprites/Natureza/pedra.png": "pedra",
    "sprites/Natureza/madeira.png": None,
}
for _sp in ("baru_florida", "baru_folhado", "baru_maduro", "cagaita_florida", "cagaita_folhada",
            "cagaita_fruto_verde", "cagaita_maduro", "ipe_amarelo_brotando", "ipe_amarelo_florido",
            "ipe_amarelo_seco", "ipe_amarelo_verde", "pequi_florida", "pequi_folhada", "pequi_fruto_verde",
            "pequi_maduro"):
    SPRITES[f"ensaio/entrega/objetos/fases/arvore_{_sp}_repix.png"] = None
for _sp in ("brotando", "florido", "seco", "verde"):
    SPRITES[f"sprites/Natureza/arvore_ipe_roxo_{_sp}_repix.png"] = None


def lab(rgb):
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def palette():
    a = np.asarray(Image.open(SPLASH).convert("RGB")).reshape(-1, 3)
    cols = np.unique(a, axis=0)
    return cols[cols.sum(1) > 0]  # sem o preto do céu


def hsv_map(cols, fn):
    out = []
    for r, g, b in cols:
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        h, s, v = fn(h * 360, s, v)
        out.append([round(c * 255) for c in colorsys.hsv_to_rgb((h % 360) / 360, min(max(s, 0), 1), min(max(v, 0), 1))])
    return np.array(out, float)


def pre(kind, cols):
    """Ajuste de cor por tipo de sprite, sobre a lista de cores únicas."""
    if kind == "palma":  # folha verde -> verde-azulado
        return hsv_map(cols, lambda h, s, v: (h + (150 - h) * 0.75, s * 0.9, v) if 60 <= h <= 170 and s > 0.2 else (h, s, v))
    if kind == "moita":  # folhagem verde -> laranja de seca; roxo -> vermelho
        def f(h, s, v):
            if 60 <= h <= 170 and s > 0.15:
                return 28 + (h - 60) * 0.08, min(1, s * 1.5 + 0.2), min(1, v * 1.35 + 0.08)
            if 230 <= h <= 340:
                return 12, min(1, s + 0.3), v
            return h, s, v
        return hsv_map(cols, f)
    if kind == "moita_flor":  # folhagem fica verde; flor roxa -> amarelo-ouro
        return hsv_map(cols, lambda h, s, v: (44, min(1, s + 0.35), min(1, v + 0.1)) if 230 <= h <= 340 else (h, s, v))
    if kind == "pedra":  # cinza -> pedra quente
        return hsv_map(cols, lambda h, s, v: (24, 0.32 + 0.2 * (1 - v), v) if s < 0.25 else (h, s, v))
    return np.asarray(cols, float)


def convert(im, kind, pal, pal_lab):
    a = np.asarray(im.convert("RGBA")).copy()
    op = a[..., 3] > 0
    cols, inv = np.unique(a[..., :3][op], axis=0, return_inverse=True)
    src = pre(kind, cols)
    d = np.linalg.norm(lab(src)[:, None, :] - pal_lab[None], axis=-1)
    near = d.argmin(1)
    ok = d.min(1) <= TOL
    new = np.where(ok[:, None], pal[near], src.round()).astype(np.uint8)
    a[..., :3][op] = new[inv.reshape(-1)]
    return Image.fromarray(a), int(ok.sum()), len(cols)


def repoint(repo, res, names):
    """Nas cenas do jogo, aponta os sprites convertidos para `res` (sem uid: o Godot acha pelo caminho)."""
    n = 0
    for scene in sorted(Path(repo, "scenes").rglob("*.tscn")):
        text = scene.read_text()
        new = re.sub(r'(\[ext_resource type="Texture2D")( uid="[^"]*")?( path=")res://assets/[^"]*?([^/"]+\.png)(")',
                     lambda m: f"{m.group(1)}{m.group(3)}{res}/{m.group(4)}{m.group(5)}"
                     if m.group(4) in names and "/menu/" not in m.group(0) else m.group(0), text)
        if new != text:
            scene.write_text(new)
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--sheet")
    ap.add_argument("--repo", help="cópia de trabalho do Veredas-Farm: troca os caminhos nas cenas")
    ap.add_argument("--res", default="res://assets/ensaio/entrega/flora-splash")
    a = ap.parse_args()
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    pal = palette()
    pal_lab = lab(pal)
    pairs = []
    for rel, kind in SPRITES.items():
        src = ROOT / rel
        if not src.exists():
            print("falta", rel, file=sys.stderr)
            continue
        im = Image.open(src)
        new, ok, n = convert(im, kind, pal, pal_lab)
        new.save(out / src.name)
        pairs.append((im.convert("RGBA"), new))
        print(f"{src.name}: {ok}/{n} cores na paleta")
    if a.repo:
        print("cenas alteradas:", repoint(a.repo, a.res, {Path(r).name for r in SPRITES}))
    if a.sheet:
        w = sum(max(p[0].width, 40) + 4 for p in pairs)
        hgt = max(p[0].height for p in pairs)
        sheet = Image.new("RGBA", (w, hgt * 2 + 8), (207, 136, 30, 255))
        x = 0
        for old, new in pairs:
            sheet.alpha_composite(old, (x, hgt - old.height))
            sheet.alpha_composite(new, (x, hgt * 2 + 8 - new.height))
            x += max(old.width, 40) + 4
        sheet.save(a.sheet)


if __name__ == "__main__":
    main()
