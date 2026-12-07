"""BUILD 135 Part 2 — a model's colour map packed back bigger, the mesh untouched."""
from __future__ import annotations

import numpy as np
from PIL import Image

from forge.threed import texup
from forge.threed.meshio import Glb


def _glb(path):
    g = Glb.new()
    ti = g.add_image(Image.new("RGB", (32, 16), (120, 60, 30)))
    P = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]], float)
    F = np.array([[0, 1, 2], [0, 2, 3]])
    UV = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    g.add_mesh_node(P, F, UV, {"pbrMetallicRoughness": {"baseColorTexture": {"index": ti}}}, "thing")
    g.save(path)
    return path, ti


def test_a_bigger_copy_is_packed_and_the_mesh_kept(tmp_path):
    src, ti = _glb(tmp_path / "a.glb")
    assert texup.colour_maps(Glb.load(src)) == [ti]
    notes = texup.pack(src, tmp_path / "b.glb", {ti: Image.new("RGB", (64, 32), (121, 61, 31))})
    g = Glb.load(tmp_path / "b.glb")
    assert g.texture_image(g.j["materials"][0], "baseColorTexture").size == (64, 32) and "32x16 -> 64x32" in notes[0]
    assert len(g.mesh()["F"]) == 2


def test_not_bigger_or_another_shape_is_left_out(tmp_path):
    src, ti = _glb(tmp_path / "a.glb")
    n1 = texup.pack(src, tmp_path / "b.glb", {ti: Image.new("RGB", (32, 16))})
    n2 = texup.pack(src, tmp_path / "c.glb", {ti: Image.new("RGB", (64, 64))})
    assert "left out" in n1[0] and "left out" in n2[0]
    g = Glb.load(tmp_path / "c.glb")
    assert g.texture_image(g.j["materials"][0], "baseColorTexture").size == (32, 16)
