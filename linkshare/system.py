"""Windows 연동: linkshare:// 링크 등록(브라우저 북마크 버튼), 시작 시 실행, 전역 단축키(Ctrl+Alt+Y)."""
from __future__ import annotations

import sys
from urllib.parse import parse_qs, unquote, urlparse

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

from . import paths

PROTOCOL = "linkshare"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "LinkShare"

# YouTube 화면에서 누르면 지금 보는 영상 주소를 linkshare:// 로 넘기는 북마크 (브라우저가 "링크 공유 열기"를 물어봄)
BOOKMARKLET = "javascript:location.href='linkshare://download?url='+encodeURIComponent(location.href)"


def bookmark_page() -> str:
    """브라우저 북마크바로 끌어다 놓을 수 있는 버튼이 있는 안내 페이지를 만들고 경로를 돌려준다"""
    html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>링크 공유 북마크 버튼 설치</title>
<style>body{{margin:0;background:#F6F5F3;font-family:'Malgun Gothic','Segoe UI',sans-serif;color:#1C1B1A}}
main{{max-width:620px;margin:56px auto;padding:0 20px}}h1{{font-size:26px;margin:0 0 8px}}
p{{color:#6B6763;line-height:1.6}}.card{{background:#fff;border-radius:16px;padding:22px;margin:18px 0}}
a.bm{{display:inline-block;background:#D32F2F;color:#fff;text-decoration:none;font-weight:700;padding:12px 20px;
border-radius:14px;font-size:16px;cursor:grab}}ol{{line-height:1.9;padding-left:20px}}kbd{{background:#F1EFEC;
border-radius:6px;padding:1px 6px}}</style></head><body><main>
<h1>YouTube에서 바로 받기</h1><p>아래 빨간 버튼을 브라우저의 <b>북마크바로 끌어다 놓으세요</b>.
YouTube 영상을 보다가 그 북마크를 누르면 링크 공유 옵션 창이 바로 열려요.</p>
<div class="card"><a class="bm" href="{BOOKMARKLET}" onclick="alert('클릭하지 말고 북마크바로 끌어다 놓으세요.');return false;">링크 공유로 받기</a></div>
<div class="card"><ol><li>북마크바가 안 보이면 <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>B</kbd></li>
<li>버튼을 북마크바로 끌어다 놓기</li><li>YouTube 영상 화면에서 북마크 누르기</li>
<li>처음 한 번 "열기" 확인 창이 뜨면 <b>항상 허용</b>을 체크하고 열기</li></ol></div>
<p>링크 공유가 꺼져 있어도 북마크를 누르면 실행돼요.</p></main></body></html>"""
    f = paths.data_dir() / "북마크 버튼 설치.html"
    f.write_text(html, encoding="utf-8")
    return str(f)


def exe_command() -> str:
    """이 앱을 실행하는 명령 (EXE면 그 경로, 개발 중이면 python -m)"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" -m linkshare'


def parse_protocol(arg: str) -> str | None:
    """linkshare://download?url=… → 원래 링크"""
    if not arg.lower().startswith(PROTOCOL + ":"):
        return None
    p = urlparse(arg)
    url = (parse_qs(p.query).get("url") or [None])[0]
    if url:
        return url
    # linkshare:https://… 형태도 받는다
    rest = unquote(arg[len(PROTOCOL) + 1:]).lstrip("/")
    return rest if rest.startswith("http") else None


def parse_preset(arg: str) -> dict:
    """웹 페이지에서 고른 옵션: linkshare://download?url=…&type=video&res=1080 (또는 type=audio&sr=44100).
    목록에 없는 값은 버린다. 옵션 창에 미리 골라 둘 뿐, 다운로드는 사용자가 누를 때 시작한다."""
    from . import options

    if not arg.lower().startswith(PROTOCOL + ":"):
        return {}
    q = parse_qs(urlparse(arg).query)
    preset: dict = {}
    t = (q.get("type") or [""])[0].lower()
    if t in ("video", "audio"):
        preset["media_type"] = options.VIDEO if t == "video" else options.AUDIO
    try:
        res = int((q.get("res") or ["0"])[0])
        if res in options.RESOLUTIONS:
            preset["resolution"] = res
    except ValueError:
        pass
    try:
        sr = int((q.get("sr") or ["0"])[0])
        if sr in options.SAMPLE_RATES:
            preset["sample_rate"] = sr
    except ValueError:
        pass
    return preset


def register_protocol() -> bool:
    """HKCU에 linkshare:// 처리기를 등록 (관리자 권한 필요 없음). 실행할 때마다 경로를 갱신한다."""
    if not paths.IS_WINDOWS:
        return False
    try:
        import winreg

        base = rf"Software\Classes\{PROTOCOL}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:링크 공유")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\DefaultIcon") as k:
            icon = sys.executable if getattr(sys, "frozen", False) else ""
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{icon}",0' if icon else "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, exe_command() + ' "%1"')
        return True
    except OSError:
        return False


def autostart_enabled() -> bool:
    if not paths.IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(on: bool) -> bool:
    """Windows 시작 시 트레이로 실행"""
    if not paths.IS_WINDOWS:
        return False
    try:
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, exe_command() + " --minimized")
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


class Hotkey(QObject, QAbstractNativeEventFilter):
    """전역 단축키 Ctrl+Alt+Y: 어느 창에 있든 복사한 링크로 옵션 창을 연다 (Windows만)"""

    pressed = Signal()
    HOTKEY_ID = 0x5954  # "YT"
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
    WM_HOTKEY = 0x0312
    LABEL = "Ctrl+Alt+Y"

    def __init__(self, parent=None):
        QObject.__init__(self, parent)
        QAbstractNativeEventFilter.__init__(self)
        self.registered = False

    def register(self) -> bool:
        if not paths.IS_WINDOWS or self.registered:
            return self.registered
        import ctypes

        ok = ctypes.windll.user32.RegisterHotKey(
            None, self.HOTKEY_ID, self.MOD_CONTROL | self.MOD_ALT | self.MOD_NOREPEAT, ord("Y"))
        self.registered = bool(ok)
        return self.registered

    def unregister(self) -> None:
        if paths.IS_WINDOWS and self.registered:
            import ctypes

            ctypes.windll.user32.UnregisterHotKey(None, self.HOTKEY_ID)
        self.registered = False

    def nativeEventFilter(self, event_type, message):
        # 창이 없는 단축키 메시지는 디스패처 단계("windows_dispatcher_MSG")로 들어온다
        if paths.IS_WINDOWS and self.registered and bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            import ctypes
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                self.pressed.emit()
                return True, 0
        return False, 0
