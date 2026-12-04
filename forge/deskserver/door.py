"""The desk's door to the internet (BUILD 112 Part 3) — opened only by the owner, shut by default.

    venv_mcp\\Scripts\\python.exe -m forge.deskserver.door --open     (desk_open.bat runs this)
    venv_mcp\\Scripts\\python.exe -m forge.deskserver.door --close    (desk_close.bat: asks the open door to shut)
    venv_mcp\\Scripts\\python.exe -m forge.deskserver.door --state    (open or shut, and since when)

The owner's choice (2026-11-26): a "moving link" — a cloudflared quick tunnel, no account, a new address each time it
opens. Behind it is the desk's own connector and nothing else: the desk_* tools of forge/deskserver/server.py, never the
forge's connector. The lock is the address itself: a new 32-byte random secret in the path every time it opens, so an
address from yesterday opens nothing. (The outside app connected without OAuth in Part 0; OAuth can be added on top later.)

- It listens on 127.0.0.1 only; the tunnel is the only way in, and it dies with the window.
- Every request is logged (method, path with the secret hidden, size, client), refused ones too: logs/desk_door_<date>.log
  and local/desk_door/calls.jsonl. Results are capped at 100 KB (server.py). At most CALLS_PER_MINUTE calls a minute.
- After it opens, it tries itself FROM OUTSIDE through the public address: a request without the secret must get 404,
  and reading a never-listed file must be refused. If either check fails, the door shuts itself.
- local/desk_door/state.json carries the state and a heartbeat (every 10 s); the forge's Desk shows open/shut from it.
  STOP in that folder (desk_close.bat) shuts it within a few seconds. A restart leaves it shut: nothing starts it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from ..desk import doorstate, seats
from . import server as deskserver

ROOT = seats.ROOT
DOOR = ROOT / "local" / "desk_door"
LOGS = ROOT / "logs"
CLOUDFLARED_VERSION = "2026.11.2"
CLOUDFLARED = ROOT / "engines" / "cloudflared" / CLOUDFLARED_VERSION / "cloudflared.exe"
CALLS_PER_MINUTE = 60
MAX_BODY = 4 * 1024 * 1024
HEARTBEAT_S = 10

log = logging.getLogger("forge.desk.door")


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _record(kind: str, **kw) -> None:
    DOOR.mkdir(parents=True, exist_ok=True)
    row = {"at": _now(), "kind": kind, **kw}
    with open(DOOR / "calls.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    log.info("%s %s", kind, json.dumps(kw, ensure_ascii=False)[:400])


def _write_state(d: dict) -> None:
    DOOR.mkdir(parents=True, exist_ok=True)
    tmp = DOOR / "state.json.tmp"
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(tmp, DOOR / "state.json")


def state(door: Path | None = None) -> dict:
    """{'open': bool, 'since', 'host', ...} — open only while the heartbeat is fresh (forge/desk/doorstate.py)."""
    return doorstate.state(door or DOOR)


class Gate:
    """ASGI wrapper: only /<secret>/mcp passes; every request logged; a calls-per-minute cap; a body-size cap."""

    def __init__(self, app, secret: str, per_minute: int = CALLS_PER_MINUTE):
        self.app, self.secret, self.per_minute = app, secret, per_minute
        self.times: deque = deque()
        self.lock = threading.Lock()

    async def _send(self, send, status: int, text: str):
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": text.encode()})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        hdr = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        ok = path == f"/{self.secret}/mcp" or path.startswith(f"/{self.secret}/mcp/")
        length = hdr.get("content-length")
        row = dict(method=scope.get("method"), path=path.replace(self.secret, "<secret>") if self.secret in path else path[:120],
                   allowed=ok, length=length, user_agent=hdr.get("user-agent", "")[:120])
        if not ok:
            _record("http", **row)
            return await self._send(send, 404, "not found")
        if length and length.isdigit() and int(length) > MAX_BODY:
            _record("http", refused="too big", **row)
            return await self._send(send, 413, "too big")
        with self.lock:
            t = time.time()
            while self.times and t - self.times[0] > 60:
                self.times.popleft()
            if len(self.times) >= self.per_minute:
                _record("http", refused="rate", **row)
                return await self._send(send, 429, "too many calls this minute")
            self.times.append(t)
        _record("http", **row)
        return await self.app(scope, receive, send)


def build_app(desk: deskserver.Desk, secret: str):
    srv = deskserver.build_server(desk)
    kw = dict(streamable_http_path=f"/{secret}/mcp", json_response=True, stateless_http=True)
    try:
        from mcp.server.transport_security import TransportSecuritySettings
        # The Host header is the tunnel's name; the listener is 127.0.0.1 and the path's secret is the key.
        kw["transport_security"] = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    except ImportError:
        pass
    return Gate(srv.streamable_http_app(**kw), secret)


REGISTERED = threading.Event()


def _start_tunnel(port: int) -> tuple[subprocess.Popen | None, str]:
    if not CLOUDFLARED.exists():
        log.error("cloudflared %s is not at %s (desk_open.bat fetches and checks it)", CLOUDFLARED_VERSION, CLOUDFLARED)
        return None, ""
    lf = LOGS / f"desk_door_cloudflared_{dt.date.today():%Y-%m-%d}.log"
    cmd = [str(CLOUDFLARED), "tunnel", "--no-autoupdate", "--logfile", str(lf), "--url", f"http://127.0.0.1:{port}"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    found: list[str] = []

    def read():
        for line in p.stdout:                                    # type: ignore[union-attr]
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
            if m and not found:
                found.append(m.group(0))
            if "Registered tunnel connection" in line:
                REGISTERED.set()
            logging.getLogger("forge.desk.cloudflared").info(line.rstrip()[:300])

    threading.Thread(target=read, daemon=True).start()
    for _ in range(120):
        if found or p.poll() is not None:
            break
        time.sleep(0.5)
    return p, (found[0] if found else "")


def resolve(host: str) -> tuple[str, str]:
    """(ip, how). This PC's own lookup first; if it can't see the name yet (Windows remembers a "no such name" for minutes,
    and a VPN's DNS may lag), ask Cloudflare's and then Google's DNS directly by IP, over HTTPS."""
    import socket
    try:
        return socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)[0][4][0], "this PC's DNS"
    except OSError:
        pass
    import urllib.request
    for url, who in ((f"https://1.1.1.1/dns-query?name={host}&type=A", "Cloudflare's DNS (1.1.1.1)"),
                     (f"https://8.8.8.8/resolve?name={host}&type=A", "Google's DNS (8.8.8.8)")):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/dns-json", "User-Agent": "desk-self-test"})
            with urllib.request.urlopen(req, timeout=10) as r:
                ans = [a["data"] for a in json.loads(r.read()).get("Answer") or [] if a.get("type") == 1]
            if ans:
                return ans[0], who
        except Exception:                                        # noqa: BLE001
            continue
    raise OSError(f"no DNS can see {host} yet")


