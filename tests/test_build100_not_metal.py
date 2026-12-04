"""BUILD 100: false metal put right — a model whose words name no metal loses its metalness; one that names a metal is left."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from forge.threed import not_metal
from forge.threed.meshio import Glb

sys.path.insert(0, str(Path(__file__).parent))
from test_world_build39 import box_mesh, save  # noqa: E402


def _slab(tmp_path, metal=230):
    P, F = box_mesh((1.0, 0.5, 0.8), sub=4)
    uv = np.c_[(P[:, 0] - P[:, 0].min()) / np.ptp(P[:, 0]), 1 - (P[:, 1] - P[:, 1].min()) / np.ptp(P[:, 1])]
    tex = np.full((32, 32, 3), 120, np.uint8)
    mr = np.zeros((32, 32, 3), np.uint8)
    mr[..., 1] = 170
    mr[..., 2] = metal
    mat = {"pbrMetallicRoughness": {"metallicFactor": 1.0, "roughnessFactor": 1.0}}
    return save(tmp_path / "slab.glb", [(P, F)], mat, uv,
                {"baseColorTexture": Image.fromarray(tex), "metallicRoughnessTexture": Image.fromarray(mr)})


def test_a_corduroy_couch_is_not_metal(tmp_path):
    src = _slab(tmp_path)
    assert not_metal.metal_share(Glb.load(src)) > 0.9
    r = not_metal.fix(src, tmp_path / "out.glb", "A single long 1980s camel-back sofa in faded olive corduroy")
    assert r["changed"] and r["after"] == 0.0
    g = Glb.load(tmp_path / "out.glb")
    mat = g.mesh()["materials"][0]
    rough = np.asarray(g.texture_image(mat, "metallicRoughnessTexture").convert("RGB"))[..., 1]
    assert int(rough.mean()) == 170                       # roughness kept


def test_a_brass_lamp_is_left_for_a_person(tmp_path):
    src = _slab(tmp_path)
    r = not_metal.fix(src, tmp_path / "out.glb", "A single tall brass floor lamp with a pleated shade")
    assert not r["changed"] and "brass" in r["why"]
    assert not (tmp_path / "out.glb").exists()


def test_words_split_on_hyphens_and_no_words_means_a_person():
    assert "aluminium" in not_metal.names_metal("four dark wrought-aluminium chairs")
    assert "cast-iron" in not_metal.names_metal("a cast-iron hand pump")
    assert not_metal.names_metal("") == ["(no words to go by)"]
    assert not_metal.names_metal("A single oxblood leather wingback armchair") == []
