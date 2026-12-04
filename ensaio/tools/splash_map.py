"""Renderiza a TerrainLayer e a DecorLayer do jogo.tscn com um atlas trocado.

Uso: python splash_map.py <jogo.tscn> <kitdir> <out.png> [--crop x0,y0,x1,y1] [--scale 2] [--stats]

<kitdir> tem terrain_atlas.png e decor_atlas.png no layout que o jogo usa
(entrega/terreno-moss-agua + entrega/terreno-agua). O traçado vem do
`tile_map_data` da cena; nada é repintado.
"""
import argparse
import base64
import collections
import re
import struct
from pathlib import Path

from PIL import Image


def layer_cells(scene_text, node):
    m = re.search(r'\[node name="%s" type="TileMapLayer".*?tile_map_data = PackedByteArray\("([^"]+)"\)' % node,
                  scene_text, re.S)
    raw = base64.b64decode(m.group(1))
    cells = {}
    for o in range(2, len(raw) - 11, 12):
        x, y, src, ax, ay, alt = struct.unpack_from("<hhHHHH", raw, o)
        cells[(x, y)] = (src, ax, ay)
    return cells


def tile(atlas, ax, ay, cache={}):
    k = (id(atlas), ax, ay)
    if k not in cache:
        cache[k] = atlas.crop((ax * 32, ay * 32, ax * 32 + 32, ay * 32 + 32))
    return cache[k]


def render(scene_path, kitdir, decor=True):
    text = Path(scene_path).read_text()
    kitdir = Path(kitdir)
    terrain = layer_cells(text, "TerrainLayer")
    atlas = Image.open(kitdir / "terrain_atlas.png").convert("RGBA")
    layers = [(terrain, atlas)]
    if decor and (kitdir / "decor_atlas.png").exists():
        layers.append((layer_cells(text, "DecorLayer"), Image.open(kitdir / "decor_atlas.png").convert("RGBA")))
    xs = [(x - y) * 16 for x, y in terrain]
    ys = [(x + y) * 8 for x, y in terrain]
    x0, y0 = min(xs), min(ys)
    out = Image.new("RGBA", (max(xs) - x0 + 32, max(ys) - y0 + 32), (20, 18, 28, 255))
    for cells, at in layers:
        for (x, y), (src, ax, ay) in sorted(cells.items(), key=lambda kv: (kv[0][0] + kv[0][1], kv[0][0])):
            # centro da célula em (16 + (x-y)*16, 8 + (x+y)*8); a célula 32x32 é desenhada em centro - 16
            px, py = (x - y) * 16 - x0, (x + y) * 8 - 8 - y0
            out.alpha_composite(tile(at, ax, ay), (px, max(py, 0)) if py >= 0 else (px, 0))
    return out, terrain


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene")
    ap.add_argument("kitdir")
    ap.add_argument("out")
    ap.add_argument("--crop")
    ap.add_argument("--scale", type=int, default=1)
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    im, terrain = render(a.scene, a.kitdir)
    if a.stats:
        rows = collections.Counter(ay for _, _, ay in terrain.values())
        print("células:", len(terrain), "por linha do atlas:", sorted(rows.items()))
        print("tamanho:", im.size)
    if a.crop:
        im = im.crop(tuple(int(v) for v in a.crop.split(",")))
    if a.scale != 1:
        im = im.resize((im.width * a.scale, im.height * a.scale), Image.NEAREST)
    im.save(a.out)


if __name__ == "__main__":
    main()
