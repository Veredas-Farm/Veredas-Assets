extends SceneTree
# Prints do jogo: meio-dia, câmera do jogador em alguns pontos do mapa.
func _initialize() -> void:
	change_scene_to_file("res://scenes/mundo/jogo.tscn")
	_run()

func _run() -> void:
	for i in 40:
		await process_frame
	var w := current_scene
	var dn := w.get_node("CicloDiaNoite")
	dn.definir_horario(12, 0)
	dn.pausado = true
	var player: Node2D = w.get_node("Player")
	var layer: TileMapLayer = w.get_node("MapLayers/TerrainLayer")
	var spots := {"casa": player.global_position}
	var args := OS.get_cmdline_user_args()
	for a in args:
		var p := a.split("=")
		var c := p[1].split(",")
		spots[p[0]] = layer.to_global(layer.map_to_local(Vector2i(int(c[0]), int(c[1]))))
	print("zoom ", w.get_node("Player/Camera2D").zoom, " flora ", w.get_node("Flora").get_child_count())
	var counts := {}
	for n in w.get_node("Flora").get_children():
		var id = n.get("node_id")
		counts[id] = counts.get(id, 0) + 1
	print("flora por id ", counts)
	for name in spots:
		player.global_position = spots[name]
		for i in 12:
			await process_frame
		root.get_texture().get_image().save_png("res://shots/%s.png" % name)
	quit()
