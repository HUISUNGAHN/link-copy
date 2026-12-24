"""설정 저장 (settings.json). 값은 기본값과 합쳐서 읽는다."""
from __future__ import annotations

import json
from pathlib import Path

from . import options, paths

NETWORK_ALL = "ALL"
NETWORK_WIFI_ONLY = "WIFI_ONLY"

DEFAULTS = {
    "network_mode": NETWORK_ALL,
    "video_dir": "",            # 비어 있으면 기본 폴더 (다운로드)
    "audio_dir": "",            # 비어 있으면 기본 폴더 (다운로드)
    "remember_options": True,
    "last_media_type": options.VIDEO,
    "last_resolution": options.DEFAULT_RESOLUTION,
    "last_sample_rate": options.DEFAULT_SAMPLE_RATE,
    "clipboard_watch": True,    # 복사한 링크 감지 알림
    "hotkey_enabled": True,     # Ctrl+Alt+Y
    "close_to_tray": True,      # 창을 닫으면 트레이에서 계속 받기
    "start_with_windows": False,
    "tray_hint_shown": False,
    "last_clipboard_link": "",  # 같은 링크는 한 번만 제안
    "last_engine_update": 0.0,  # yt-dlp 자동 업데이트 시각 (epoch s)
    "web_enabled": True,        # 웹 페이지 연결 (127.0.0.1에서만)
    "web_tokens": {},           # 허용한 웹 페이지(origin) → 토큰
}


class Settings:
    def __init__(self, path: Path | None = None):
        self._path = path or (paths.data_dir() / "settings.json")
        self._values = dict(DEFAULTS)
        try:
            stored = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                self._values.update({k: v for k, v in stored.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def __getitem__(self, key: str):
        return self._values[key]

    def get(self, key: str):
        return self._values[key]

    def set(self, key: str, value) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        self._values[key] = value
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._values, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self._path)

    def video_dir(self) -> Path:
        return Path(self._values["video_dir"]) if self._values["video_dir"] else paths.default_video_dir()

    def audio_dir(self) -> Path:
        return Path(self._values["audio_dir"]) if self._values["audio_dir"] else paths.default_audio_dir()
