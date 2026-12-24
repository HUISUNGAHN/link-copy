"""다운로드 엔진: yt-dlp(nightly) + FFmpeg + Deno(YouTube JS 처리). 버전 확인·업데이트."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from . import paths
from .proc import Runner

UPDATE_INTERVAL_S = 24 * 60 * 60


def ytdlp_path() -> Path:
    """업데이트할 수 있게 사용자 폴더에 복사한 yt-dlp. 없으면 함께 넣은 것을 복사한다."""
    name = "yt-dlp" + paths.EXE
    target = paths.user_bin_dir() / name
    bundled = paths.bundled_bin_dir() / name
    if not target.exists() and bundled.exists():
        shutil.copy2(bundled, target)
    if target.exists():
        return target
    found = shutil.which("yt-dlp")
    return Path(found) if found else target


def ffmpeg_dir() -> Path | None:
    d = paths.bundled_bin_dir()
    if (d / ("ffmpeg" + paths.EXE)).exists():
        return d
    found = shutil.which("ffmpeg")
    return Path(found).parent if found else None


def deno_path() -> Path | None:
    p = paths.bundled_bin_dir() / ("deno" + paths.EXE)
    if p.exists():
        return p
    found = shutil.which("deno")
    return Path(found) if found else None


def runtime_args() -> list[str]:
    """FFmpeg·JS 런타임 위치를 yt-dlp에 알려 주는 인자"""
    args: list[str] = []
    ff = ffmpeg_dir()
    if ff:
        args += ["--ffmpeg-location", str(ff)]
    deno = deno_path()
    if deno:
        args += ["--js-runtimes", f"deno:{deno}"]
    return args


class Engine(QObject):
    """yt-dlp 버전 확인·업데이트 (비동기)"""

    versionChanged = Signal(str)
    updateFinished = Signal(bool, str)  # (성공, 안내 문구 — 자동 업데이트는 빈 문자열)
    busyChanged = Signal(bool)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self.version: str | None = None
        self.busy = False
        self._runner: Runner | None = None

    def available(self) -> bool:
        return ytdlp_path().exists()

    def load_version(self) -> None:
        if not self.available():
            self.version = None
            self.versionChanged.emit("없음")
            return
        out: list[str] = []
        r = Runner([str(ytdlp_path()), "--version"], parent=self)
        r.line.connect(out.append)

        def done(_code):
            lines = [l.strip() for l in out if l.strip()]
            self.version = lines[-1] if lines else None
            self.versionChanged.emit(self.version or "알 수 없음")
            r.deleteLater()

        r.finished.connect(done)
        r.start()

    def update_due(self) -> bool:
        return time.time() - float(self._settings["last_engine_update"]) > UPDATE_INTERVAL_S

    def update(self, manual: bool = False) -> None:
        """nightly 채널로 업데이트 (YouTube 변경에 빨리 대응)"""
        if self.busy:
            return
        if not self.available():
            self.updateFinished.emit(False, "엔진(yt-dlp)을 찾지 못했어요" if manual else "")
            return
        self.busy = True
        self.busyChanged.emit(True)
        before = self.version
        out: list[str] = []
        r = Runner([str(ytdlp_path()), "--update-to", "nightly"], parent=self)
        self._runner = r
        r.line.connect(out.append)

        def done(code):
            self.busy = False
            self._runner = None
            self.busyChanged.emit(False)
            self._settings.set("last_engine_update", time.time())
            text = "\n".join(out).lower()
            r.deleteLater()
            self.load_version()
            if not manual:
                self.updateFinished.emit(code == 0, "")
            elif code != 0:
                self.updateFinished.emit(False, "업데이트하지 못했어요. 인터넷 연결을 확인해 주세요")
            elif "up to date" in text or "up-to-date" in text:
                self.updateFinished.emit(True, "이미 최신 버전이에요")
            else:
                self.updateFinished.emit(True, "엔진을 업데이트했어요" + (f" (이전 {before})" if before else ""))

        r.finished.connect(done)
        r.start()
