"""Leva os objetos do lote `s01` (já reduzidos por `objects/pipeline.py`) para o jogo.

Uso: python splash_objetos.py <outdir> [--repo <Veredas-Farm>] [--res res://...]

Rodar depois de `splash_flora.py`: `arbusto.png` e `arbusto_florido.png` são
substituídos pelas moitas novas, na mesma tela de 32x32 (as cenas do jogo não mudam).

Com `--repo`, grava a cena e o `WorldNodeResource` de cada objeto novo em
`scenes/natureza/` e `data/environment/worldnode/`. O gerador de mundo lê a pasta
inteira, então o `.tres` basta para o objeto nascer no mapa.
"""
import argparse
import json
from pathlib import Path

from PIL import Image

SRC = Path(__file__).resolve().parents[1] / "objects/out/splash"

# sprites que já existem no jogo: destino -> (origem, tela)
TROCA = {
    "arbusto.png": ("30x26/o-moita-laranja-1831013811.box.png", (32, 32)),
    "arbusto_florido.png": ("30x26/o-moita-amarela-2839304119.box.png", (32, 32)),
}
PE = 28  # linha do pé na tela de 32x32, igual à dos arbustos antigos

WOOD = ("uid://chvmcfptfcwog", "res://data/items/material/wood.tres")
GRASS = ("uid://vdu1wgon20sj", "res://data/items/crops/grass.tres")
STONE = ("uid://brb6br4o80bdv", "res://data/items/material/stone.tres")
AXE, PICKAXE, MACHETE = 3, 4, 6

# id -> origem, nome, corpo (None = atravessável, senão raio da colisão no pé),
#       vida, ferramenta, (item, quantidade), quantidade no mapa
NOVOS = {
    "capim_dourado": ("30x26/o-capim-dourado-3122981447.box.png", "Capim Dourado", None, 1.0, MACHETE, (GRASS, 2), 90),
    "arbusto_oliva": ("40x36/o-arbusto-oliva-413651589.box.png", "Arbusto do Cerrado", None, 1.0, MACHETE, (GRASS, 3), 40),
    "cupinzeiro": ("30x36/o-cupinzeiro-2370260438.box.png", "Cupinzeiro", 9.0, 4.0, PICKAXE, (STONE, 1), 15),
    "arvore_torta": ("72x88/o-arvore-torta-3224643749.box.png", "Árvore Torta", 7.0, 6.0, AXE, (WOOD, 4), 25),
    "arvore_seca_pe": ("72x88/o-arvore-seca-2547033448.box.png", "Árvore Seca", 7.0, 5.0, AXE, (WOOD, 3), 10),
}

SCENE = """[gd_scene format=3]

[ext_resource type="Script" uid="uid://ch8f6fpjcdv5n" path="res://scripts/entities/nature/world_node_entity.gd" id="1_script"]
[ext_resource type="Texture2D" path="{res}/{id}.png" id="2_tex"]

[sub_resource type="CircleShape2D" id="CircleShape2D_pe"]
radius = {radius}

[node name="{node}" type="{body}"]
y_sort_enabled = true
texture_filter = 1
script = ExtResource("1_script")
node_id = &"{id}"

[node name="Sprite2D" type="Sprite2D" parent="."]
position = Vector2({dx}, {dy})
texture = ExtResource("2_tex")

[node name="CollisionShape2D" type="CollisionShape2D" parent="."]
position = Vector2(0, {cy})
shape = SubResource("CircleShape2D_pe")
"""

RES = """[gd_resource type="Resource" script_class="WorldNodeResource" format=3]

[ext_resource type="Script" uid="uid://pujrss7awem2" path="res://scripts/resources/items/item_resource.gd" id="1_item"]
[ext_resource type="Script" uid="uid://dcd01n412snp2" path="res://scripts/resources/world/world_node_resource.gd" id="2_node"]
[ext_resource type="Resource" uid="{loot_uid}" path="{loot_path}" id="3_loot"]
[ext_resource type="PackedScene" path="res://scenes/natureza/{id}.tscn" id="4_scene"]

[resource]
script = ExtResource("2_node")
id = &"{id}"
display_name = "{name}"
scene = ExtResource("4_scene")
max_hp = {hp}
required_tool = {tool}
destroy_loot = Dictionary[ExtResource("1_item"), int]({{
ExtResource("3_loot"): {qty}
}})
spawn_count = {count}
metadata/_custom_type_script = "uid://dcd01n412snp2"
"""


def crop(path):
    """Sprite recortado e o x do pé (âncora do pipeline) dentro do recorte."""
    im = Image.open(SRC / path).convert("RGBA")
    box = im.getbbox()
    anchor = json.loads((SRC / path).with_suffix(".json").read_text())["anchor"]
    return im.crop(box), anchor[0] - box[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--repo")
    ap.add_argument("--res", default="res://assets/ensaio/entrega/flora-splash")
    a = ap.parse_args()
    out = Path(a.outdir)
    for name, (src, size) in TROCA.items():
        im, _ = crop(src)
        im.thumbnail((size[0], PE), Image.Resampling.NEAREST)
        canvas = Image.new("RGBA", size)
        canvas.alpha_composite(im, ((size[0] - im.width) // 2, PE - im.height))
        canvas.save(out / name)
        print(name, im.size)
    for oid, (src, name, radius, hp, tool, (loot, qty), count) in NOVOS.items():
        im, foot = crop(src)
        im.save(out / f"{oid}.png")
        print(f"{oid}.png", im.size)
        if not a.repo:
            continue
        solid = radius is not None
        scene = SCENE.format(
            res=a.res, id=oid, node="".join(p.title() for p in oid.split("_")),
            body="StaticBody2D" if solid else "Area2D", radius=radius or 10.0,
            dx=round(im.width / 2 - foot), dy=-(im.height // 2 - 3), cy=-2 if solid else -6)
        Path(a.repo, "scenes/natureza", f"{oid}.tscn").write_text(scene)
        Path(a.repo, "data/environment/worldnode", f"{oid}.tres").write_text(RES.format(
            id=oid, name=name, hp=hp, tool=tool, loot_uid=loot[0], loot_path=loot[1], qty=qty, count=count))


if __name__ == "__main__":
    main()
