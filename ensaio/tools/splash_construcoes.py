"""Leva as construções do jogo (casa, galpão, píer, cerca) para a paleta do splash.

Uso: python splash_construcoes.py <Veredas-Farm> <outdir> [--apply] [--sheet previa.png]

Os sprites vêm do repositório do jogo (`old_assets/` não existe aqui). A troca de
cor é a de `splash_flora.py`: cor mais próxima da paleta em CIELAB, com um ajuste
antes (`quente`: cinza e branco puxam para o creme e a pedra quente do splash).
Tamanho e posição dos pixels não mudam, então regiões e colisões das cenas valem.

`--apply` aponta os `ext_resource` de `scenes/mundo/jogo.tscn` para `--res`.
"""
import argparse
import colorsys
import re
from pathlib import Path

import numpy as np
from PIL import Image

import splash_flora as sf

# sprite no jogo -> ajuste antes da paleta
SPRITES = {
    "old_assets/house.png": "quente",
    "old_assets/shed.png": "madeira",
    "old_assets/Tilemap/pier.png": "madeira",
    "assets/sprites/barbed_wire_fence-spritesheet/barbed_wire_fence.png": "quente",
}


WOOD = [(40, 24, 23), (88, 63, 27), (127, 77, 21), (171, 117, 32)]
STRAW = [(171, 117, 32), (207, 136, 30), (240, 172, 40), (246, 193, 46), (251, 218, 112)]


def pre(kind, cols):
    if kind == "quente":  # cinza -> pedra quente; branco -> creme claro
        return sf.hsv_map(cols, lambda h, s, v: (34, 0.10 + 0.30 * (1 - v), v) if s < 0.22 else (h, s, v))
    if kind == "madeira":  # a paleta tem pouco marrom: rampa pela ordem de luminância, uma para palha e outra para tábua
        cols = np.asarray(cols, float)
        out = cols.copy()
        hsv = np.array([colorsys.rgb_to_hsv(*(c / 255)) for c in cols])
        straw = (hsv[:, 0] * 360 >= 38) & (hsv[:, 0] * 360 <= 75) & (hsv[:, 2] > 0.45)
        lum = cols @ np.array([0.299, 0.587, 0.114])
        foam = (hsv[:, 1] < 0.2) & (hsv[:, 2] > 0.8)  # espuma do píer fica clara
        for mask, ramp in ((straw & ~foam, STRAW), (~straw & ~foam, WOOD)):
            if not mask.any():
                continue
            # posição pelo posto da cor, não pela luminância: o píer só tem tons escuros
            rank = lum[mask].argsort().argsort()
            t = rank / max(mask.sum() - 1, 1) * (len(ramp) - 1)
            i = np.clip(t.astype(int), 0, len(ramp) - 2)
            r = np.asarray(ramp, float)
            out[mask] = r[i] + (r[i + 1] - r[i]) * (t - i)[:, None]
        return out
    return sf.pre(kind, cols)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("outdir")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--res", default="res://assets/ensaio/entrega/construcoes-splash")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    pal = sf.palette()
    pal_lab = sf.lab(pal)
    orig_pre, sf.pre = sf.pre, pre
    pairs = []
    for rel, kind in SPRITES.items():
        im = Image.open(Path(a.repo, rel))
        new, ok, n = sf.convert(im, kind, pal, pal_lab)
        new.save(out / Path(rel).name)
        pairs.append((im.convert("RGBA"), new))
        print(f"{Path(rel).name}: {ok}/{n} cores na paleta")
    sf.pre = orig_pre
    if a.apply:
        scene = Path(a.repo, "scenes/mundo/jogo.tscn")
        text = scene.read_text()
        for rel in SPRITES:
            name = Path(rel).name
            text = re.sub(r'(\[ext_resource type="Texture2D")( uid="[^"]*")?( path=")res://[^"]*/' + re.escape(name) + '"',
                          lambda m: f'{m.group(1)}{m.group(3)}{a.res}/{name}"', text)
        scene.write_text(text)
    if a.sheet:
        w = max(max(o.width, n.width) for o, n in pairs)
        h = sum(o.height + 6 for o, _ in pairs)
        sheet = Image.new("RGBA", (w * 2 + 8, h), (238, 133, 12, 255))
        y = 0
        for old, new in pairs:
            sheet.alpha_composite(old, (0, y))
            sheet.alpha_composite(new, (w + 8, y))
            y += old.height + 6
        sheet.save(a.sheet)


if __name__ == "__main__":
    main()
