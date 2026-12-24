"""설정 화면: 다운로드(네트워크·저장 폴더) / YouTube에서 바로 받기 / 창·시작 / 다운로드 엔진 / 정보."""
from __future__ import annotations

import os

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QRadioButton,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import paths, settings as st, system
from . import icons
from .theme import C
from .widgets import ElidedLabel, Toggle, card, divider, icon_button, label

from .. import __version__ as APP_VERSION
DONATE_URL = "https://buymeacoffee.com/hahapapa"


class _Row(QFrame):
    clicked = Signal()

    def __init__(self, title: str, subtitle: str = "", trailing: QWidget | None = None, clickable: bool = False):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 13, 14, 13)
        lay.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = label(title, size=10.5)
        col.addWidget(self.title)
        self.sub = ElidedLabel(subtitle, lines=2)
        self.sub.setProperty("role", "muted")
        f = self.sub.font()
        f.setPointSizeF(9)
        self.sub.setFont(f)
        self.sub.setVisible(bool(subtitle))
        col.addWidget(self.sub)
        lay.addLayout(col, 1)
        if trailing is not None:
            lay.addWidget(trailing, 0, Qt.AlignmentFlag.AlignVCenter)
        self._clickable = clickable
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_sub(self, text: str):
        self.sub.setFullText(text)
        self.sub.setVisible(bool(text))

    def mouseReleaseEvent(self, e):
        if self._clickable and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


def _section(title: str, rows: list[QWidget]) -> QWidget:
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    h = label(title, "section")
    h.setContentsMargins(4, 0, 0, 0)
    v.addWidget(h)
    c = card()
    cv = QVBoxLayout(c)
    cv.setContentsMargins(0, 4, 0, 4)
    cv.setSpacing(0)
    for i, r in enumerate(rows):
        if i:
            cv.addWidget(divider())
        cv.addWidget(r)
    v.addWidget(c)
    return box


