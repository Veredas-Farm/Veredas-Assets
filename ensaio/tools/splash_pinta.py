"""Repinta o chão do jogo.tscn com o kit do splash e grava a cena.

Uso: python splash_pinta.py <kitdir> <jogo.tscn> [--out cena.tscn] [--res res://...] [--seed 7]

O que muda na cena:
- TerrainLayer: água e trilha ficam onde estão. O resto vira capim dourado com
  faixa úmida colada na água, manchas de mata, cerradinho e palha (ruído).
- DecorLayer: refeita, com tufos, moitas e flores conforme o terreno da célula.
- TileSet do terreno: `type = "grass"` em todo tile de chão (palha, úmida e as
  transições não tinham; sem isso não se ara nem nasce flora neles) e os tiles
  novos das linhas 21-24 (cerradinho).
- Textura dos dois atlas: passa a apontar para `--res`.

Terreno por vértice: cada célula usa os 4 vértices dos cantos, então vizinhas
sempre casam. O kit só tem transição entre capim e outro terreno, e entre úmida
e água; a pintura respeita isso (uma volta de capim separa terrenos diferentes).
"""
import argparse
import base64
import collections
import json
import re
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))

G, P, D, L, S, W = "grass", "path", "dry", "lush", "scrub", "water"
SRC = "TileSetAtlasSource_f32vv"
# vértices de uma célula (x, y), na ordem top, right, bottom, left
VTX = ((0, 0), (1, 0), (1, 1), (0, 1))


def h(*k):
    return zlib.crc32(",".join(map(str, k)).encode())


def noise(shape, scale, seed):
    """Ruído de valor suave, 0..1, em toda a grade."""
    rng = np.random.default_rng(seed)
    gh, gw = int(shape[0] / scale) + 3, int(shape[1] / scale) + 3
    g = rng.random((gh, gw))
    ys, xs = np.mgrid[0:shape[0], 0:shape[1]]
    fy, fx = ys / scale, xs / scale
    y0, x0 = fy.astype(int), fx.astype(int)
    ty, tx = fy - y0, fx - x0
    ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
    return ((g[y0, x0] * (1 - tx) + g[y0, x0 + 1] * tx) * (1 - ty)
            + (g[y0 + 1, x0] * (1 - tx) + g[y0 + 1, x0 + 1] * tx) * ty)


def fbm(shape, scale, seed):
    return (noise(shape, scale, seed) * 0.6 + noise(shape, scale / 2.3, seed + 1) * 0.28
            + noise(shape, scale / 5.1, seed + 2) * 0.12)


def decode(text, node):
    m = re.search(r'(\[node name="%s" type="TileMapLayer".*?tile_map_data = PackedByteArray\(")([^"]+)("\))' % node,
                  text, re.S)
    raw = base64.b64decode(m.group(2))
    cells = collections.OrderedDict()
    for o in range(2, len(raw) - 11, 12):
        x, y, src, ax, ay, alt = struct.unpack_from("<hhHHHH", raw, o)
        cells[(x, y)] = (src, ax, ay, alt)
    return cells, raw[:2], m


def encode(text, node, head, cells):
    _, _, m = decode(text, node)
    raw = head + b"".join(struct.pack("<hhHHHH", x, y, *v) for (x, y), v in cells.items())
    return text[:m.start(2)] + base64.b64encode(raw).decode() + text[m.end(2):]


def source_block(text):
    a = text.index(f'[sub_resource type="TileSetAtlasSource" id="{SRC}"]')
    b = text.index("\n[", a + 1)
    return a, b


def defined_tiles(text):
    a, b = source_block(text)
    return {(int(x), int(y)) for x, y in re.findall(r"^(\d+):(\d+)/0 = 0$", text[a:b], re.M)}


