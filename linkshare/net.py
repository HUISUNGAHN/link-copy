"""네트워크: 현재 연결 종류(Wi-Fi·유선 확인), 썸네일·미리보기 제목 받기 (HTTPS만)."""
from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QNetworkInformation

from . import paths, settings as st, urls

_pool = ThreadPoolExecutor(max_workers=4)
_UA = {"User-Agent": "Mozilla/5.0 LinkShare"}


class NetworkPolicy(QObject):
    """설정이 'Wi-Fi·유선에서만'이면 그 연결일 때만 다운로드를 허용한다."""

    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._info = None
        try:
            if QNetworkInformation.loadDefaultBackend():
                self._info = QNetworkInformation.instance()
        except Exception:
            self._info = None
        if self._info is not None:
            self._info.transportMediumChanged.connect(lambda *_: self.changed.emit())
            self._info.reachabilityChanged.connect(lambda *_: self.changed.emit())

    def allowed(self) -> bool:
        if self._settings["network_mode"] != st.NETWORK_WIFI_ONLY:
            return True
        if self._info is None:
            return True  # 연결 종류를 알 수 없으면 막지 않는다
        medium = self._info.transportMedium()
        M = QNetworkInformation.TransportMedium
        if medium == M.Unknown:
            return True
        return medium in (M.WiFi, M.Ethernet)


def _get(url: str, limit: int) -> bytes | None:
    if not url.lower().startswith("https://"):
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=15) as r:
            return r.read(limit + 1)[:limit]
    except Exception:
        return None


def thumbnail_file(item_id: int) -> Path:
    return paths.thumbnails_dir() / f"{item_id}.jpg"


def delete_thumbnail(item_id: int) -> None:
    try:
        thumbnail_file(item_id).unlink(missing_ok=True)
    except OSError:
        pass


class Fetcher(QObject):
    """작업 스레드에서 받고, 결과는 신호로 메인 스레드에 넘긴다."""

    thumbnailReady = Signal(int, str)      # (항목 id, 파일 경로)
    previewReady = Signal(str, str, bytes)  # (링크, 제목, 썸네일 바이트)

    def fetch_thumbnail(self, item_id: int, image_url: str | None) -> None:
        if not image_url:
            return

        def work():
            data = _get(image_url, 5 * 1024 * 1024)
            if data:
                f = thumbnail_file(item_id)
                f.write_bytes(data)
                self.thumbnailReady.emit(item_id, str(f))

        _pool.submit(work)

    def fetch_preview(self, link: str) -> None:
        """YouTube oEmbed로 제목·썸네일 (영상 페이지 요청이 아니라 봇 확인과 무관)"""

        def work():
            title = ""
            api = urls.oembed_url(link)
            if api:
                raw = _get(api, 256 * 1024)
                if raw:
                    try:
                        title = str(json.loads(raw.decode("utf-8")).get("title") or "")
                    except ValueError:
                        title = ""
            image = _get(urls.thumbnail_url(link) or "", 5 * 1024 * 1024) or b""
            self.previewReady.emit(link, title, image)

        _pool.submit(work)