class SettingsPage(QWidget):
    back = Signal()
    hotkeyToggled = Signal(bool)
    message = Signal(str)
    networkChanged = Signal()
    webToggled = Signal(bool)
    webRevoked = Signal()

    def __init__(self, settings, eng, parent=None):
        super().__init__(parent)
        self.setObjectName("Page")
        self.settings = settings
        self.engine = eng

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        header = QHBoxLayout()
        header.setContentsMargins(10, 12, 16, 6)
        header.setSpacing(4)
        b = icon_button("back", "뒤로", C["text"], 44, 22)
        b.clicked.connect(self.back.emit)
        header.addWidget(b)
        header.addWidget(label("설정", "title"))
        header.addStretch(1)
        outer.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        col = QVBoxLayout(body)
        col.setContentsMargins(20, 6, 20, 28)
        col.setSpacing(20)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # 다운로드
        net_box = QWidget()
        nv = QVBoxLayout(net_box)
        nv.setContentsMargins(16, 13, 16, 13)
        nv.setSpacing(10)
        nv.addWidget(label("다운로드 네트워크", size=10.5))
        self.net_all = QRadioButton("모든 네트워크")
        self.net_wifi = QRadioButton("Wi-Fi·유선에서만 (모바일 핫스팟 제외)")
        g = QButtonGroup(self)
        for r in (self.net_all, self.net_wifi):
            r.setCursor(Qt.CursorShape.PointingHandCursor)
            g.addButton(r)
            nv.addWidget(r)
        (self.net_wifi if settings["network_mode"] == st.NETWORK_WIFI_ONLY else self.net_all).setChecked(True)
        self.net_all.toggled.connect(self._on_network)

        self.video_row = _Row("영상 저장 폴더", str(settings.video_dir()), self._folder_buttons("video"))
        self.audio_row = _Row("음성 저장 폴더", str(settings.audio_dir()), self._folder_buttons("audio"))
        col.addWidget(_section("다운로드", [net_box, self.video_row, self.audio_row]))

        # YouTube에서 바로 받기
        bm_buttons = QWidget()
        bh = QHBoxLayout(bm_buttons)
        bh.setContentsMargins(0, 0, 0, 0)
        bh.setSpacing(6)
        install = QPushButton("설치")
        install.setProperty("kind", "outline")
        install.setCursor(Qt.CursorShape.PointingHandCursor)
        install.setToolTip("브라우저에서 설치 페이지를 열어요. 버튼을 북마크바로 끌어다 놓으면 끝")
        install.clicked.connect(self._open_bookmark_page)
        copy_btn = icon_button("paste", "북마크 주소 복사 (직접 추가할 때)", C["muted"], 36, 18)
        copy_btn.clicked.connect(self._copy_bookmarklet)
        bh.addWidget(copy_btn)
        bh.addWidget(install)
        bm = _Row("브라우저 북마크 버튼 \"링크 공유로 받기\"",
                  "YouTube 영상 화면에서 누르면 옵션 창이 바로 열려요. \"설치\"를 누르고 빨간 버튼을 북마크바로 "
                  "끌어다 놓으세요", bm_buttons)
        self.clip_toggle = Toggle(bool(settings["clipboard_watch"]))
        self.clip_toggle.toggled.connect(lambda v: settings.set("clipboard_watch", v))
        clip = _Row("복사한 링크 감지 알림", "YouTube에서 \"공유 → 복사\"를 누르면 알림이 떠요. 눌러서 바로 받기",
                    self.clip_toggle)
        self.hotkey_toggle = Toggle(bool(settings["hotkey_enabled"]))
        self.hotkey_toggle.toggled.connect(self._on_hotkey)
        hk = _Row(f"단축키 {system.Hotkey.LABEL}", "어느 창에서든 복사한 링크로 옵션 창 열기", self.hotkey_toggle)
        col.addWidget(_section("YouTube에서 바로 받기", [bm, clip, hk]))

        # 웹 페이지 연결
        self.web_toggle = Toggle(bool(settings["web_enabled"]))
        self.web_toggle.toggled.connect(self.webToggled.emit)
        web = _Row("웹 페이지에서 받기", "링크 공유 HTML 페이지가 이 앱에 받기를 요청할 수 있어요 (이 PC 안에서만, "
                   "처음 연결할 때 허용 창이 떠요)", self.web_toggle)
        revoke = QPushButton("모두 해제")
        revoke.setProperty("kind", "small")
        revoke.setCursor(Qt.CursorShape.PointingHandCursor)
        self.web_count = _Row("연결을 허용한 페이지", "", revoke)
        revoke.clicked.connect(self._revoke_web)
        col.addWidget(_section("웹 페이지 연결", [web, self.web_count]))

        # 창·시작
        self.tray_toggle = Toggle(bool(settings["close_to_tray"]))
        self.tray_toggle.toggled.connect(lambda v: settings.set("close_to_tray", v))
        tray = _Row("창을 닫아도 계속 받기", "창을 닫으면 알림 영역(트레이)에서 계속 받아요", self.tray_toggle)
        self.auto_toggle = Toggle(system.autostart_enabled() if paths.IS_WINDOWS else bool(settings["start_with_windows"]))
        self.auto_toggle.toggled.connect(self._on_autostart)
        auto = _Row("Windows 시작 시 실행", "켜면 트레이에서 조용히 시작해요", self.auto_toggle)
        col.addWidget(_section("창·시작", [tray, auto]))

        # 다운로드 엔진
        self.update_btn = QPushButton("지금 확인")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.clicked.connect(lambda: self.engine.update(manual=True))
        self.engine_row = _Row("yt-dlp", "버전 확인 중…", self.update_btn)
        col.addWidget(_section("다운로드 엔진", [self.engine_row]))
        eng.versionChanged.connect(self._on_version)
        eng.busyChanged.connect(self._on_busy)
        eng.updateFinished.connect(lambda ok, text: text and self.message.emit(text))

        # 정보
        ver = QLabel(APP_VERSION)
        ver.setProperty("role", "muted")
        chev = QLabel()
        chev.setPixmap(icons.pixmap("chevron", C["faint"], 18))
        donate = _Row("개발자 후원하기", "Buy Me a Coffee 페이지가 브라우저에서 열려요", chev, clickable=True)
        donate.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DONATE_URL)))
        col.addWidget(_section("정보", [_Row("버전", "", ver), donate]))
        note = label("개인 용도로만 사용하세요. 저작권과 YouTube 서비스 약관은 사용자가 지켜야 해요.", "faint", 8.5, wrap=True)
        col.addWidget(note)
        col.addStretch(1)

    def showEvent(self, e):
        super().showEvent(e)
        self.engine.load_version()
        self._update_web_count()

    def _update_web_count(self):
        n = len(self.settings["web_tokens"] or {})
        self.web_count.set_sub(f"{n}곳" if n else "없음")

    def _revoke_web(self):
        self.webRevoked.emit()
        self._update_web_count()
        self.message.emit("웹 페이지 연결을 모두 해제했어요. 다시 연결하면 허용 창이 떠요")

    # ---- 동작 ----

    def _folder_buttons(self, kind: str) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        open_b = icon_button("folder", "폴더 열기", C["muted"], 36, 18)
        open_b.clicked.connect(lambda: self._open_folder(kind))
        change = QPushButton("변경")
        change.setProperty("kind", "small")
        change.setCursor(Qt.CursorShape.PointingHandCursor)
        change.clicked.connect(lambda: self._change_folder(kind))
        h.addWidget(open_b)
        h.addWidget(change)
        return w

    def _open_folder(self, kind: str):
        d = self.settings.video_dir() if kind == "video" else self.settings.audio_dir()
        d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _change_folder(self, kind: str):
        cur = self.settings.video_dir() if kind == "video" else self.settings.audio_dir()
        picked = QFileDialog.getExistingDirectory(self, "저장 폴더 선택", str(cur))
        if not picked:
            return
        self.settings.set("video_dir" if kind == "video" else "audio_dir", picked)
        (self.video_row if kind == "video" else self.audio_row).set_sub(picked)
        self.message.emit("저장 폴더를 바꿨어요. 다음 다운로드부터 적용돼요")

    def _on_network(self, all_checked: bool):
        self.settings.set("network_mode", st.NETWORK_ALL if all_checked else st.NETWORK_WIFI_ONLY)
        self.networkChanged.emit()

    def _open_bookmark_page(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(system.bookmark_page()))

    def _copy_bookmarklet(self):
        QGuiApplication.clipboard().setText(system.BOOKMARKLET)
        self.message.emit("북마크 주소를 복사했어요. 북마크바에 새 북마크로 붙여넣어 주세요")

    def _on_hotkey(self, on: bool):
        self.settings.set("hotkey_enabled", on)
        self.hotkeyToggled.emit(on)

    def _on_autostart(self, on: bool):
        self.settings.set("start_with_windows", on)
        if paths.IS_WINDOWS and not system.set_autostart(on):
            self.message.emit("시작 프로그램 설정을 바꾸지 못했어요")

    def _on_version(self, v: str):
        self.engine_row.set_sub(f"{v} · nightly · 24시간마다 자동 업데이트")

    def _on_busy(self, busy: bool):
        self.update_btn.setEnabled(not busy)
        self.update_btn.setText("확인 중…" if busy else "지금 확인")
