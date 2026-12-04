"""The pack downloader (forge/fetch.py), against a stand-in of both sites' APIs on this machine — never the real ones.
Plans download nothing; a run fetches, checks, unzips safely, lands on the shelf with LICENCE.txt, carries on after a
stop, skips what is already there, refuses a bad checksum and a zip that reaches outside its folder, and writes credits."""
from __future__ import annotations

import hashlib
import io
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from forge import fetch, library


def _zip(files: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
    return b.getvalue()


@pytest.fixture
def site():
    """Poly Haven's /assets, /categories, /files and ambientCG's /assets (v3), plus the files they point at."""
    blobs = {"/dl/brick_diffuse_1k.png": b"colour" * 50, "/dl/brick_nor_1k.png": b"normal" * 50,
             "/dl/brick_rough_1k.png": b"rough" * 50, "/dl/sky_1k.hdr": b"hdr" * 99,
             "/dl/Concrete049_1K-PNG.zip": _zip({"Concrete049_1K-PNG_Color.png": b"c", "Concrete049_1K-PNG_NormalGL.png": b"n"}),
             "/dl/Evil_1K-PNG.zip": _zip({"../../escape.txt": b"x"})}
    bad_md5 = {"count": 0}
    state = {"ua": set(), "hits": []}

    def md5(p):
        return hashlib.md5(blobs[p]).hexdigest()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body: bytes, code=200, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            state["ua"].add(self.headers.get("User-Agent"))
            state["hits"].append(self.path)
            base = f"http://127.0.0.1:{self.server.server_port}"
            p = self.path
            if p.startswith("/ph/categories/textures"):
                return self._send(json.dumps({"all": 2, "wall": 1, "floor": 1}).encode())
            if p.startswith("/ph/assets"):
                d = {"brick_wall": {"name": "Brick Wall", "tags": ["brick", "red"], "categories": ["wall"], "type": 1, "download_count": 9},
                     "wood_floor": {"name": "Wood Floor", "tags": ["wood"], "categories": ["floor"], "type": 1, "download_count": 5}}
                if "c=wall" in p:
                    d = {"brick_wall": d["brick_wall"]}
                return self._send(json.dumps(d).encode())
            if p.startswith("/ph/info/brick_wall"):
                return self._send(json.dumps({"name": "Brick Wall", "type": 1, "tags": ["brick"], "categories": ["wall"]}).encode())
            if p.startswith("/ph/files/brick_wall"):
                f = {"Diffuse": {"1k": {"png": {"url": base + "/dl/brick_diffuse_1k.png", "md5": md5("/dl/brick_diffuse_1k.png"), "size": 300}}},
                     "nor_gl": {"1k": {"png": {"url": base + "/dl/brick_nor_1k.png", "md5": md5("/dl/brick_nor_1k.png"), "size": 300}}},
                     "Rough": {"1k": {"png": {"url": base + "/dl/brick_rough_1k.png",
                                              "md5": "0" * 32 if state.get("bad") else md5("/dl/brick_rough_1k.png"), "size": 250}}}}
                return self._send(json.dumps(f).encode())
            if p.startswith("/ph/files/wood_floor"):
                return self._send(json.dumps({"Diffuse": {"2k": {}}}).encode())
            if p.startswith("/acg/assets"):
                assets = [{"id": "Concrete049", "title": "Concrete 049", "tags": ["concrete"],
                           "downloads": [{"attributes": "1K-PNG", "extension": "zip", "url": base + "/dl/Concrete049_1K-PNG.zip",
                                          "size": len(blobs["/dl/Concrete049_1K-PNG.zip"])},
                                         {"attributes": "2K-PNG", "extension": "zip", "url": base + "/dl/none.zip", "size": 9}]},
                          {"id": "Evil", "title": "Evil", "tags": [],
                           "downloads": [{"attributes": "1K-PNG", "url": base + "/dl/Evil_1K-PNG.zip", "size": len(blobs["/dl/Evil_1K-PNG.zip"])}]}]
                if "q=zzznomatch" in p:                                  # the real site: compound words find nothing
                    assets = []
                return self._send(json.dumps({"totalResults": len(assets), "nextPageHttp": None, "assets": assets}).encode())
            if p in blobs:
                return self._send(blobs[p], ctype="application/octet-stream")
            return self._send(b"{}", 404)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{srv.server_port}"
    yield {"ph": base + "/ph", "acg": base + "/acg", "state": state}
    srv.shutdown()


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "PAUSE_S", 0)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    return {"paths": {"library": str(tmp_path / "library")}}


def test_a_plan_downloads_nothing_and_says_how_big(cfg, site):
    p = fetch.make_plan(cfg, "polyhaven", "texture", category="", words="", limit=10, res="1k", ph_api=site["ph"])
    st = {i["id"]: i for i in p["items"]}
    assert st["brick_wall"]["state"] == "wanted" and st["brick_wall"]["bytes"] == 850
    assert st["wood_floor"]["state"] == "no 1k files"
    assert not any("/dl/" in h for h in site["state"]["hits"])                 # nothing downloaded by a plan
    assert not (Path(cfg["paths"]["library"]) / "polyhaven").exists()


