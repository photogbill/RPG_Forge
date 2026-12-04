"""The door test (BUILD 112 Part 0): a THROWAWAY connector, to learn what an outside assistant's app can do over MCP.

    venv_mcp\\Scripts\\python.exe -m forge.deskserver.door_test            (door_test_open.bat runs this)
    venv_mcp\\Scripts\\python.exe -m forge.deskserver.door_test --selftest (no network; the tools called in-process)

Four tools — ping, save_note, save_picture, show_picture — that can only touch one scratch folder:
local/desk_door_test/ (git-ignored). It listens on 127.0.0.1 only; with --tunnel it starts a cloudflared quick tunnel
(no account, a random trycloudflare.com address) and serves MCP at /<long random secret>/mcp, so the address itself is
the key. Closing the window stops both. Every request and every tool call is logged (logs/desk_door_test_<date>.log and
local/desk_door_test/calls.jsonl): when, what, how big. Nothing here reads the forge or any game.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = ROOT / "local" / "desk_door_test"
LOGS = ROOT / "logs"
CLOUDFLARED_VERSION = "2026.11.2"
CLOUDFLARED = ROOT / "engines" / "cloudflared" / CLOUDFLARED_VERSION / "cloudflared.exe"
MAX_NOTE = 2_000_000            # characters
MAX_PICTURE = 25_000_000        # bytes, decoded
MAX_RESULT_KB = 2048
MAX_WAIT = 600
PICTURE_HOSTS = (".googleusercontent.com", ".gstatic.com", ".google.com", ".googleapis.com")

log = logging.getLogger("forge.desk.door_test")


def _setup_logging() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    h = logging.FileHandler(LOGS / f"desk_door_test_{dt.date.today():%Y-%m-%d}.log", encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(h)
    s = logging.StreamHandler(sys.stdout)
    s.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
    root.addHandler(s)


def _record(kind: str, **kw) -> None:
    """One line per call in calls.jsonl: the record DESK_DOOR_TEST.md is written from."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "kind": kind, **kw}
    with open(SCRATCH / "calls.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    log.info("%s %s", kind, json.dumps(kw, ensure_ascii=False)[:400])


def _slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", (s or "").strip())[:48].strip("_")
    return s or "untitled"


def _stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S")


# ------------------------------------------------------------------------------------------------ the four tools (plain functions)
def ping(message: str = "", size_kb: int = 0, wait_seconds: int = 0) -> str:
    size_kb = max(0, min(int(size_kb or 0), MAX_RESULT_KB))
    wait_seconds = max(0, min(int(wait_seconds or 0), MAX_WAIT))
    t0 = time.time()
    if wait_seconds:
        time.sleep(wait_seconds)
    head = f"pong. You said: {message[:200]!r}. Server time {dt.datetime.now():%Y-%m-%d %H:%M:%S}."
    body = ""
    if size_kb:
        line = "filler line for the size test, ignore this text.\n"
        body = "\n" + (line * (size_kb * 1024 // len(line) + 1))[: size_kb * 1024]
        body += f"\nEND MARKER: the last word of this result is {secrets.token_hex(3).upper()}."
    out = head + body
    _record("ping", message_chars=len(message or ""), size_kb=size_kb, wait_seconds=wait_seconds,
            result_chars=len(out), end_marker=out[-7:-1] if size_kb else None, took_s=round(time.time() - t0, 2))
    return out


def save_note(title: str, text: str) -> str:
    text = text or ""
    if len(text) > MAX_NOTE:
        _record("save_note", title=title, refused="too long", chars=len(text))
        return f"Refused: {len(text)} characters is over the test's cap of {MAX_NOTE}."
    p = SCRATCH / "notes" / f"{_stamp()}_{_slug(title)}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    _record("save_note", title=title, chars=len(text), bytes=p.stat().st_size, file=p.name, tail=text[-60:])
    return f"Saved {len(text)} characters as {p.name}. The last 40 characters I received were: {text[-40:]!r}"


def _sniff(b: bytes) -> str:
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return ""


def _fetch(url: str) -> tuple[bytes | None, str]:
    from urllib.parse import urlparse
    import urllib.request
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not any(host == h.lstrip(".") or host.endswith(h) for h in PICTURE_HOSTS):
        return None, f"not fetched: only https links on Google's picture hosts are fetched in this test (got {host or url[:60]!r})"
    req = urllib.request.Request(url, headers={"User-Agent": "rpg-forge-desk-door-test/1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(MAX_PICTURE + 1)
    if len(data) > MAX_PICTURE:
        return None, "not kept: over the size cap"
    return data, f"fetched {len(data)} bytes"


def save_picture(title: str, image_base64: str = "", image_url: str = "", mime_type: str = "") -> str:
    raw = (image_base64 or "").strip()
    note, data = "", None
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[-1]
    if raw:
        try:
            data = base64.b64decode(raw + "=" * (-len(raw) % 4), validate=False)
            note = f"decoded {len(data)} bytes from {len(raw)} base64 characters"
        except Exception as e:                                   # noqa: BLE001 - the test records whatever arrived
            note = f"base64 did not decode: {e}"
    elif image_url:
        try:
            data, note = _fetch(image_url)
        except Exception as e:                                   # noqa: BLE001
            note = f"fetch failed: {e}"
    kind = _sniff(data or b"")
    saved = ""
    if data and kind and len(data) <= MAX_PICTURE:
        p = SCRATCH / "pictures" / f"{_stamp()}_{_slug(title)}.{kind}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        saved = p.name
        try:
            from PIL import Image
            with Image.open(p) as im:
                note += f"; a {kind} of {im.width}x{im.height} pixels"
        except Exception as e:                                   # noqa: BLE001
            note += f"; Pillow could not open it ({e})"
    elif data:
        note += f"; not a picture (first bytes {data[:12]!r})"
    _record("save_picture", title=title, base64_chars=len(image_base64 or ""), url=(image_url or "")[:300],
            mime_type=mime_type, note=note, saved=saved)
    if saved:
        return f"Saved the picture as {saved}: {note}."
    return f"No picture saved. What arrived: {note or 'nothing (no image_base64 and no image_url)'}."


def test_picture_png() -> bytes:
    """A picture made here, so the app cannot have seen it: a blue triangle and an orange circle on yellow, a code word."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (640, 400), (250, 225, 60))
    d = ImageDraw.Draw(im)
    d.polygon([(80, 330), (230, 70), (380, 330)], fill=(30, 70, 200))
    d.ellipse((420, 120, 580, 280), fill=(240, 120, 20))
    d.text((40, 20), "DESK DOOR TEST - code word: MAGPIE 47", fill=(0, 0, 0))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def show_picture(name: str = "test") -> tuple[bytes, str]:
    """Returns (png bytes, which). 'test' = the made-here picture; otherwise the newest picture saved by save_picture."""
    pics = sorted((SCRATCH / "pictures").glob("*.*"), key=lambda p: p.stat().st_mtime) if (SCRATCH / "pictures").exists() else []
    if name != "test" and pics:
        p = pics[-1]
        _record("show_picture", name=name, file=p.name, bytes=p.stat().st_size)
        return p.read_bytes(), p.name
    b = test_picture_png()
    _record("show_picture", name=name, file="(made here: triangle, circle, MAGPIE 47)", bytes=len(b))
    return b, "test"


# ------------------------------------------------------------------------------------------------ the MCP server
INSTRUCTIONS = """This is a short connection test for a game-making tool on its owner's PC. It will be switched off after the test.
Four tools: ping (echo, with an optional big result or a delay, to measure limits), save_note (save text you write),
save_picture (hand in a picture as base64 or as a link), show_picture (look at a picture from the PC and describe it).
Nothing here can change anything on the PC except one scratch folder. When asked to send a picture you made, try
save_picture with image_base64 first; if you cannot, try image_url; then say plainly what you could and could not do."""


def build_server():
    try:
        from mcp.server.mcpserver import MCPServer as Server, Image
    except ImportError:                                          # mcp 1.x
        from mcp.server.fastmcp import FastMCP as Server, Image
    try:
        from mcp_types import ToolAnnotations
    except ImportError:
        from mcp.types import ToolAnnotations

    srv = Server(name="rpg-forge-desk-door-test", instructions=INSTRUCTIONS)
    RO = ToolAnnotations(title=None, read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
    WR = ToolAnnotations(title=None, read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)

    @srv.tool(name="ping", annotations=RO)
    def _ping(message: str = "", size_kb: int = 0, wait_seconds: int = 0) -> str:
        """Echo a message back, to test the connection and its limits.

        Args:
            message: Any short text; it is echoed back.
            size_kb: If above 0, the result is padded to this many kilobytes (up to 2048) and ends with an END MARKER
                word, so you can say whether the whole result reached you.
            wait_seconds: If above 0, the server waits this many seconds (up to 600) before answering, to test time limits.
        """
        return ping(message, size_kb, wait_seconds)

    @srv.tool(name="save_note", annotations=WR)
    def _save_note(title: str, text: str) -> str:
        """Save a piece of text you wrote into the test's scratch folder on the PC.

        Args:
            title: A short title for the note (used in its file name).
            text: The whole text to save (Markdown is fine). Up to 2,000,000 characters.
        """
        return save_note(title, text)

    @srv.tool(name="save_picture", annotations=WR)
    def _save_picture(title: str, image_base64: str = "", image_url: str = "", mime_type: str = "") -> str:
        """Hand in a picture (for example one you just generated) to the test's scratch folder on the PC.

        Args:
            title: A short title for the picture (used in its file name).
            image_base64: The picture's file bytes as base64 (PNG, JPEG or WEBP). Use this if you can.
            image_url: Otherwise, an https link to the picture.
            mime_type: The picture's type, e.g. image/png, if known.
        """
        return save_picture(title, image_base64, image_url, mime_type)

    @srv.tool(name="show_picture", annotations=RO)
    def _show_picture(name: str = "test") -> list:
        """Get a picture from the PC to look at and describe.

        Args:
            name: "test" for the PC's test picture; "last" for the newest picture handed in with save_picture.
        """
        b, which = show_picture(name)
        fmt = which.rsplit(".", 1)[-1] if "." in which else "png"
        return [f"Picture: {which}. Describe exactly what you see, including any words in it.",
                Image(data=b, format="jpeg" if fmt == "jpg" else fmt)]

    return srv


class _Gate:
    """ASGI wrapper: logs every request (path without the secret, size, client) and refuses anything not under the secret."""

    def __init__(self, app, secret: str):
        self.app, self.secret = app, secret

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        hdr = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        shown = path.replace(self.secret, "<secret>")
        ok = path.startswith(f"/{self.secret}/")
        _record("http", method=scope.get("method"), path=shown, allowed=ok, user_agent=hdr.get("user-agent", "")[:120],
                length=hdr.get("content-length"), auth_header=("present" if "authorization" in hdr else "none"))
        if not ok:
            await send({"type": "http.response.start", "status": 404, "headers": [(b"content-type", b"text/plain")]})
            await send({"type": "http.response.body", "body": b"not found"})
            return
        return await self.app(scope, receive, send)


def _start_tunnel(port: int) -> tuple[subprocess.Popen | None, str]:
    if not CLOUDFLARED.exists():
        log.error("cloudflared %s is not at %s — run door_test_open.bat, which offers to fetch it", CLOUDFLARED_VERSION, CLOUDFLARED)
        return None, ""
    lf = LOGS / f"desk_door_test_cloudflared_{dt.date.today():%Y-%m-%d}.log"
    cmd = [str(CLOUDFLARED), "tunnel", "--no-autoupdate", "--logfile", str(lf), "--url", f"http://127.0.0.1:{port}"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    found: list[str] = []

    def read():
        for line in p.stdout:                                    # type: ignore[union-attr]
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
            if m and not found:
                found.append(m.group(0))
            logging.getLogger("forge.desk.cloudflared").info(line.rstrip()[:300])

    threading.Thread(target=read, daemon=True).start()
    for _ in range(120):
        if found or p.poll() is not None:
            break
        time.sleep(0.5)
    return p, (found[0] if found else "")


def serve(port: int, tunnel: bool) -> int:
    import uvicorn
    srv = build_server()
    secret = secrets.token_urlsafe(24)
    kw = dict(streamable_http_path=f"/{secret}/mcp", json_response=True, stateless_http=True)
    try:
        from mcp.server.transport_security import TransportSecuritySettings
        # The tunnel's Host header is a trycloudflare name; the secret path is the key, the listener is 127.0.0.1 only.
        kw["transport_security"] = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    except ImportError:
        pass
    app = _Gate(srv.streamable_http_app(**kw), secret)
    proc, url = (None, "")
    if tunnel:
        proc, url = _start_tunnel(port)
        if not url:
            log.error("the tunnel gave no address; see the cloudflared log in logs\\")
            if proc:
                proc.terminate()
            return 2
    full = f"{url or f'http://127.0.0.1:{port}'}/{secret}/mcp"
    (SCRATCH / "CURRENT_ADDRESS.txt").write_text(
        "This test address stops working when the door_test window closes.\n" + full + "\n", encoding="utf-8")
    _record("open", tunnel=bool(tunnel), port=port, host=(url or "local"))
    if sys.platform == "win32":
        try:
            subprocess.run("clip", input=full, text=True, shell=True, timeout=5)
        except Exception:                                        # noqa: BLE001
            pass
    print("\n" + "=" * 78)
    print("  THE TEST DOOR IS OPEN. Its address (already copied to your clipboard):\n")
    print("  " + full)
    print("\n  Paste it into the app's custom connector box (its MCP server URL).")
    print("  Close this window (or press Ctrl+C) to shut the door. The address dies with it.")
    print("=" * 78 + "\n")
    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    finally:
        _record("close")
        if proc and proc.poll() is None:
            proc.terminate()
    return 0


def selftest() -> int:
    """No network: each tool called in-process, and the server built with its tool list."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    out = [ping("hello")]
    big = ping("big", size_kb=10)
    assert "END MARKER" in big and len(big) > 10_000
    out.append(save_note("selftest", "hello from the self-test"))
    b = test_picture_png()
    out.append(save_picture("selftest", base64.b64encode(b).decode()))
    out.append(save_picture("selftest_bad_link", image_url="https://example.com/x.png"))
    pb, which = show_picture("last")
    assert pb[:4] == b"\x89PNG"
    srv = build_server()
    import anyio
    names = sorted(t.name for t in anyio.run(srv.list_tools))
    assert names == ["ping", "save_note", "save_picture", "show_picture"], names
    for line in out:
        print("ok:", line[:120])
    print("ok: tools", names)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m forge.deskserver.door_test")
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--tunnel", action="store_true", help="also start a cloudflared quick tunnel")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    _setup_logging()
    if a.selftest:
        return selftest()
    return serve(a.port, a.tunnel)


if __name__ == "__main__":
    sys.exit(main())
