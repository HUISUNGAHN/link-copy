"""웹 연결 창구: 허용(토큰) 없이는 거절, Host 확인, 받기 요청 → 대기열 등록."""
import json
import threading
import time
import urllib.error
import urllib.request

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from linkshare import db, net, settings as st, webapi


class FakeEngine:
    busy = False
    updateFinished = None


def _req(port, method, path, body=None, token=None, origin="https://huisungahn.github.io", host=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method)
    r.add_header("Origin", origin)
    if host:
        r.add_header("Host", host)
    if token:
        r.add_header("Authorization", "Bearer " + token)
    if data:
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read() or b"{}"), dict(resp.headers)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"{}"), dict(e.headers)
        except ValueError:
            return e.code, {}, dict(e.headers)


def test_pair_download_and_guards(tmp_path, monkeypatch):
    monkeypatch.setenv("YTSHARE_DATA_DIR", str(tmp_path))
    app = QCoreApplication.instance() or QCoreApplication([])
    s = st.Settings(tmp_path / "s.json")
    database = db.Database(tmp_path / "d.db")

    class Mgr:
        progress = {}
        waiting_for_network = False

        def __init__(self):
            self.db = database

        def in_cooldown(self):
            return False

        def enqueue(self, url, title, media, res, sr):
            return database.insert(url, title, media, res if media == "VIDEO" else None, sr if media == "AUDIO" else None)

        def retry(self, i):
            database.requeue(i)

        def delete(self, ids):
            database.delete(ids)

    bridge = webapi.WebBridge(Mgr(), s)
    asked = []
    bridge.pairRequested.connect(lambda origin, answer: (asked.append(origin), answer(True)))
    server = webapi.WebServer(bridge)
    assert server.start()
    port = server.port
    out = {}

    def client():
        out["hello"] = _req(port, "GET", "/api/hello")
        out["noauth"] = _req(port, "POST", "/api/download", {"url": "https://youtu.be/dQw4w9WgXcQ"})
        out["badhost"] = _req(port, "GET", "/api/hello", host="evil.example:47321")
        code, body, _ = _req(port, "POST", "/api/pair")
        out["pair"] = (code, body)
        tok = body.get("token")
        out["dl"] = _req(port, "POST", "/api/download",
                         {"url": "https://youtu.be/dQw4w9WgXcQ", "type": "audio", "sr": 48000, "title": "t"}, token=tok)
        out["items"] = _req(port, "GET", "/api/items", token=tok)
        out["wrongtok"] = _req(port, "GET", "/api/items", token="nope")
        out["pre"] = _req(port, "OPTIONS", "/api/download")

    th = threading.Thread(target=client)
    th.start()
    loop = QEventLoop()
    end = time.time() + 15
    while th.is_alive() and time.time() < end:
        loop.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
    th.join(1)
    server.stop()

    assert out["hello"][0] == 200 and out["hello"][1]["paired"] is False
    assert out["noauth"][0] == 401
    assert out["badhost"][0] == 403
    assert out["pair"][0] == 200 and out["pair"][1]["token"] and asked == ["https://huisungahn.github.io"]
    assert out["dl"][0] == 200 and out["dl"][1]["id"] > 0
    item = out["items"][1]["items"][0]
    assert item["format"] == "음성 48 kHz" and item["status"] == "QUEUED" and item["title"] == "t"
    assert out["wrongtok"][0] == 401
    pre = out["pre"]
    assert pre[0] == 204 and pre[2].get("Access-Control-Allow-Private-Network") == "true"
    assert pre[2].get("Access-Control-Allow-Origin") == "https://huisungahn.github.io"
