"""BUILD 137: Material Maker's command-line export waits for the rendering device (override.cfg + a waiting scene)."""
from pathlib import Path

from forge.materials import mm


def test_ensure_wait_writes_once_and_keeps_it(tmp_path):
    exe = tmp_path / "material_maker"
    exe.write_text("")
    assert "wrote override.cfg" in mm.ensure_wait(exe)
    text = (tmp_path / "override.cfg").read_text(encoding="utf-8")
    assert "[application]" in text and 'run/main_scene="' in text and "mm_export_wait.tscn" in text
    assert mm.ensure_wait(exe) == ""                                   # already so: nothing to do


def test_ensure_wait_leaves_someone_elses_override_alone(tmp_path):
    exe = tmp_path / "material_maker"
    exe.write_text("")
    (tmp_path / "override.cfg").write_text("[display]\nwindow/size/mode=2\n", encoding="utf-8")
    assert "left alone" in mm.ensure_wait(exe)
    assert (tmp_path / "override.cfg").read_text(encoding="utf-8").startswith("[display]")


def test_ensure_wait_needs_the_scene(tmp_path):
    exe = tmp_path / "material_maker"
    exe.write_text("")
    assert "missing" in mm.ensure_wait(exe, tmp_path / "nope.tscn")
    assert not (tmp_path / "override.cfg").exists()


def test_the_waiting_scene_hands_over_to_the_programs_own_parser():
    scene = mm.WAIT_SCENE.read_text(encoding="utf-8")
    assert 'path="mm_export_wait.gd"' in scene and "script = ExtResource" in scene
    gd = (mm.WAIT_SCENE.parent / "mm_export_wait.gd").read_text(encoding="utf-8")
    assert "rendering_device" in gd and "res://parse_args.tscn" in gd and "quit(4)" in gd