def vertex_classes(cells, old_meta, new_meta):
    """Classe de cada vértice a partir dos tiles atuais (só água e trilha interessam).
    As linhas novas do atlas (cena já repintada) vêm de `new_meta`."""
    corners = {tuple(t["atlas"]): [t["corners"][k] for k in ("top", "right", "bottom", "left")]
               for m in (new_meta, old_meta) for t in m["tiles"]}
    votes = collections.defaultdict(collections.Counter)
    for (x, y), (_, ax, ay, _) in cells.items():
        cs = corners.get((ax, ay))
        if cs is None:
            raise SystemExit(f"tile {ax}:{ay} em ({x},{y}) não está no atlas descrito")
        for (dx, dy), c in zip(VTX, cs):
            votes[(x + dx, y + dy)][c if c in (W, P) else G] += 1
    split = sum(1 for v in votes.values() if len(v) > 1)
    return {k: v.most_common(1)[0][0] for k, v in votes.items()}, split


# rio sinuoso (--rio): pontos (y, x) do eixo, em células. Passa pelo píer (8, 3),
# fica a oeste da estrada (x = 13 em y = 4, x = 38 daí para o sul) e da casa/galpão.
RIO = [(-46, 23), (-36, 27), (-24, 15), (-10, 7), (3, 6), (14, 9), (26, 23), (38, 28), (50, 16), (60, 7), (71, 6)]


def river(vtx, seed):
    """Troca o lago da borda noroeste por um rio que serpenteia de norte a sul."""
    from scipy.interpolate import PchipInterpolator
    pts = np.array(RIO, float)
    t = np.linspace(pts[0, 0], pts[-1, 0], 2000)
    axis = np.stack([PchipInterpolator(pts[:, 0], pts[:, 1])(t), t], 1)  # (x, y)
    xs = [k[0] for k in vtx]
    ys = [k[1] for k in vtx]
    shape = (max(ys) - min(ys) + 1, max(xs) - min(xs) + 1)
    half = 2.6 + 1.8 * fbm(shape, 8, seed + 40)  # meia largura, 2.6 a 4.4 células
    out = {}
    for (x, y), c in vtx.items():
        d = np.hypot(axis[:, 0] - x, axis[:, 1] - y).min()
        wet = d < half[y - min(ys), x - min(xs)]
        out[(x, y)] = W if wet and c != P else (G if c == W else c)
    return out


def clear_fence(text, vtx):
    """Tira da FenceLayer as cercas que ficaram dentro da água."""
    cells, head, m = decode(text, "FenceLayer")
    node = text[m.start(1):m.end(1)]
    ox, oy = map(float, re.search(r"position = Vector2\(([-\d.]+), ([-\d.]+)\)", node).groups())
    keep = collections.OrderedDict()
    for (x, y), v in cells.items():
        px, py = ox + 16 + (x - y) * 16, oy + 8 + (x + y) * 8
        a, b = (px - 16) / 16, (py - 8) / 8
        tx, ty = round((a + b) / 2), round((b - a) / 2)
        if not any(vtx.get((tx + dx, ty + dy)) == W for dx, dy in VTX):
            keep[(x, y)] = v
    return encode(text, "FenceLayer", head, keep), len(cells) - len(keep)


def paint(cells, vtx, seed):
    xs = [k[0] for k in vtx]
    ys = [k[1] for k in vtx]
    x0, y0 = min(xs), min(ys)
    shape = (max(ys) - y0 + 1, max(xs) - x0 + 1)
    inside = np.zeros(shape, bool)
    water = np.zeros(shape, bool)
    path = np.zeros(shape, bool)
    for (x, y), c in vtx.items():
        inside[y - y0, x - x0] = True
        water[y - y0, x - x0] = c == W
        path[y - y0, x - x0] = c == P
    k8 = np.ones((3, 3), bool)
    near = lambda m, n=1: ndimage.binary_dilation(m, k8, iterations=n)  # noqa: E731
    dw = ndimage.distance_transform_edt(~water)
    dp = ndimage.distance_transform_edt(~path)
    ring = near(water) & ~water  # margem: tem de ser úmida (só há transição úmida/água)
    clash = ring & near(path)
    if clash.any():
        print("aviso:", int(clash.sum()), "vértices de trilha colados na água; a margem ganha deles")
        path &= ~near(ring)

    cls = np.full(shape, G, dtype=object)
    # úmida: faixa de largura variável na água e capões de mata onde o ruído largo é alto
    big = fbm(shape, 26, seed)
    band = 2.0 + 7.0 * fbm(shape, 9, seed + 10)
    lush = (dw < band) | (big > 0.63)
    lush = ndimage.binary_opening(lush, k8) | ring
    lush &= ~water & ~near(path) | ring
    # cerradinho: manchas médias, mais comuns do lado da mata
    sc = fbm(shape, 11, seed + 20) + (big - 0.5) * 0.5
    scrub = ndimage.binary_opening(sc > 0.6, k8) & ~water & ~near(path) & ~near(lush)
    # palha: manchas pequenas no campo aberto
    dr = fbm(shape, 7, seed + 30) - (big - 0.5) * 0.4
    dry = ndimage.binary_opening(dr > 0.64, k8) & ~water & ~near(path) & ~near(lush) & ~near(scrub)
    for m, c in ((dry, D), (scrub, S), (lush, L), (path, P), (water, W)):
        cls[m] = c
    out = {}
    for (x, y) in cells:
        out[(x, y)] = tuple(cls[y + dy - y0, x + dx - x0] for dx, dy in VTX)
    return out, {"dp": dp, "dw": dw, "x0": x0, "y0": y0}


