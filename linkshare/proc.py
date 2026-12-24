"""외부 프로그램(yt-dlp) 실행. 콘솔 창 없이 실행하고, 출력은 한 줄씩 Qt 신호로 넘긴다."""
from __future__ import annotations

import os
import subprocess
import threading

from PySide6.QtCore import QObject, Signal

from . import paths

CREATE_NO_WINDOW = 0x08000000


def _env() -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def run_quick(args: list[str], timeout: float = 30) -> tuple[int, str]:
    """짧은 명령을 기다려서 실행 (작업 스레드에서만 부를 것)"""
    kwargs = {"creationflags": CREATE_NO_WINDOW} if paths.IS_WINDOWS else {}
    try:
        r = subprocess.run(args, capture_output=True, timeout=timeout, env=_env(), **kwargs)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


class Runner(QObject):
    """프로세스 하나. line(str)은 출력 한 줄마다, finished(int)는 끝났을 때 (메인 스레드에서 받음)."""

    line = Signal(str)
    finished = Signal(int)

    def __init__(self, args: list[str], cwd: str | None = None, parent=None):
        super().__init__(parent)
        self._args = args
        self._cwd = cwd
        self._proc: subprocess.Popen | None = None

    def start(self) -> None:
        kwargs = {"creationflags": CREATE_NO_WINDOW} if paths.IS_WINDOWS else {}
        try:
            self._proc = subprocess.Popen(
                self._args, cwd=self._cwd, env=_env(),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                **kwargs,
            )
        except OSError as e:
            self.line.emit(f"ERROR: {e}")
            self.finished.emit(-1)
            return
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        assert self._proc and self._proc.stdout
        for raw in self._proc.stdout:
            self.line.emit(raw.decode("utf-8", "replace").rstrip("\r\n"))
        code = self._proc.wait()
        self.finished.emit(code)

    def kill(self) -> None:
        """yt-dlp와 그 아래 ffmpeg까지 멈춘다"""
        p = self._proc
        if not p or p.poll() is not None:
            return
        if paths.IS_WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
        else:
            p.kill()
