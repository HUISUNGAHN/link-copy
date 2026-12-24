"""앱 시작: 한 번만 실행(두 번째 실행은 링크만 넘김), 트레이, 단축키, 복사한 링크 감지, linkshare:// 링크."""
from __future__ import annotations

import getpass
import json
import sys

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import db, engine, net, paths, system, urls, webapi
from .manager import DownloadManager
from .settings import Settings
from .ui import icons, theme
from .ui.main_window import MainWindow
from .ui.options_dialog import OptionsDialog

SERVER_NAME = f"LinkShare_{getpass.getuser()}"


def parse_args(argv: list[str]) -> tuple[str | None, bool, dict]:
    """(받을 링크, 트레이로 시작, 웹 페이지에서 고른 옵션)"""
    link, minimized, preset = None, False, {}
    for a in argv[1:]:
        if a == "--minimized":
            minimized = True
        elif a.lower().startswith(system.PROTOCOL + ":"):
            link = system.parse_protocol(a) or link
            preset = system.parse_preset(a) or preset
            if not link:
                minimized = True  # linkshare://open: 웹 페이지가 앱을 켤 때는 트레이로 조용히
        elif a.startswith("http"):
            link = urls.extract_url(a) or link
    return link, minimized, preset


def send_to_running(link: str | None, minimized: bool, preset: dict | None = None) -> bool:
    """이미 실행 중이면 링크를 넘기고 True"""
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(400):
        return False
    if paths.IS_WINDOWS:
        try:  # 실행 중인 창이 앞으로 나올 수 있게 허락
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        except Exception:
            pass
    sock.write(json.dumps({"url": link, "show": not minimized, "preset": preset or {}}).encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


class Controller(QObject):
    def __init__(self, app: QApplication, minimized: bool):
        super().__init__()
        self.app = app
        self.settings = Settings()
        self.db = db.Database(paths.data_dir() / "downloads.db")
        self.engine = engine.Engine(self.settings, self)
        self.policy = net.NetworkPolicy(self.settings, self)
        self.fetcher = net.Fetcher(self)
        self.manager = DownloadManager(self.db, self.settings, self.engine, self.policy, self.fetcher, self)
        self.tray_ok = QSystemTrayIcon.isSystemTrayAvailable()
        self.window = MainWindow(self.manager, self.settings, self.engine, self.tray_ok)
        self.window.setWindowIcon(QIcon(icons.app_icon(256)))
        self.window.requestOptions.connect(self.open_options)
        self.window.quitRequested.connect(self.quit)
        self.window.hiddenToTray.connect(self._on_hidden)
        self.window.installEventFilter(self)
        self.window.settings_page.hotkeyToggled.connect(self._set_hotkey)
        self._dialog: OptionsDialog | None = None
        self._tray_kind: str | None = None
        self._tray_link: str | None = None

        # 두 번째 실행·linkshare:// 링크를 받는 서버
        QLocalServer.removeServer(SERVER_NAME)
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._on_connection)
        self.server.listen(SERVER_NAME)

        self._build_tray()
        self.hotkey = system.Hotkey(self)
        self.hotkey.pressed.connect(self._from_clipboard)
        app.installNativeEventFilter(self.hotkey)
        if self.settings["hotkey_enabled"]:
            self._set_hotkey(True, quiet=True)

        QGuiApplication.clipboard().dataChanged.connect(lambda: self.check_clipboard(from_change=True))
        self.manager.completed.connect(self._on_completed)
        self.manager.itemChanged.connect(lambda *_: self._tray_tip_later())
        self.manager.listChanged.connect(self._tray_tip_later)
        self._tip_timer = QTimer(self)
        self._tip_timer.setSingleShot(True)
        self._tip_timer.setInterval(1000)
        self._tip_timer.timeout.connect(self._update_tray_tip)

        system.register_protocol()

        # 웹 페이지 연결 (HTML이 이 앱에 받기를 요청)
        self.web_bridge = webapi.WebBridge(self.manager, self.settings, self)
        self.web_bridge.pairRequested.connect(self._ask_pair)
        self.web_bridge.started.connect(self._on_web_started)
        self.web = webapi.WebServer(self.web_bridge)
        if self.settings["web_enabled"]:
            self.web.start()
        self.window.settings_page.webToggled.connect(self._set_web)
        self.window.settings_page.webRevoked.connect(self.web_bridge.revoke_all)
        self.engine.load_version()
        if not minimized or not self.tray_ok:
            self.show_window()
        QTimer.singleShot(300, self.manager.schedule)

    # ---- 창 ----

    def show_window(self) -> None:
        w = self.window
        if w.isMinimized():
            w.showNormal()
        w.show()
        w.raise_()
        w.activateWindow()

    def eventFilter(self, obj, e):
        if obj is self.window and e.type() == QEvent.Type.WindowActivate:
            QTimer.singleShot(150, lambda: self.check_clipboard(from_change=False))
        return False

    def _on_hidden(self, first: bool) -> None:
        if first and self.tray_ok:
            self._notify("트레이에서 계속 받아요",
                         "알림 영역의 링크 공유 아이콘을 누르면 다시 열려요. 완전히 끄려면 아이콘 메뉴 → 종료", "show")

    # ---- 옵션 창 ----

    def open_options(self, link: str | None, from_clipboard: bool, preset: dict | None = None) -> None:
        if self._dialog is not None:
            self._dialog.raise_()
            self._dialog.activateWindow()
            return
        parent = self.window if self.window.isVisible() else None
        d = OptionsDialog(self.settings, self.fetcher, link, from_clipboard, parent, preset=preset)
        d.setWindowIcon(QIcon(icons.app_icon(256)))
        if parent is None:
            d.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._dialog = d
        d.show()
        d.raise_()
        d.activateWindow()

        def done(code):
            self._dialog = None
            req = d.result_request
            d.deleteLater()
            if code and req:
                self.manager.enqueue(req.url, req.title, req.media_type, req.resolution, req.sample_rate)
                if self.window.isVisible():
                    self.window.set_filter("ALL") if self.window.filter == "COMPLETED" else None
                    self.window.toast("리스트에 추가했어요")
                else:
                    self._notify("다운로드를 시작해요", req.title or urls.short_display(req.url), "show")

        d.finished.connect(done)

    def _from_clipboard(self) -> None:
        link = urls.extract_url(QGuiApplication.clipboard().text())
        if link:
            self.settings.set("last_clipboard_link", link)
            self.window.dismiss_clip()
        self.open_options(link, bool(link))

    def check_clipboard(self, from_change: bool) -> None:
        cb = QGuiApplication.clipboard()
        if cb.ownsClipboard():
            return  # 이 앱에서 복사한 것 (링크 복사·북마크 버튼 복사)
        link = urls.youtube_link_in(cb.text())
        if not link or link == self.settings["last_clipboard_link"]:
            return
        self.settings.set("last_clipboard_link", link)  # 같은 링크는 한 번만
        self.window.show_clip(link)
        active = self.window.isVisible() and self.window.isActiveWindow()
        if from_change and not active and self.settings["clipboard_watch"] and self.tray_ok:
            self._tray_link = link
            self._notify("복사한 YouTube 링크가 있어요", "여기를 눌러 바로 받기", "clip")

    # ---- 다른 실행에서 온 요청 ----

    def _on_connection(self) -> None:
        sock = self.server.nextPendingConnection()
        if not sock:
            return

        def read():
            raw = bytes(sock.readAll()).decode("utf-8", "replace")
            try:
                msg = json.loads(raw) if raw else {}
            except ValueError:
                msg = {}
            link = msg.get("url")
            if link:
                if msg.get("show", True) and not self.window.isVisible():
                    pass  # 링크만 받을 때는 옵션 창만 띄운다
                preset = msg.get("preset") if isinstance(msg.get("preset"), dict) else {}
                self.open_options(link, False, preset)
            elif msg.get("show", True):
                self.show_window()
            sock.deleteLater()

        if sock.bytesAvailable():
            read()
        else:
            sock.readyRead.connect(read)

    # ---- 트레이 ----

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(QIcon(icons.app_icon(64)), self)
        self.tray.setToolTip("링크 공유")
        m = QMenu()
        m.addAction("링크 공유 열기", self.show_window)
        m.addAction(f"복사한 링크 다운로드  ({system.Hotkey.LABEL})", self._from_clipboard)
        m.addAction("링크 직접 입력", lambda: self.open_options(None, False))
        m.addSeparator()
        m.addAction("설정", lambda: (self.show_window(), self.window.open_settings()))
        m.addSeparator()
        m.addAction("종료", self.quit)
        self._tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.messageClicked.connect(self._on_message_clicked)
        if self.tray_ok:
            self.tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def _notify(self, title: str, text: str, kind: str) -> None:
        if not self.tray_ok:
            return
        self._tray_kind = kind
        self.tray.showMessage(title, text, QIcon(icons.app_icon(64)), 6000)

    def _on_message_clicked(self) -> None:
        if self._tray_kind == "clip" and self._tray_link:
            link, self._tray_link = self._tray_link, None
            self.window.dismiss_clip()
            self.open_options(link, True)
        else:
            self.show_window()

    def _on_completed(self, item_id: int) -> None:
        if self.window.isVisible() and self.window.isActiveWindow():
            return
        item = self.db.get(item_id)
        if item:
            self._notify("다운로드 완료", item.title or "", "show")

    def _tray_tip_later(self) -> None:
        if not self._tip_timer.isActive():
            self._tip_timer.start()

    def _update_tray_tip(self) -> None:
        running = self.db.count(db.RUNNING)
        queued = self.db.count(db.QUEUED)
        if running or queued:
            tip = f"링크 공유 · {running}개 받는 중" + (f", {queued}개 대기" if queued else "")
            if self.manager.waiting_for_network:
                tip = "링크 공유 · Wi-Fi 연결 대기 중"
        else:
            tip = "링크 공유"
        self.tray.setToolTip(tip)

    # ---- 웹 페이지 연결 ----

    def _set_web(self, on: bool) -> None:
        self.settings.set("web_enabled", on)
        if on:
            if not self.web.start():
                self.window.toast("연결 창구를 열지 못했어요 (포트 47321~47323 사용 중)")
        else:
            self.web.stop()

    def _ask_pair(self, origin: str, answer) -> None:
        """처음 연결하는 웹 페이지는 사용자가 허용해야 한다"""
        self.show_window()
        shown = "이 PC의 HTML 파일" if origin in ("null", "file://") else origin
        box = QMessageBox(self.window)
        box.setWindowTitle("웹 페이지 연결")
        box.setText("웹 페이지가 링크 공유에 연결하려고 해요")
        box.setInformativeText(f"{shown}\n\n허용하면 이 페이지에서 받기를 요청하고 진행 상황을 볼 수 있어요. "
                               "모르는 페이지라면 거절하세요. 설정에서 언제든 해제할 수 있어요.")
        yes = box.addButton("허용", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("거절", QMessageBox.ButtonRole.RejectRole)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.exec()
        answer(box.clickedButton() is yes)

    def _on_web_started(self, item_id: int) -> None:
        item = self.db.get(item_id)
        if self.window.isVisible():
            self.window.toast("웹 페이지에서 받기를 시작했어요")
        elif item:
            self._notify("웹 페이지에서 받기 시작", item.title or urls.short_display(item.url), "show")

    # ---- 단축키 ----

    def _set_hotkey(self, on: bool, quiet: bool = False) -> None:
        if not paths.IS_WINDOWS:
            return
        if on:
            if not self.hotkey.register() and not quiet:
                self.window.toast(f"다른 프로그램이 {system.Hotkey.LABEL}를 쓰고 있어 켤 수 없어요")
        else:
            self.hotkey.unregister()

    # ---- 종료 ----

    def quit(self) -> None:
        n = self.manager.running_count()
        if n:
            self.show_window()
            box = QMessageBox(self.window)
            box.setWindowTitle("종료")
            box.setText(f"{n}개를 받는 중이에요. 종료할까요?")
            box.setInformativeText("받던 부분은 남겨 두고, 다음에 앱을 열면 이어서 받아요.")
            yes = box.addButton("종료", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("계속 받기", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is not yes:
                return
        self.manager.shutdown()
        self.web.stop()
        self.hotkey.unregister()
        self.tray.hide()
        self.server.close()
        self.app.quit()


def main() -> int:
    link, minimized, preset = parse_args(sys.argv)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("링크 공유")
    app.setOrganizationName("LinkShare")
    app.setApplicationDisplayName("링크 공유")
    if paths.IS_WINDOWS:
        try:  # 작업 표시줄에 파이썬 아이콘 대신 앱 아이콘
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LinkShare.PC")
        except Exception:
            pass
    if send_to_running(link, minimized, preset):
        return 0
    app.setQuitOnLastWindowClosed(False)
    theme.apply(app)
    app.setWindowIcon(QIcon(icons.app_icon(256)))
    ctl = Controller(app, minimized)
    app.aboutToQuit.connect(ctl.manager.shutdown)
    if link:
        QTimer.singleShot(200, lambda: ctl.open_options(link, False, preset))
    return app.exec()