def tile_index(meta, defined):
    """(cantos como o JSON os chama) -> tiles definidos no TileSet do jogo."""
    idx = collections.defaultdict(list)
    for t in meta["tiles"]:
        at = tuple(t["atlas"])
        if at not in defined or t["terrain"].startswith(("tilled", "path_rut")):
            continue
        idx[tuple(t["corners"][k] for k in ("top", "right", "bottom", "left"))].append(at)
    return idx


def choose(corners, idx, x, y):
    cs = set(corners)
    if W in cs:  # a terra da margem é úmida, mas o atlas a chama de grass
        assert cs <= {W, L}, corners
        key = tuple(G if c == L else c for c in corners)
    else:
        assert len(cs - {G}) <= 1, corners
        key = corners
    alts = idx[key]
    assert alts, key
    return alts[h(x, y, 1) % len(alts)]


def decor(cells, corner_map, dmeta, info, seed):
    """Decoração por célula pura: (probabilidade, pesos por tipo) conforme o terreno."""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for t in dmeta["tiles"]:
        by[t["on"]][t["kind"]].append(tuple(t["atlas"]))
    plan = {
        G: (0.34, "grass", {"tufos": 5, "touceira": 4, "moita": 4, "capim_alto": 3, "tufo_vento": 2, "brotos": 2,
                            "flores_cerrado": 2, "flores": 1, "chuveirinho": 1, "seixos": 1, "misto": 1}),
        S: (0.55, "grass", {"moita": 6, "touceira": 4, "capim_alto": 3, "tufos": 3, "flores_cerrado": 2, "trevo": 1}),
        D: (0.4, "dry", {"tufos": 4, "touceira": 3, "capim_alto": 3, "capim_dourado": 4}),
        L: (0.5, "lush", {"misto": 4, "moita": 4, "touceira": 3, "brotos": 2, "flores_cerrado": 2}),
        P: (0.1, "path", {"seixos": 5, "racha": 3, "folhas": 2}),
    }
    rng = np.random.default_rng(seed + 99)
    dens = None
    out = collections.OrderedDict()
    xs = [k[0] for k in cells]
    ys = [k[1] for k in cells]
    shape = (max(ys) - min(ys) + 2, max(xs) - min(xs) + 2)
    dens = fbm(shape, 6, seed + 50)  # clareiras: a densidade oscila
    for (x, y) in cells:
        cs = set(corner_map[(x, y)])
        if len(cs) != 1 or W in cs:
            continue
        c = cs.pop()
        prob, on, kinds = plan[c]
        prob *= 0.35 + 1.3 * dens[y - min(ys), x - min(xs)]
        if rng.random() >= prob:
            continue
        ks = [k for k in kinds if by[on].get(k)]
        w = np.array([kinds[k] for k in ks], float)
        k = ks[rng.choice(len(ks), p=w / w.sum())]
        at = by[on][k][rng.integers(len(by[on][k]))]
        out[(x, y)] = (0, at[0], at[1], 0)
    return out