def _request(base: str, path: str, body: dict | None, ip: str = "") -> tuple[int, str]:
    """One HTTP(S) request to base+path; for https, connect to ip (if given) while naming the host for TLS and Host."""
    import http.client
    import socket
    import ssl
    from urllib.parse import urlparse
    u = urlparse(base)
    host, port = u.hostname, u.port or (443 if u.scheme == "https" else 80)
    if u.scheme == "https":
        ctx = ssl.create_default_context()

        class Conn(http.client.HTTPSConnection):
            def connect(self):
                raw = socket.create_connection((ip or host, port), timeout=30)
                self.sock = ctx.wrap_socket(raw, server_hostname=host)
        c = Conn(host, port, timeout=30)
    else:
        c = http.client.HTTPConnection(ip or host, port, timeout=30)
    headers = {"Host": host if u.port in (None, 80, 443) else f"{host}:{port}", "User-Agent": "desk-self-test",
               "Accept": "application/json, text/event-stream"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
        headers["MCP-Protocol-Version"] = "2025-06-18"
    c.request("POST" if body is not None else "GET", u.path.rstrip("/") + path, body=data, headers=headers)
    r = c.getresponse()
    return r.status, r.read(200_000).decode("utf-8", errors="replace")


def _rpc(base: str, secret: str, ip: str, method: str, params: dict) -> dict:
    st, text = _request(base, f"/{secret}/mcp", {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, ip)
    if st != 200:
        raise OSError(f"{method}: HTTP {st}")
    if text.lstrip().startswith("data:"):                      # an event stream: take its data line
        text = next(l[5:] for l in text.splitlines() if l.startswith("data:"))
    return json.loads(text)


def outside_checks(base: str, secret: str, ip: str = "") -> dict:
    """From outside, through the public address (stateless JSON-RPC, so no session is needed): no secret -> 404; only
    desk_* tools; a never-listed read refused; status answers."""
    out = {"without_the_secret": _request(base, "/mcp", None, ip)[0]}
    tools = sorted(t["name"] for t in _rpc(base, secret, ip, "tools/list", {})["result"]["tools"])
    res = _rpc(base, secret, ip, "tools/call", {"name": "desk_read", "arguments": {"path": "game/mail/anything.md"}})["result"]
    text = "".join(c.get("text", "") for c in res.get("content") or [])
    st = _rpc(base, secret, ip, "tools/call", {"name": "desk_status", "arguments": {}})["result"]
    out["tools_all_desk"] = tools == deskserver.TOOL_NAMES
    out["never_list_refused"] = "refused" in text
    out["status_answers"] = not st.get("isError")
    out["passed"] = out["without_the_secret"] == 404 and out["tools_all_desk"] and out["never_list_refused"] and out["status_answers"]
    return out


def self_test(base: str, secret: str, tries: int = 18, wait_s: float = 10, say=print) -> dict:
    """Up to about three minutes: a new trycloudflare name can take a while to be seen. Fails closed."""
    from urllib.parse import urlparse
    host = urlparse(base).hostname or ""
    last: dict = {}
    for i in range(tries):
        try:
            ip, how = ("", "direct") if urlparse(base).scheme != "https" else resolve(host)
            last = outside_checks(base, secret, ip)
            last["found_through"] = how
            if last.get("passed"):
                return last
            say(f"  test {i + 1}: not passed yet: {json.dumps(last)[:200]}")
        except Exception as ex:                                  # noqa: BLE001
            last = {"passed": False, "error": f"{type(ex).__name__}: {ex}"[:300]}
            say(f"  test {i + 1} of {tries}: {last['error'][:120]} (trying again in {wait_s:.0f} s)")
        time.sleep(wait_s)
    return last


def open_door(port: int, game: str = "", seat: str = "") -> int:
    import uvicorn
    game = game or seats.default_game()
    root = seats.game_root(game) if game else None
    ids = seats.seat_ids(root) if root else []
    seat = seat or (ids[0] if len(ids) == 1 else "")
    if not seat:
        print(f"say which seat with --seat (the game {game!r} has {ids or 'no desk/seats.json'})")
        return 2
    seats.check_seat(root, seat)
    DOOR.mkdir(parents=True, exist_ok=True)
    try:
        (DOOR / "STOP").unlink(missing_ok=True)                  # a STOP left from the last close
    except OSError:
        pass
    desk = deskserver.Desk(game, seat)
    secret = secrets.token_urlsafe(32)
    app = build_app(desk, secret)
    proc, base = _start_tunnel(port)
    if not base:
        _record("open_failed", why="the tunnel gave no address")
        if proc:
            proc.terminate()
        print("The tunnel gave no address; see logs\\desk_door_cloudflared_<date>.log. Nothing is open.")
        return 2
    full = f"{base}/{secret}/mcp"
    cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    srv = uvicorn.Server(cfg)
    st = {"open": True, "since": _now(), "host": base, "seat": seat, "game": game, "pid": os.getpid(), "beat": time.time(),
          "self_test": "running"}
    _write_state(st)
    _record("open", host=base, seat=seat, game=game)

    def beat_and_watch():
        REGISTERED.wait(60)                                      # look the name up only once the tunnel is registered,
        time.sleep(10)                                           # and give Cloudflare a moment to publish it
        result = self_test(base, secret)
        st["self_test"] = result
        _record("self_test", **result)
        if result.get("passed"):
            if sys.platform == "win32":
                try:
                    subprocess.run("clip", input=full, text=True, shell=True, timeout=5)
                except Exception:                                # noqa: BLE001
                    pass
            print("\n" + "=" * 86)
            print("  THE DESK'S DOOR IS OPEN, and it passed its test from outside. Its address (on your clipboard):\n")
            if result.get("found_through", "").startswith(("Cloudflare", "Google")):
                print("  (This PC's own DNS could not see the new address yet, so the test found it through "
                      + result["found_through"] + ". The app's servers use their own DNS.)\n")
            print("  " + full)
            print("\n  In the app: Connectors -> + Custom -> paste it as the MCP server URL -> Next -> Connect.")
            print("  This address works only until this window closes. Close the window or run desk_close.bat to shut it.")
            print("=" * 86 + "\n")
        else:
            print("\n  The test from outside FAILED, so the door is shutting itself:", json.dumps(result)[:400])
            srv.should_exit = True
        while not srv.should_exit:
            st["beat"] = time.time()
            _write_state(st)
            if (DOOR / "STOP").exists():
                _record("stop_asked")
                print("  desk_close.bat asked the door to shut.")
                srv.should_exit = True
                break
            time.sleep(HEARTBEAT_S)

    threading.Thread(target=beat_and_watch, daemon=True).start()
    print(f"  Starting the desk for seat {seat!r} and testing it from outside (this takes up to a minute)...")
    try:
        srv.run()
    finally:
        st.update(open=False, closed=_now(), beat=time.time())
        _write_state(st)
        _record("close")
        if proc and proc.poll() is None:
            proc.terminate()
    return 0


def close_door() -> int:
    s = state()
    if not s.get("open"):
        print("The desk's door is already shut.")
        return 0
    DOOR.mkdir(parents=True, exist_ok=True)
    (DOOR / "STOP").write_text(_now(), encoding="utf-8")
    for _ in range(30):
        time.sleep(1)
        if not state().get("open"):
            print("The desk's door is shut.")
            return 0
    print("The door did not answer; close its window to shut it.")
    return 1


def _logging() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    h = logging.FileHandler(LOGS / f"desk_door_{dt.date.today():%Y-%m-%d}.log", encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    r = logging.getLogger()
    r.setLevel(logging.INFO)
    r.addHandler(h)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m forge.deskserver.door")
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--close", action="store_true")
    ap.add_argument("--state", action="store_true")
    ap.add_argument("--port", type=int, default=8792)
    ap.add_argument("--game", default="")
    ap.add_argument("--seat", default="")
    a = ap.parse_args(argv)
    _logging()
    if a.open:
        return open_door(a.port, a.game, a.seat)
    if a.close:
        return close_door()
    print(json.dumps(state(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
