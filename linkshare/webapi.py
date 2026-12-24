"""웹 페이지 연결: 이 PC 안(127.0.0.1)에서만 열리는 작은 HTTP 창구.

링크 공유 웹 페이지(HTML)가 여기로 받기를 요청하고, 진행률을 보고, 다 받은 파일을 브라우저로 저장한다.

보안
- 127.0.0.1에만 열어 다른 컴퓨터에서는 접속할 수 없다. Host 헤더도 확인한다 (DNS 리바인딩 방지).
- 처음 연결하는 웹 페이지(Origin)는 앱에 "연결을 허용할까요?" 창을 띄우고, 사용자가 허용해야 토큰을 준다.
  그 뒤 요청은 토큰(Authorization: Bearer)이 있어야 처리한다. 설정에서 언제든 모두 해제할 수 있다.
- 거절한 페이지는 앱을 다시 켤 때까지 다시 묻지 않는다.
"""
from __future__ import annotations

import json
import mimetypes
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from PySide6.QtCore import QObject, Signal

from . import __version__, db, options, urls

PORTS = (47321, 47322, 47323)
APP_NAME = "링크 공유"
MAX_BODY = 64 * 1024


class _Call:
    """작업 스레드 → 메인 스레드 호출 (DB·대기열·창은 메인 스레드에서만 다룬다)"""

    def __init__(self, kind: str, data: dict):
        self.kind = kind
        self.data = data
        self.result = None
        self.done = threading.Event()


