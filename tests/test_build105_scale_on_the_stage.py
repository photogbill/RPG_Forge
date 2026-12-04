"""BUILD 105 (Claude Opus, Stage lane of BUILD 117, 2026-11-27): the dresser's scale reaches the stage's things."""
import json
from pathlib import Path

from forge.threed import place


def test_scale_is_carried_to_the_stage(tmp_path: Path):
    plan = {"id": "p", "things": []}
    pp = tmp_path / "p.place.json"
    pp.write_text(json.dumps(plan), encoding="utf-8")
    items = [{"id": "dz_001", "model": "lm_arborvitae_one", "at": [1.0, 2.0], "box_m": [1.0, 1.0], "scale": 0.93},
             {"id": "dz_002", "model": "lm_hosta_clump", "at": [3.0, 2.0], "box_m": [0.6, 0.6]}]
    (tmp_path / "p.dressing_out.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    out = place.with_dressing_out(plan, pp)
    by = {t["id"]: t for t in out["things"]}
    assert by["dz_001"]["scale"] == 0.93
    assert "scale" not in by["dz_002"]
