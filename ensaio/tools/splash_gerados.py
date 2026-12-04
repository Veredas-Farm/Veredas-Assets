"""Traz para o jogo os sprites do lote `s03` (img2img sobre o sprite do jogo ampliado).

Uso: python splash_gerados.py <Veredas-Farm> [--sheet previa.png]

A base de cada geração foi o sprite do jogo, recortado no bbox, ampliado `k` vezes
em nearest e centrado numa tela branca de 1024. Aqui o caminho é o inverso: tira o
fundo branco, cada bloco `k x k` vira a cor mais frequente e o resultado volta para
a mesma posição do sprite original. Tamanho, pé e colisão das cenas não mudam.

Rodar depois de `splash_flora.py` e `splash_construcoes.py`: grava por cima dos
sprites recoloridos em `entrega/flora-splash/` e `entrega/construcoes-splash/`.
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

import splash_flora as sf

HERE = Path(__file__).resolve().parents[1]
RUN = HERE / "runs/s03"
COLORS = 28  # cores por sprite antes de ir para a paleta do splash
# geração -> (sprite original, região usada ou None, destino em entrega/)
ITEMS = {
    "o-casa-jogo-364981119.png": ("farm:old_assets/house.png", None, "construcoes-splash/house.png"),
    "o-galpao-2352379750.png": ("farm:old_assets/shed.png", (196, 0, 338, 144), "construcoes-splash/shed.png"),
    "o-buriti-2687844961.png": ("arvore_buruti.png", None, "flora-splash/arvore_buruti.png"),
    "o-buriti-2687844962.png": ("arvore_buruti.png", None, "flora-splash/arvore_buriti2.png"),
}


def foreground(rgb, tol=30.0):
    """Tudo que não é o branco ligado à borda."""
    d = np.sqrt(((rgb.astype(float) - 255) ** 2).sum(-1))
    lab, _ = ndimage.label(d < tol)
    border = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    return ndimage.binary_erosion(~np.isin(lab, border[border > 0]), iterations=2)


def mode_down(rgb, fg, k, w, h, ox, oy):
    out = np.zeros((h, w, 4), np.uint8)
    for y in range(h):
        for x in range(w):
            sl = (slice(oy + y * k, oy + (y + 1) * k), slice(ox + x * k, ox + (x + 1) * k))
            m = fg[sl]
            if m.mean() < 0.5:
                continue
            cols, n = np.unique(rgb[sl][m], axis=0, return_counts=True)
            out[y, x, :3] = cols[n.argmax()]
            out[y, x, 3] = 255
    return Image.fromarray(out)


def to_palette(im, pal, pal_lab):
    a = np.asarray(im).copy()
    q = Image.fromarray(a[..., :3]).quantize(COLORS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    a[..., :3] = np.asarray(q.convert("RGB"))
    return sf.convert(Image.fromarray(a), None, pal, pal_lab)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    pal = sf.palette()
    pal_lab = sf.lab(pal)
    pairs = []
    for gen, (src, region, dst) in ITEMS.items():
        path = Path(a.repo, src[5:]) if src.startswith("farm:") else HERE.parent / src
        orig = Image.open(path).convert("RGBA")
        part = orig.crop(region) if region else orig
        box = part.getbbox()
        w, h = box[2] - box[0], box[3] - box[1]
        k = min(1000 // w, 1000 // h)
        rgb = np.asarray(Image.open(RUN / gen).convert("RGB"))
        small = mode_down(rgb, foreground(rgb), k, w, h, (1024 - w * k) // 2, (1024 - h * k) // 2)
        small = to_palette(small, pal, pal_lab)
        out_path = HERE / "entrega" / dst
        # a folha do destino já existe (recolorida); só a região do sprite é trocada
        sheet = Image.open(out_path).convert("RGBA") if region else Image.new("RGBA", orig.size)
        x0, y0 = (region[0] if region else 0) + box[0], (region[1] if region else 0) + box[1]
        if region:
            sheet.paste((0, 0, 0, 0), (region[0], region[1], region[2], region[3]))
        sheet.alpha_composite(small, (x0, y0))
        sheet.save(out_path)
        pairs.append((part.crop(box), small))
        print(dst, small.size, "k =", k, "cores:", len(small.getcolors(9999)))
    if a.sheet:
        wd = sum(max(o.width, n.width) + 8 for o, n in pairs)
        ht = max(o.height for o, _ in pairs)
        sh = Image.new("RGBA", (wd, ht * 2 + 8), (238, 133, 12, 255))
        x = 0
        for o, n in pairs:
            sh.alpha_composite(o, (x, ht - o.height))
            sh.alpha_composite(n, (x, ht * 2 + 8 - n.height))
            x += max(o.width, n.width) + 8
        sh.save(a.sheet)


if __name__ == "__main__":
    main()