def patch_tileset(text, meta):
    """Marca todo tile de chão como `grass` e define os tiles novos."""
    a, b = source_block(text)
    block = text[a:b]
    have = {(int(x), int(y)) for x, y in re.findall(r"^(\d+):(\d+)/0 = 0$", block, re.M)}
    typed = {(int(x), int(y)) for x, y in re.findall(r"^(\d+):(\d+)/0/custom_data_3 = ", block, re.M)}
    ground = lambda t: (t["terrain"] in (G, D, L, S) and W not in t["corners"].values()  # noqa: E731
                        and P not in t["corners"].values())
    add_type, new = 0, []
    for t in meta["tiles"]:
        at = tuple(t["atlas"])
        if not ground(t):
            continue
        if at in have and at not in typed:
            line = f"{at[0]}:{at[1]}/0 = 0\n"
            i = block.index("\n" + line) + 1
            # depois da última propriedade do tile
            j = i + len(line)
            while block.startswith(f"{at[0]}:{at[1]}/0/", j):
                j = block.index("\n", j) + 1
            block = block[:j] + f'{at[0]}:{at[1]}/0/custom_data_3 = "grass"\n' + block[j:]
            add_type += 1
        elif at not in have:
            new.append(f'{at[0]}:{at[1]}/0 = 0\n{at[0]}:{at[1]}/0/custom_data_2 = true\n'
                       f'{at[0]}:{at[1]}/0/custom_data_3 = "grass"\n')
    block = block.rstrip("\n") + "\n" + "".join(new)
    return text[:a] + block + text[b:], add_type, len(new)


def swap_textures(text, res):
    n = 0
    for name in ("terrain_atlas.png", "decor_atlas.png"):
        text, k = re.subn(r'(\[ext_resource type="Texture2D")( uid="[^"]*")?( path=")res://[^"]*/%s(")' % re.escape(name),
                          lambda m: f'{m.group(1)}{m.group(3)}{res}/{name}{m.group(4)}', text)
        n += k
    return text, n


def main():
    here = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("kitdir")
    ap.add_argument("scene")
    ap.add_argument("--out")
    ap.add_argument("--res", default="res://assets/ensaio/entrega/terreno-splash")
    ap.add_argument("--old", default=str(here / "entrega/terreno-moss-agua/terrain_atlas.json"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--rio", action="store_true", help="experimento: troca o lago por um rio sinuoso")
    a = ap.parse_args()
    kit = Path(a.kitdir)
    meta = json.loads((kit / "terrain_atlas.json").read_text())
    dmeta = json.loads((kit / "decor_atlas.json").read_text())
    text = Path(a.scene).read_text()
    cells, head, _ = decode(text, "TerrainLayer")
    old = json.loads(Path(a.old).read_text())
    vtx, split = vertex_classes(cells, old, meta)
    if split:
        print("aviso:", split, "vértices com classes diferentes entre células vizinhas")
    if a.rio:
        vtx = river(vtx, a.seed)
        text, gone = clear_fence(text, vtx)
        print("rio: cercas removidas da água:", gone)
    corner_map, info = paint(cells, vtx, a.seed)
    text, typed, new = patch_tileset(text, meta)
    idx = tile_index(meta, defined_tiles(text))
    out = collections.OrderedDict()
    for (x, y), (src, _, _, alt) in cells.items():
        at = choose(corner_map[(x, y)], idx, x, y)
        out[(x, y)] = (src, at[0], at[1], alt)
    text = encode(text, "TerrainLayer", head, out)
    dcells, dhead, _ = decode(text, "DecorLayer")
    dnew = decor(cells, corner_map, dmeta, info, a.seed)
    text = encode(text, "DecorLayer", dhead, dnew)
    text, swapped = swap_textures(text, a.res)
    Path(a.out or a.scene).write_text(text)
    count = collections.Counter()
    for cs in corner_map.values():
        s = set(cs)
        count[s.pop() if len(s) == 1 else "transição"] += 1
    print("células:", dict(count))
    print(f"decoração: {len(dcells)} -> {len(dnew)}; tiles marcados grass: {typed}; tiles novos: {new}; "
          f"texturas trocadas: {swapped}")


if __name__ == "__main__":
    main()