def test_a_run_lands_on_the_shelf_with_its_licence_and_is_not_fetched_twice(cfg, site):
    fetch.make_plan(cfg, "polyhaven", "texture", category="wall", limit=10, res="1k", name="walls", ph_api=site["ph"])
    r = fetch.run_plan(cfg, "walls", who="Tester", say=lambda *a: None)
    assert r["done"] == 1 and r["failed"] == 0
    folder = Path(cfg["paths"]["library"]) / "polyhaven" / "brick_wall"
    assert (folder / "brick_wall_colour_1k.png").exists() and (folder / "brick_wall_normal_1k.png").exists()
    assert "CC0" in (folder / "LICENCE.txt").read_text(encoding="utf-8")
    a = library.load(cfg)["assets"][0]
    assert a["source"] == "polyhaven" and a["res"] == "1k" and a["licence"] == "CC0"
    p2 = fetch.make_plan(cfg, "polyhaven", "texture", category="wall", limit=10, res="1k", name="again", ph_api=site["ph"])
    assert p2["items"][0]["state"] == "on the shelf"
    assert site["state"]["ua"] == {fetch.UA["User-Agent"]}                    # one User-Agent naming the tool, always


def test_a_bad_checksum_is_tried_again_then_refused_and_a_run_carries_on_later(cfg, site):
    site["state"]["bad"] = True
    fetch.make_plan(cfg, "polyhaven", "texture", category="wall", limit=10, res="1k", name="bad", ph_api=site["ph"])
    r = fetch.run_plan(cfg, "bad", say=lambda *a: None)
    assert r["failed"] == 1 and r["left"] == 1
    rough = [h for h in site["state"]["hits"] if h.endswith("brick_rough_1k.png")]
    assert len(rough) == fetch.TRIES
    assert not (Path(cfg["paths"]["library"]) / "polyhaven" / "brick_wall" / "brick_wall_roughness_1k.png").exists()
    # the site is mended: the same plan run again fetches what is left (its saved checksum is the old one: plan again)
    site["state"]["bad"] = False
    fetch.make_plan(cfg, "polyhaven", "texture", category="wall", limit=10, res="1k", name="bad", ph_api=site["ph"])
    assert fetch.run_plan(cfg, "bad", say=lambda *a: None)["done"] == 1


def test_ambientcg_zips_unpack_safely_and_a_zip_that_reaches_out_is_refused(cfg, site, tmp_path):
    p = fetch.make_plan(cfg, "ambientcg", "material", words="concrete", limit=10, res="1K", fmt="PNG", name="acg", acg_api=site["acg"])
    assert {i["id"]: i["state"] for i in p["items"]} == {"Concrete049": "wanted", "Evil": "wanted"}
    r = fetch.run_plan(cfg, "acg", say=lambda *a: None)
    assert r["done"] == 1 and r["failed"] == 1
    folder = Path(cfg["paths"]["library"]) / "ambientcg" / "Concrete049"
    assert (folder / "Concrete049_1K-PNG_Color.png").exists() and not list(folder.glob("*.zip"))
    assert not (tmp_path / "escape.txt").exists() and not (Path(cfg["paths"]["library"]) / "escape.txt").exists()
    assert "outside its folder" in json.loads(fetch._plan_path(cfg, "acg").read_text())["items"][1]["why"]


def test_ambientcg_picks_the_asked_size_and_format():
    d = [{"attributes": "2K-JPG", "url": "j"}, {"attributes": "2K-PNG", "url": "p"}, {"attributes": "4K-PNG", "url": "q"}]
    assert fetch.acg_pick(d, "2K", "PNG")["url"] == "p"
    assert fetch.acg_pick(d, "2k", "exr")["url"] in ("j", "p")              # same size, another format
    assert fetch.acg_pick(d, "8K", "PNG") is None


def test_stop_file_and_disk_guard(cfg, site, monkeypatch):
    fetch.make_plan(cfg, "polyhaven", "texture", category="wall", limit=10, res="1k", name="s", ph_api=site["ph"])
    stop = fetch.fetch_dir(cfg) / "STOP"
    stop.write_text("")
    assert fetch.run_plan(cfg, "s", say=lambda *a: None)["done"] == 0
    stop.unlink()
    monkeypatch.setattr(fetch, "free_gb", lambda p: 5.0)
    with pytest.raises(fetch.FetchError, match="refused"):
        fetch.run_plan(cfg, "s", say=lambda *a: None)