class WebBridge(QObject):
    """메인 스레드에서 요청을 처리한다."""

    _request = Signal(object)
    pairRequested = Signal(str, object)   # (origin, 답을 넣을 콜백) — 앱이 허용 창을 띄운다
    started = Signal(int)                 # 다운로드 요청 받음 (항목 id)

    def __init__(self, manager, settings, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.settings = settings
        self.denied: set[str] = set()
        self._request.connect(self._handle)

    # ---- 토큰 ----

    def tokens(self) -> dict:
        t = self.settings["web_tokens"]
        return t if isinstance(t, dict) else {}

    def check(self, token: str | None) -> str | None:
        """올바른 토큰이면 그 페이지(origin)"""
        if not token:
            return None
        for origin, tok in self.tokens().items():
            if secrets.compare_digest(tok, token):
                return origin
        return None

    def revoke_all(self) -> None:
        self.settings.set("web_tokens", {})

    # ---- 작업 스레드에서 부르는 함수 ----

    def call(self, kind: str, data: dict, timeout: float = 10.0):
        c = _Call(kind, data)
        self._request.emit(c)
        if not c.done.wait(timeout):
            return {"error": "timeout"}
        return c.result

    # ---- 메인 스레드 ----

    def _handle(self, c: _Call) -> None:
        try:
            if c.kind == "pair":
                self._pair(c)
                return  # 사용자가 답하면 done
            c.result = getattr(self, "_do_" + c.kind)(c.data)
        except Exception as e:  # 요청 하나가 앱을 멈추지 않게
            c.result = {"error": str(e)}
        c.done.set()

    def _pair(self, c: _Call) -> None:
        origin = c.data["origin"]
        if origin in self.tokens():
            c.result = {"token": self.tokens()[origin]}
            c.done.set()
            return
        if origin in self.denied:
            c.result = {"error": "denied"}
            c.done.set()
            return

        def answer(ok: bool):
            if ok:
                tok = secrets.token_urlsafe(24)
                t = dict(self.tokens())
                t[origin] = tok
                self.settings.set("web_tokens", t)
                c.result = {"token": tok}
            else:
                self.denied.add(origin)
                c.result = {"error": "denied"}
            c.done.set()

        self.pairRequested.emit(origin, answer)

    def _item_json(self, item: db.Item) -> dict:
        has_file = bool(item.output_path) and item.status == db.COMPLETED and Path(item.output_path).exists()
        progress = self.manager.progress.get(item.id, item.progress or 0.0)
        status = item.status
        if status == db.QUEUED and self.manager.waiting_for_network:
            status = "WAITING_NETWORK"
        elif status == db.QUEUED and self.manager.in_cooldown():
            status = "COOLDOWN"
        return {
            "id": item.id,
            "url": item.url,
            "title": item.title or "",
            "format": options.option_label(item.media_type, item.resolution, item.sample_rate),
            "status": status,
            "progress": round(float(progress), 1),
            "error": item.error or "",
            "finished_at": item.finished_at,
            "file_name": Path(item.output_path).name if has_file else "",
            "has_file": has_file,
            "thumbnail": urls.thumbnail_url(item.url) or "",
        }

    def _do_items(self, data: dict) -> dict:
        items = self.manager.db.all()[: int(data.get("limit") or 30)]
        return {"items": [self._item_json(i) for i in items]}

    def _do_download(self, data: dict) -> dict:
        link = urls.extract_url(str(data.get("url") or ""))
        if not link:
            return {"error": "bad_url"}
        t = str(data.get("type") or "video").lower()
        media = options.AUDIO if t == "audio" else options.VIDEO
        res = int(data.get("res") or options.DEFAULT_RESOLUTION)
        sr = int(data.get("sr") or options.DEFAULT_SAMPLE_RATE)
        if res not in options.RESOLUTIONS:
            res = options.DEFAULT_RESOLUTION
        if sr not in options.SAMPLE_RATES:
            sr = options.DEFAULT_SAMPLE_RATE
        title = str(data.get("title") or "")[:300] or None
        item_id = self.manager.enqueue(link, title, media, res, sr)
        self.started.emit(item_id)
        return {"id": item_id}

    def _do_retry(self, data: dict) -> dict:
        self.manager.retry(int(data["id"]))
        return {"ok": True}

    def _do_cancel(self, data: dict) -> dict:
        item = self.manager.db.get(int(data["id"]))
        if item and item.status in (db.QUEUED, db.RUNNING):
            self.manager.delete([item.id])
        return {"ok": True}

    def _do_file(self, data: dict) -> dict:
        item = self.manager.db.get(int(data["id"]))
        if not item or item.status != db.COMPLETED or not item.output_path or not Path(item.output_path).exists():
            return {"error": "not_found"}
        return {"path": item.output_path}


def _make_handler(bridge: WebBridge, port: int):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "LinkShare"
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # 콘솔 출력 없음
            pass

        # ---- 공통 ----

        def _origin(self) -> str:
            return self.headers.get("Origin") or ""

        def _cors(self) -> None:
            origin = self._origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("Access-Control-Max-Age", "600")

        def _json(self, code: int, body: dict) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _host_ok(self) -> bool:
            return (self.headers.get("Host") or "") in allowed_hosts

        def _token(self, query: dict) -> str | None:
            auth = self.headers.get("Authorization") or ""
            if auth.startswith("Bearer "):
                return auth[7:].strip()
            return (query.get("token") or [None])[0]

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return {}
            try:
                d = json.loads(self.rfile.read(n).decode("utf-8"))
                return d if isinstance(d, dict) else {}
            except ValueError:
                return {}

        # ---- 요청 ----

        def do_OPTIONS(self):
            if not self._host_ok():
                self.send_error(403)
                return
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            if not self._host_ok():
                self.send_error(403)
                return
            p = urlparse(self.path)
            q = parse_qs(p.query)
            if p.path == "/api/hello":
                origin = bridge.check(self._token(q))
                self._json(200, {"app": APP_NAME, "version": __version__, "paired": bool(origin)})
                return
            if not bridge.check(self._token(q)):
                self._json(401, {"error": "not_paired"})
                return
            if p.path == "/api/items":
                self._json(200, bridge.call("items", {"limit": (q.get("limit") or [30])[0]}))
            elif p.path.startswith("/api/file/"):
                self._send_file(p.path.rsplit("/", 1)[-1])
            else:
                self._json(404, {"error": "not_found"})

        def do_POST(self):
            if not self._host_ok():
                self.send_error(403)
                return
            p = urlparse(self.path)
            body = self._body()
            if p.path == "/api/pair":
                origin = self._origin() or "null"
                # 사용자가 앱 창에서 허용·거절할 때까지 기다린다 (최대 2분)
                self._json(200, bridge.call("pair", {"origin": origin}, timeout=120))
                return
            if not bridge.check(self._token({})):
                self._json(401, {"error": "not_paired"})
                return
            if p.path == "/api/download":
                self._json(200, bridge.call("download", body))
            elif p.path in ("/api/retry", "/api/cancel"):
                if "id" not in body:
                    self._json(400, {"error": "id"})
                    return
                self._json(200, bridge.call(p.path.rsplit("/", 1)[-1], body))
            else:
                self._json(404, {"error": "not_found"})

        def _send_file(self, item_id: str) -> None:
            try:
                res = bridge.call("file", {"id": int(item_id)})
            except ValueError:
                res = {"error": "not_found"}
            path = res.get("path") if isinstance(res, dict) else None
            if not path:
                self._json(404, {"error": "not_found"})
                return
            f = Path(path)
            size = f.stat().st_size
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(f.name))
            self.end_headers()
            with f.open("rb") as fh:
                while True:
                    chunk = fh.read(1024 * 256)
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        break

    return Handler


class WebServer:
    def __init__(self, bridge: WebBridge):
        self.bridge = bridge
        self.httpd: ThreadingHTTPServer | None = None
        self.port: int | None = None

    def start(self) -> bool:
        if self.httpd:
            return True
        for port in PORTS:
            try:
                httpd = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(self.bridge, port))
            except OSError:
                continue
            httpd.daemon_threads = True
            self.httpd, self.port = httpd, port
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            return True
        return False

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
            self.port = None
