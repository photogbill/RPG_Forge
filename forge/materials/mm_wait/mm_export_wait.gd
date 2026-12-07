extends Node
# Material Maker starts its rendering device on a background thread and its
# command-line export does not wait for it, so the export can touch a device
# that does not exist yet and crash. Run this scene in place of the main scene:
# it waits until the device exists, then hands over to Material Maker's own
# command-line code (res://parse_args.tscn) unchanged.

const WAIT_MS := 60000

func _ready() -> void:
	var t0 := Time.get_ticks_msec()
	var renderer = get_node_or_null("/root/mm_renderer")
	if renderer == null:
		print("mm_wait: no mm_renderer autoload; handing over at once")
	else:
		while renderer.get("rendering_device") == null:
			if Time.get_ticks_msec() - t0 > WAIT_MS:
				print("mm_wait: rendering device never appeared after %d ms" % WAIT_MS)
				get_tree().quit(4)
				return
			await get_tree().process_frame
	for i in 3:
		await get_tree().process_frame
	print("mm_wait: rendering device ready after %d ms" % (Time.get_ticks_msec() - t0))
	add_child(load("res://parse_args.tscn").instantiate())
