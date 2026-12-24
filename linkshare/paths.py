"""파일 위치: 앱 데이터(%LOCALAPPDATA%\\LinkShare), 함께 넣은 실행 파일(yt-dlp·FFmpeg·Deno), 기본 저장 폴더."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "LinkShare"
IS_WINDOWS = sys.platform == "win32"
EXE = ".exe" if IS_WINDOWS else ""


def data_dir() -> Path:
    """DB·설정·썸네일·작업 폴더·업데이트되는 yt-dlp를 두는 곳"""
    override = os.environ.get("YTSHARE_DATA_DIR")
    if override:
        base = Path(override)
    elif IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / APP_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def sub(name: str) -> Path:
    p = data_dir() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def thumbnails_dir() -> Path:
    return sub("thumbnails")


def work_dir(item_id: int) -> Path:
    """다운로드 중 파일(.part)을 두는 곳. 멈췄다 다시 받으면 이어받는다."""
    return sub("work") / str(item_id)


def user_bin_dir() -> Path:
    """yt-dlp를 여기 복사해 두고 업데이트한다 (프로그램 폴더는 쓰기 권한이 없을 수 있음)"""
    return sub("bin")


def bundled_bin_dir() -> Path:
    """EXE에 함께 넣은 실행 파일 (개발 중에는 desktop/bin)"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "bin"
    return Path(__file__).resolve().parent.parent / "bin"


def asset(name: str) -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "assets" / name
    return Path(__file__).resolve().parent.parent / "assets" / name


def _known_folder(kind: str) -> Path:
    """Windows의 '동영상'·'음악'·'다운로드' 폴더 (OneDrive로 옮겨진 경우 포함)"""
    if IS_WINDOWS:
        try:
            import ctypes
            from ctypes import wintypes
            import uuid

            guids = {
                "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
                "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
                "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
            }

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", wintypes.BYTE * 8)]

            u = uuid.UUID(guids[kind])
            g = GUID(u.fields[0], u.fields[1], u.fields[2], (wintypes.BYTE * 8).from_buffer_copy(u.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0:
                path = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)
                return path
        except Exception:
            pass
    return Path.home() / {"videos": "Videos", "music": "Music", "downloads": "Downloads"}[kind]


def downloads_dir() -> Path:
    """Windows의 '다운로드' 폴더 (위치를 옮겼어도 따라감)"""
    return _known_folder("downloads")


def default_video_dir() -> Path:
    """기본 저장 위치: 다운로드 폴더"""
    return downloads_dir()


def default_audio_dir() -> Path:
    return downloads_dir()
