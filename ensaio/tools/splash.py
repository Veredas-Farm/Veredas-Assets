"""Kit de terreno na paleta do splash do menu (`sprites/menu/aerial_valley.png`).

Uso: python splash.py <outdir> [--kit ../kit-splash.json]

Mesmo layout de atlas que o jogo usa hoje (`entrega/terreno-moss-agua` +
`entrega/terreno-agua/decor_atlas.png`), então entra no jogo só trocando a
textura. As rampas não saem mais dos tiles antigos: são cores do splash,
escolhidas à mão por material (`RAMPS`).

Linhas do atlas de terreno (32x32, 16 colunas):
  0 grama (capim dourado)   1 trilha (terra vermelha)   2 palha   3 úmida (verde)
  4 água   5 arado   6 arado molhado   7, 8 trilha com sulco (u, v)
  9-11 grama/trilha   12-14 grama/palha   15-17 grama/úmida   18-20 úmida/água
  21 cerradinho (verde-oliva)   22-24 grama/cerradinho

A margem da água é sempre úmida: nos tiles das linhas 18-20 a terra é desenhada
com a rampa `lush`, embora o JSON (e o terrain set do jogo) a chame de `grass`.
As linhas 21-24 são novas; o cerradinho usa a vaga `rock` do pipeline.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import iso  # noqa: E402
import kit as kitmod  # noqa: E402
import remap  # noqa: E402
import style  # noqa: E402
import variedade  # noqa: E402
import vignette3  # noqa: E402
from vignette import load as vload  # noqa: E402

# cores do splash, do escuro ao claro
RAMPS = {
    # capim dourado: o chão da margem direita do vale
    "grass": [(127, 77, 21), (171, 117, 32), (207, 136, 30), (238, 133, 12), (248, 153, 25), (246, 193, 46)],
    # estrada de terra vermelha
    "path": [(188, 46, 25), (228, 74, 13), (217, 91, 12), (217, 91, 12), (245, 93, 7), (243, 110, 11)],
    # palha clara
    "dry": [(207, 136, 30), (240, 172, 40), (246, 193, 46), (251, 218, 112)],
    # mata da margem esquerda
    "lush": [(24, 80, 44), (50, 99, 45), (85, 118, 44), (120, 133, 37)],
    # cerradinho: manchas verde-oliva no meio do capim
    "scrub": [(72, 76, 37), (87, 95, 29), (120, 115, 43), (120, 133, 37)],
    # tufos e moitas da camada de decoração sobre o capim
    "decor": [(54, 82, 40), (85, 118, 44), (120, 133, 37), (156, 150, 22)],
    "tilled": [(40, 24, 23), (53, 41, 37), (88, 63, 27), (113, 56, 31), (127, 77, 21)],
    "tilled_wet": [(33, 12, 28), (40, 24, 23), (53, 41, 37), (91, 62, 52), (113, 56, 31)],
    # barranco: lateral dos blocos
    "side": [(33, 12, 28), (40, 24, 23), (53, 41, 37), (88, 63, 27)],
}
# moitas da camada de decoração que trocam o verde pelas cores de seca do splash
AUTUMN = {
    "vermelha": [(75, 21, 23), (142, 32, 38), (188, 46, 25), (228, 74, 13), (245, 93, 7)],
    "laranja": [(113, 56, 31), (160, 68, 21), (214, 115, 23), (248, 153, 25), (246, 193, 46)],
}
WATER = [(13, 133, 119), (52, 192, 157), (80, 204, 172), (144, 216, 197)]
# proporção de cada tom nos tiles puros (quantis de luminância da textura)
CUTS = (0.06, 0.2, 0.52, 0.8, 0.95)
TONES = {"warm": (1.0, 0.9, 0.8), "cool": (0.72, 0.98, 1.25)}


def water_texture(size=256, seed=0):
    """Água do splash: turquesa lisa com poucos reflexos curtos. O jogo usa um único tile de água
    com 6 quadros em fase aleatória, então traço denso ou mancha funda vira padrão repetido.
    Os traços correm na antidiagonal da textura, que na tela é a horizontal."""
    rng = np.random.default_rng(seed)
    pal = np.array(WATER, float)
    ys, xs = np.mgrid[0:size, 0:size]
    deep = np.zeros((size, size))
    for k, (fx, fy) in enumerate(((1, 2), (2, 1), (3, 2), (2, 3))):  # periódico: senos inteiros
        ph = rng.random(2) * 6.283
        deep += np.sin((xs * fx + ys * fy) * 6.283 / size + ph[0]) * np.sin((xs * fy - ys * fx) * 6.283 / size + ph[1])
    out = np.tile(pal[1], (size, size, 1))
    out[deep > 1.9] = pal[0]
    for _ in range(10):
        x, y, w = rng.integers(0, size), rng.integers(0, size), rng.integers(8, 22)
        c = pal[3] if rng.random() < 0.45 else pal[2]
        for i in range(w):
            for t in range(4):
                out[(y - i + t) % size, (x + i + t) % size] = c
    for _ in range(5):
        x, y, w = rng.integers(0, size), rng.integers(0, size), rng.integers(8, 16)
        for i in range(w):
            for t in range(4):
                out[(y - i + t) % size, (x + i + t) % size] = pal[0]
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


class Ref(list):
    """Substitui os tiles de referência do jogo: carrega a rampa do material."""

    def __init__(self, cols):
        super().__init__()
        self.cols = np.array(cols, float)

    def __bool__(self):
        return True


def resample(cols, n):
    cols = np.asarray(cols, float)
    if len(cols) == n:
        return cols
    t = np.linspace(0, len(cols) - 1, n)
    lo = np.floor(t).astype(int)
    hi = np.minimum(lo + 1, len(cols) - 1)
    f = (t - lo)[:, None]
    return cols[lo] * (1 - f) + cols[hi] * f


def patch():
    """Troca as fontes de cor do pipeline pelas rampas do splash."""
    orig_like = style.ramp_like

    def ramp_like(ramp, ref_tiles, mask=None, keep=0.25):
        if isinstance(ref_tiles, Ref):
            return ramp[0], resample(ref_tiles.cols, len(ramp[1]))
        return orig_like(ramp, ref_tiles, mask, keep)

    style.ramp_like = ramp_like
    cells = {tuple(map(tuple, v)): k for k, v in remap.REF.items()}
    remap.ref_tiles = lambda c: Ref(RAMPS[cells[tuple(map(tuple, c))]])
    remap.DRY_RAMP = RAMPS["dry"]
    remap.LUSH_RAMP = RAMPS["lush"]
    remap.ROCK_RAMP = RAMPS["scrub"]
    remap.DRY_KEEP = 0.0
    remap.water_texture = water_texture
    remap.WATER_PAL[:] = np.array(WATER, float)  # argumento padrão de `palettize`: muda no lugar
    vignette3.RECOLOR_CUTS = CUTS
    variedade.TONES["grass"] = TONES


def reramp(tile, mask, cols, cuts=None):
    """Põe `cols` nos quantis de luminância dos pixels de `mask`."""
    a = np.asarray(tile.convert("RGBA")).copy()
    m = mask & (a[..., 3] > 0)
    if not m.any():
        return tile
    lum = a[..., :3][m].astype(float) @ style.LUM
    cols = np.asarray(cols, float)
    if cuts is None:
        cuts = np.linspace(0, 1, len(cols) + 1)[1:-1]
    idx = np.searchsorted(np.quantile(lum, cuts), lum)
    a[..., :3][m] = cols[idx].round().astype(np.uint8)
    return Image.fromarray(a)


def calm_water(tile, top):
    """Tile puro de água: só ficam os traços de 1 px de altura. Mancha funda mais
    alta vira água lisa (o jogo repete o mesmo tile, e a mancha desenha um padrão)."""
    from scipy import ndimage
    a = np.asarray(tile.convert("RGBA")).copy()
    dark = top & (a[..., :3] == WATER[0]).all(-1)
    lab, n = ndimage.label(dark)
    for sl, i in zip(ndimage.find_objects(lab), range(1, n + 1)):
        if sl[0].stop - sl[0].start > 1:
            a[..., :3][lab == i] = WATER[1]
    return Image.fromarray(a)


def exact_side(tile):
    return reramp(tile, (iso.left_mask() | iso.right_mask()), RAMPS["side"], (0.2, 0.6, 0.9))


def walk(v, f):
    if isinstance(v, Image.Image):
        return f(v)
    if isinstance(v, list):
        return [walk(x, f) for x in v]
    if isinstance(v, tuple):
        return tuple(walk(x, f) for x in v)
    if isinstance(v, dict):
        return {k: walk(x, f) for k, x in v.items()}
    return v


def build(cfg, amp=0.35):
    patch()
    kit = remap.build(cfg, amp, lock=["grass", "path"], water_corners=True, recolor=True)
    for k in ("grass", "path"):
        rc = kit["_ramps"][k][0][1]
        kit[k] = [variedade.thin_strokes(t, rc, variedade.STROKE_KEEP[i % 10], i) for i, t in enumerate(kit[k])]
    pr = kit["_ramps"]["path"][0]
    top = iso.top_mask()
    kit["tilled"] = [reramp(t, top, RAMPS["tilled"]) for t in kitmod.tilled_tiles(cfg, 0.0)]
    kit["tilled_wet"] = [reramp(t, top, RAMPS["tilled_wet"]) for t in kitmod.tilled_tiles(cfg, 0.6)]
    kit["water"] = [calm_water(t, top) for t in kit.pop("water_c")]
    # cerradinho: a vaga `rock` guarda 30% da cor da textura; troca pela rampa exata
    sub = remap.recolor({"rock": kit["rock"], "trans_rock": kit["trans_rock"]},
                        kit["_ramps"]["rock"][0][1], RAMPS["scrub"])
    kit["scrub"], kit["trans_scrub"] = sub["rock"], sub["trans_rock"]
    # margem úmida: transições da água com a rampa e a textura da úmida no lugar da grama
    lr = kit["_ramps"]["lush"]
    side = vload(cfg["side"], crop=0.45)
    kit["trans_water"] = remap.water_kit({"grass": cfg["lush"]}, {"grass": (None, lr[0], lr[1])}, side, amp)[1]
    gc = kit["_ramps"]["grass"][0][1]
    calm = lambda im: variedade.thin_strokes(variedade.calm_band(im, gc[0], gc[1]), gc, 0, 0)  # noqa: E731
    for k in ("dry", "lush", "scrub"):
        if kit.get(k):
            kit[k] = [calm(t) for t in kit[k]]
    kit["grass"] = [variedade.calm_band(t, gc[0], gc[1]) for t in kit["grass"]]
    for k in ("trans", "trans_dry", "trans_lush", "trans_scrub"):
        if kit.get(k):
            kit[k] = {b: [calm(t) for t in v] for b, v in kit[k].items()}
    # sulcos no layout antigo: um por variante de trilha
    kit["path_rut_u"] = [remap.rut_tile(t, "u", pr) for t in kit["path"][:6]]
    kit["path_rut_v"] = [remap.rut_tile(t, "v", pr) for t in kit["path"][:6]]
    ramps = kit.pop("_ramps")
    kit = walk(kit, exact_side)
    kit["_ramps"] = ramps
    return kit


def autumn(items):
    """Metade das moitas e touceiras sobre capim e cerradinho vira vermelha ou laranja."""
    full = np.ones((32, 32), bool)
    out, k = [], 0
    for im, meta in items:
        if meta["on"] in ("grass", "lush") and meta["kind"] in ("moita", "touceira"):
            k += 1
            if k % 2:
                im = reramp(im, full, AUTUMN["vermelha" if k % 4 == 1 else "laranja"])
                meta = dict(meta, cor="seca")
        out.append((im, meta))
    return out


def export_legacy(kit, outdir):
    """Atlas no layout de `entrega/terreno-moss-agua` (6 variantes por terreno puro)."""
    cols = kitmod.COLS
    imgs, tiles = [], []

    def add(img, kind, terrain, corners, prob=1.0):
        k = len(imgs)
        imgs.append(img)
        tiles.append({"atlas": [k % cols, k // cols], "kind": kind, "terrain": terrain,
                      "corners": dict(zip(("top", "right", "bottom", "left"), corners)), "probability": prob})

    def row_break():
        while len(imgs) % cols:
            imgs.append(None)

    def pure(name, n):
        vs = kit[name][:n]
        assert len(vs) == n, (name, len(vs))
        for v in vs:
            add(v, "pure", name, (name,) * 4, 1.0 / n)
        row_break()

    def trans(other, key):
        for bits, alts in kit[key].items():
            if bits in ((0, 0, 0, 0), (1, 1, 1, 1)):
                continue
            corners = tuple(other if b else "grass" for b in bits)
            maj = other if sum(bits) >= 2 else "grass"
            for v in alts:
                add(v, "trans", maj, corners, 1.0 / len(alts))
        row_break()

    for name, n in (("grass", 6), ("path", 6), ("dry", 6), ("lush", 6), ("water", 6), ("tilled", 2),
                    ("tilled_wet", 2), ("path_rut_u", 6), ("path_rut_v", 6)):
        pure(name, n)
    for other, key in (("path", "trans"), ("dry", "trans_dry"), ("lush", "trans_lush"), ("water", "trans_water")):
        trans(other, key)
    legacy = len(tiles)
    pure("scrub", 6)
    trans("scrub", "trans_scrub")
    rows = (len(imgs) + cols - 1) // cols
    atlas = Image.new("RGBA", (cols * 32, rows * 32), (0, 0, 0, 0))
    for k, im in enumerate(imgs):
        if im is not None:
            atlas.paste(im, ((k % cols) * 32, (k // cols) * 32))
    outdir.mkdir(parents=True, exist_ok=True)
    atlas.save(outdir / "terrain_atlas.png")
    terrains = sorted({t["terrain"] for t in tiles} | {c for t in tiles for c in t["corners"].values()})
    (outdir / "terrain_atlas.json").write_text(json.dumps(
        {"cell": [32, 32], "terrains": terrains, "tiles": tiles, "shore": []}, indent=1))
    return atlas, tiles[:legacy]


def check_layout(tiles, ref_json):
    """Cada célula do atlas novo tem o mesmo terreno e os mesmos cantos da referência."""
    ref = {tuple(t["atlas"]): (t["terrain"], t["corners"]) for t in json.loads(Path(ref_json).read_text())["tiles"]}
    new = {tuple(t["atlas"]): (t["terrain"], t["corners"]) for t in tiles}
    bad = [k for k in ref if new.get(k) != ref[k]] + [k for k in new if k not in ref]
    return bad


def main():
    here = remap.HERE.parent
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--kit", default=str(here / "kit-splash.json"))
    ap.add_argument("--amp", type=float, default=0.35)
    a = ap.parse_args()
    cfg = json.loads(Path(a.kit).read_text())
    cfg.setdefault("rock", cfg["grass"])  # textura do cerradinho
    kit = build(cfg, a.amp)
    out = Path(a.outdir)
    atlas, tiles = export_legacy(kit, out)
    bad = check_layout(tiles, here / "entrega/terreno-moss-agua/terrain_atlas.json")
    print(out, atlas.size, len(tiles), "tiles;", "layout igual ao do jogo" if not bad else f"LAYOUT DIFERENTE em {bad[:8]}")
    ramps = {k: v[0][1] for k, v in kit["_ramps"].items()}
    ramps["lush"] = np.array(RAMPS["lush"], float)
    ramps["dry"] = np.array(RAMPS["dry"], float)
    ramps["grass"] = np.array(RAMPS["decor"], float)  # tufo verde sobre o capim dourado, como no splash
    items = autumn(variedade.decor_atlas(ramps, remap.WATER_PAL))
    variedade.save_decor(items, out)
    print("decoração:", len(items), "tiles")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