def test_a_list_file_and_the_credits(cfg, site, tmp_path):
    lst = tmp_path / "pack.json"
    lst.write_text(json.dumps([{"source": "polyhaven", "id": "brick_wall"}, {"source": "ambientcg", "id": "Concrete049"}]))
    plans = fetch.plan_from_list(cfg, lst, res="1k", ph_api=site["ph"], acg_api=site["acg"])
    assert [p["source"] for p in plans] == ["polyhaven", "ambientcg"]
    for p in plans:
        fetch.run_plan(cfg, p["name"], say=lambda *a: None)
    out = fetch.credits(cfg, tmp_path / "CREDITS.md")
    text = out.read_text(encoding="utf-8")
    assert "Poly Haven (polyhaven.com), CC0" in text and "ambientCG (ambientcg.com), CC0" in text
    assert "Brick Wall" in text and "Concrete 049" in text


def test_the_questions_end_in_a_plan_and_ask_before_downloading(cfg, site, monkeypatch):
    monkeypatch.setattr(fetch, "POLYHAVEN_API", site["ph"])
    monkeypatch.setattr(fetch, "ph_categories", lambda kind="texture", api=None: {"all": 1, "wall": 1})
    real = fetch.make_plan
    monkeypatch.setattr(fetch, "make_plan", lambda c, *a, **k: real(cfg, *a, **{**k, "ph_api": site["ph"]}))
    answers = iter(["3", "1", "1", "wall", "", "5", "1k", "n"])
    said = []
    assert fetch.ask(cfg, inp=lambda q: next(answers), say=said.append) == 0
    assert any("1 to fetch" in s for s in said) and any("Not downloaded" in s for s in said)
    assert not (Path(cfg["paths"]["library"]) / "polyhaven").exists()


def test_the_downloader_names_no_game():
    text = (Path(fetch.__file__)).read_text(encoding="utf-8").lower()
    assert all(w not in text for w in ("turing", "linden", "sarah"))


def test_everything_on_a_needs_list_is_planned_once_in_order_then_fetched(cfg, site, tmp_path):
    needs = tmp_path / "needs.json"
    needs.write_text(json.dumps({"entries": [
        {"label": "walls first", "source": "polyhaven", "kind": "texture", "category": "wall", "limit": 0, "res": "1k"},
        {"label": "then all", "source": "polyhaven", "kind": "texture", "limit": 0, "res": "1k"},
        {"label": "concrete", "source": "ambientcg", "kind": "material", "words": "concrete", "limit": 1, "res": "1K"}]}))
    said = []
    o = fetch.plan_needs(cfg, needs, say=said.append, ph_api=site["ph"], acg_api=site["acg"])
    assert [n.split("_", 2)[1] for n in o["plans"]] == ["01", "02", "03"]
    second = json.loads(fetch._plan_path(cfg, o["plans"][1]).read_text())
    assert {i["id"]: i["state"] for i in second["items"]}["brick_wall"] == "in an earlier plan"   # fetched once only
    assert o["assets"] == 2 and not any("/dl/" in h for h in site["state"]["hits"])            # planning fetched nothing
    r = fetch.run_needs(cfg, say=said.append)
    assert r["done"] == 2
    assert (Path(cfg["paths"]["library"]) / "polyhaven" / "brick_wall").exists()
    assert (Path(cfg["paths"]["library"]) / "ambientcg" / "Concrete049").exists()


def test_the_forge_default_needs_list_names_no_game():
    d = json.loads((Path(fetch.__file__).parent / "fetch_needs_default.json").read_text(encoding="utf-8"))
    assert d["entries"] and all(e["source"] in ("polyhaven", "ambientcg") for e in d["entries"])
    text = json.dumps(d).lower()
    assert all(w not in text for w in ("turing", "linden", "sarah"))


def test_the_first_question_offers_everything_and_plans_before_asking(cfg, site, monkeypatch, tmp_path):
    needs = tmp_path / "needs.json"
    needs.write_text(json.dumps({"entries": [{"label": "walls", "source": "polyhaven", "kind": "texture", "category": "wall", "res": "1k"}]}))
    monkeypatch.setattr(fetch, "needs_path", lambda c=None: needs)
    real = fetch.plan_needs
    monkeypatch.setattr(fetch, "plan_needs", lambda c, *a, **k: real(cfg, needs, say=k.get("say", print), ph_api=site["ph"]))
    answers = iter(["1", "n"])
    said = []
    assert fetch.ask(cfg, inp=lambda q: next(answers), say=said.append) == 0
    assert any("All of it: 1 assets" in s for s in said) and any("Not downloaded" in s for s in said)
    assert not (Path(cfg["paths"]["library"]) / "polyhaven").exists()


def test_planning_the_needs_from_the_command_line_ends_well_and_an_empty_entry_is_named(cfg, site, monkeypatch, tmp_path):
    needs = tmp_path / "needs.json"
    needs.write_text(json.dumps({"entries": [
        {"label": "nothing here", "source": "ambientcg", "kind": "material", "words": "zzznomatch", "limit": 4, "res": "1K"}]}))
    said = []
    real = fetch.plan_needs
    monkeypatch.setattr(fetch, "plan_needs", lambda c, path=None, **k: real(cfg, needs, say=said.append, acg_api=site["acg"]))
    assert fetch.main(["needs", "--file", str(needs)]) == 0          # was falling through to the help text and 2
    assert any("nothing on the site matched" in s for s in said)
