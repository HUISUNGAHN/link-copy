"""메인 창: 다운로드 리스트(A안) + 설정 화면."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from .. import db, options, paths, urls
from . import icons
from .item_card import ItemCard
from .player import PlayerWindow, open_externally
from .settings_page import SettingsPage
from .theme import C
from .widgets import ElidedLabel, Toast, card, icon_button, label

FILTERS = [("ALL", "전체"), ("ACTIVE", "진행 중"), ("COMPLETED", "완료"), ("FAILED", "실패")]


def _matches(f: str, item: db.Item) -> bool:
    if f == "ACTIVE":
        return item.status in (db.QUEUED, db.RUNNING)
    if f == "COMPLETED":
        return item.status == db.COMPLETED
    if f == "FAILED":
        return item.status == db.FAILED
    return True


class MainWindow(QMainWindow):
    requestOptions = Signal(object, bool)   # (링크 또는 None, 복사한 링크인지)
    quitRequested = Signal()
    hiddenToTray = Signal(bool)             # 처음 숨길 때 True (트레이 안내)

    def __init__(self, manager, settings, eng, tray_available: bool):
        super().__init__()
        self.manager = manager
        self.settings = settings
        self.tray_available = tray_available
        self.setWindowTitle("링크 공유")
        self.setWindowIcon(icons.icon("download", C["primary"]))
        self.resize(620, 820)
        self.setMinimumSize(440, 560)
        self.cards: dict[int, ItemCard] = {}
        self.selected: set[int] = set()
        self.filter = "ALL"
        self.clip_link: str | None = None
        self._players: list[PlayerWindow] = []

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        rv = QVBoxLayout(root)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        self.stack = QStackedWidget()
        rv.addWidget(self.stack)

        # ---- 리스트 화면 ----
        self.list_page = QWidget()
        self.list_page.setObjectName("Page")
        lv = QVBoxLayout(self.list_page)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)
        self.header = self._build_header()
        self.sel_header = self._build_selection_header()
        lv.addWidget(self.header)
        lv.addWidget(self.sel_header)
        self.sel_header.hide()

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        hh = QHBoxLayout(holder)
        hh.setContentsMargins(0, 0, 0, 0)
        self.body = QWidget()
        self.body.setMaximumWidth(780)
        hh.addWidget(self.body)
        self.col = QVBoxLayout(self.body)
        self.col.setContentsMargins(20, 4, 20, 88)
        self.col.setSpacing(10)
        self.scroll.setWidget(holder)
        lv.addWidget(self.scroll, 1)

        self.clip_card = self._build_clip_card()
        self.banner = self._build_banner()
        self.filter_row, self.filter_buttons = self._build_filters()
        self.empty_filter = label("이 항목에 해당하는 다운로드가 없어요", "muted")
        self.empty_filter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_filter.setMinimumHeight(120)
        self.cards_box = QWidget()
        self.cards_col = QVBoxLayout(self.cards_box)
        self.cards_col.setContentsMargins(0, 0, 0, 0)
        self.cards_col.setSpacing(10)
        self.empty_guide = self._build_empty_guide()
        for w in (self.clip_card, self.banner, self.filter_row, self.cards_box, self.empty_filter, self.empty_guide):
            self.col.addWidget(w)
        self.col.addStretch(1)

        self.top_btn = QToolButton(self.list_page)
        self.top_btn.setObjectName("Fab")
        self.top_btn.setIcon(icons.icon("up", C["text"], 22))
        self.top_btn.setIconSize(QSize(22, 22))
        self.top_btn.setFixedSize(44, 44)
        self.top_btn.setToolTip("맨 위로 (Home)")
        self.top_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.top_btn.clicked.connect(self.scroll_to_top)
        self.top_btn.hide()
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)

        self.stack.addWidget(self.list_page)

        # ---- 설정 화면 ----
        self.settings_page = SettingsPage(settings, eng)
        self.settings_page.back.connect(lambda: self.stack.setCurrentWidget(self.list_page))
        self.settings_page.message.connect(self.toast)
        self.settings_page.networkChanged.connect(manager.schedule)
        self.stack.addWidget(self.settings_page)

        self.toast_label = Toast(root)

        # ---- 단축키 ----
        QShortcut(QKeySequence(Qt.Key.Key_F5), self, self.refresh)
        QShortcut(QKeySequence("Ctrl+R"), self, self.refresh)
        QShortcut(QKeySequence("Ctrl+N"), self, lambda: self.requestOptions.emit(None, False))
        QShortcut(QKeySequence.StandardKey.Paste, self, self._paste)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._escape)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, self._confirm_delete)
        QShortcut(QKeySequence.StandardKey.SelectAll, self, self._select_all_shortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Home), self, self.scroll_to_top)
        QShortcut(QKeySequence("Ctrl+,"), self, self.open_settings)

        manager.listChanged.connect(self.reload)
        manager.itemChanged.connect(self.update_item)
        manager.stateChanged.connect(self.reload)
        manager.message.connect(self.toast)
        self.reload()

    # ---- 만들기 ----

    def _build_header(self) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(20, 16, 12, 8)
        h.setSpacing(4)
        logo = QLabel()
        logo.setPixmap(icons.app_icon(64).scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation))
        logo.setFixedSize(32, 32)
        h.addWidget(logo)
        h.addSpacing(8)
        h.addWidget(label("링크 공유", "title"))
        h.addStretch(1)
        add = icon_button("plus", "링크 직접 입력 (Ctrl+N)")
        add.clicked.connect(lambda: self.requestOptions.emit(None, False))
        ref = icon_button("refresh", "새로고침 (F5) — 파일이 지워진 완료 항목 정리")
        ref.clicked.connect(self.refresh)
        st = icon_button("settings", "설정")
        st.clicked.connect(self.open_settings)
        for b in (add, ref, st):
            h.addWidget(b)
        return w

    def _build_selection_header(self) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(12, 16, 12, 8)
        h.setSpacing(6)
        close = icon_button("close", "선택 해제 (Esc)")
        close.clicked.connect(self.clear_selection)
        h.addWidget(close)
        self.sel_label = label("", "title")
        h.addWidget(self.sel_label)
        h.addStretch(1)
        all_b = QPushButton("전체 선택")
        all_b.setProperty("kind", "text")
        all_b.setCursor(Qt.CursorShape.PointingHandCursor)
        all_b.clicked.connect(self.select_all)
        h.addWidget(all_b)
        trash = icon_button("trash", "선택 항목 삭제 (Delete)", C["error"])
        trash.clicked.connect(self._confirm_delete)
        h.addWidget(trash)
        return w

    def _build_clip_card(self) -> QFrame:
        f = QFrame()
        f.setObjectName("ClipCard")
        h = QHBoxLayout(f)
        h.setContentsMargins(16, 12, 10, 12)
        h.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("link", C["primary"], 22))
        h.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label("복사한 YouTube 링크가 있어요", size=10.5, bold=True))
        self.clip_text = ElidedLabel("", lines=1)
        self.clip_text.setProperty("role", "muted")
        col.addWidget(self.clip_text)
        h.addLayout(col, 1)
        get = QPushButton("받기")
        get.setProperty("kind", "small")
        get.setStyleSheet(f"QPushButton {{ background: {C['primary']}; color: {C['on_primary']}; }}"
                          f"QPushButton:hover {{ background: {C['primary_hover']}; }}")
        get.setCursor(Qt.CursorShape.PointingHandCursor)
        get.clicked.connect(self._take_clip)
        h.addWidget(get)
        x = icon_button("close", "닫기", C["muted"], 34, 18)
        x.clicked.connect(self.dismiss_clip)
        h.addWidget(x)
        f.hide()
        return f

    def _build_banner(self) -> QFrame:
        f = QFrame()
        f.setObjectName("Banner")
        h = QHBoxLayout(f)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("wifi", C["on_info_soft"], 18))
        h.addWidget(ic)
        t = label("Wi-Fi·유선에서만 받도록 설정돼 있어요. 연결되면 이어서 받아요", wrap=True)
        h.addWidget(t, 1)
        f.hide()
        return f

    def _build_filters(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(8)
        buttons = {}
        for key, name in FILTERS:
            b = QPushButton(name)
            b.setProperty("chip", "true")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.set_filter(k))
            h.addWidget(b)
            buttons[key] = b
        h.addStretch(1)
        buttons["ALL"].setChecked(True)
        return w, buttons

    def _build_empty_guide(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 18, 4, 0)
        v.setSpacing(14)
        v.addWidget(label("YouTube 영상을\n세 가지 방법으로 받으세요", "h1"))
        self.guide_sub = label("", "muted", 9.5, wrap=True)
        v.addWidget(self.guide_sub)
        steps = [
            ("북마크 버튼으로 바로 받기",
             "YouTube 영상 화면에서 북마크바의 \"링크 공유로 받기\"를 누르면 옵션 창이 바로 열려요.", "설정 방법"),
            ("링크 복사 → 알림 누르기",
             "YouTube에서 \"공유 → 복사\"를 누르면 알림이 떠요. 단축키 Ctrl+Alt+Y로도 바로 열려요.", None),
            ("이 창에서 붙여넣기", "아래 버튼을 누르거나 Ctrl+V로 링크를 붙여넣으세요.", None),
        ]
        for i, (title, desc, action) in enumerate(steps, 1):
            c = card()
            h = QHBoxLayout(c)
            h.setContentsMargins(16, 14, 16, 14)
            h.setSpacing(14)
            num = QLabel(str(i))
            num.setFixedSize(32, 32)
            num.setAlignment(Qt.AlignmentFlag.AlignCenter)
            num.setStyleSheet(f"background: {C['primary_soft']}; color: {C['on_primary_soft']};"
                              " border-radius: 16px; font-weight: 700;")
            h.addWidget(num, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(label(title, size=10.5, bold=True))
            col.addWidget(label(desc, "muted", 9.5, wrap=True))
            if action:
                b = QPushButton(action)
                b.setProperty("kind", "text")
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(self.open_settings)
                col.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            h.addLayout(col, 1)
            v.addWidget(c)
        paste = QPushButton("  링크 붙여넣기")
        paste.setProperty("kind", "primary")
        paste.setIcon(icons.icon("plus", C["on_primary"], 20))
        paste.setIconSize(QSize(20, 20))
        paste.setCursor(Qt.CursorShape.PointingHandCursor)
        paste.clicked.connect(lambda: self.requestOptions.emit(None, False))
        v.addSpacing(6)
        v.addWidget(paste)
        return w

    # ---- 리스트 ----

    def reload(self) -> None:
        items = self.manager.db.all()
        ids = {i.id for i in items}
        self.selected &= ids
        for gone in set(self.cards) - ids:
            c = self.cards.pop(gone)
            c.setParent(None)
            c.deleteLater()
        # 순서대로 다시 배치
        while self.cards_col.count():
            self.cards_col.takeAt(0)
        visible = 0
        for item in items:
            c = self.cards.get(item.id)
            if not c:
                c = ItemCard(item)
                c.clicked.connect(self._on_card_click)
                c.ctrlClicked.connect(self.toggle_select)
                c.contextRequested.connect(self._context_menu)
                c.retryRequested.connect(self.manager.retry)
                c.cancelRequested.connect(lambda i: self.manager.delete([i]))
                c.detailRequested.connect(self._show_detail)
                self.cards[item.id] = c
            self._apply(c, item)
            show = _matches(self.filter, item)
            c.setVisible(show)
            visible += show
            self.cards_col.addWidget(c)

        has_items = bool(items)
        self.empty_guide.setVisible(not has_items)
        self.filter_row.setVisible(has_items)
        self.cards_box.setVisible(has_items)
        self.empty_filter.setVisible(has_items and visible == 0)
        self.banner.setVisible(self.manager.waiting_for_network)
        v, a = self.settings.video_dir(), self.settings.audio_dir()
        self.guide_sub.setText(f"받은 파일은 {v}에 저장돼요." if v == a else f"영상은 {v}, 음성은 {a}에 저장돼요.")
        self._update_counts(items)
        self._update_selection_ui()

    def _apply(self, c: ItemCard, item: db.Item) -> None:
        c.update_item(item, self.manager.progress.get(item.id, 0.0),
                      waiting_wifi=self.manager.waiting_for_network and item.status == db.QUEUED,
                      cooldown=self.manager.in_cooldown() and item.status == db.QUEUED)
        c.set_selection(bool(self.selected), item.id in self.selected)

    def update_item(self, item_id: int) -> None:
        item = self.manager.db.get(item_id)
        c = self.cards.get(item_id)
        if not item or not c:
            return
        before = c.item.status
        self._apply(c, item)
        if before != item.status:
            c.setVisible(_matches(self.filter, item))
            self._update_counts(self.manager.db.all())

    def _update_counts(self, items: list[db.Item]) -> None:
        for key, name in FILTERS:
            n = sum(1 for i in items if _matches(key, i))
            self.filter_buttons[key].setText(f"{name} {n}")

    def set_filter(self, key: str) -> None:
        self.filter = key
        for k, b in self.filter_buttons.items():
            b.setChecked(k == key)
        self.reload()

    def scroll_to_top(self) -> None:
        self.scroll.verticalScrollBar().setValue(0)

    def _on_scroll(self, v: int) -> None:
        self.top_btn.setVisible(v > 160)
        self._place_fab()

    def _place_fab(self) -> None:
        p = self.list_page
        self.top_btn.move(p.width() - self.top_btn.width() - 24, p.height() - self.top_btn.height() - 24)
        self.top_btn.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_fab()

    def refresh(self) -> None:
        n = self.manager.refresh()
        self.reload()
        self.toast(f"파일이 없는 완료 항목 {n}개를 정리했어요" if n else "리스트가 최신 상태예요")

    def toast(self, text: str) -> None:
        self.toast_label.show_message(text)

    def open_settings(self) -> None:
        self.clear_selection()
        self.stack.setCurrentWidget(self.settings_page)

    # ---- 선택 삭제 ----

    def toggle_select(self, item_id: int) -> None:
        if item_id in self.selected:
            self.selected.discard(item_id)
        else:
            self.selected.add(item_id)
        self._update_selection_ui()

    def select_all(self) -> None:
        self.selected = {i for i, c in self.cards.items() if c.isVisible()}
        self._update_selection_ui()

    def clear_selection(self) -> None:
        self.selected.clear()
        self._update_selection_ui()

    def _update_selection_ui(self) -> None:
        mode = bool(self.selected)
        self.header.setVisible(not mode)
        self.sel_header.setVisible(mode)
        self.sel_label.setText(f"{len(self.selected)}개 선택")
        for i, c in self.cards.items():
            c.set_selection(mode, i in self.selected)
        if mode:
            self.clip_card.hide()
        elif self.clip_link:
            self.clip_card.show()

    def _select_all_shortcut(self) -> None:
        if self.stack.currentWidget() is self.list_page and self.cards:
            self.select_all()

    def _confirm_delete(self, ids: list[int] | None = None) -> None:
        ids = list(ids if ids else self.selected)
        if not ids:
            return
        running = any(self.manager.db.get(i) and self.manager.db.get(i).status in (db.RUNNING, db.QUEUED) for i in ids)
        box = QMessageBox(self)
        box.setWindowTitle("삭제")
        box.setText(f"{len(ids)}개 항목을 리스트에서 지울까요?")
        box.setInformativeText("저장된 파일은 지워지지 않아요." + (" 진행 중인 다운로드는 취소돼요." if running else ""))
        yes = box.addButton("삭제", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.manager.delete(ids)
            self.selected -= set(ids)
            self.reload()
            self.toast(f"{len(ids)}개 항목을 지웠어요")

    def _escape(self) -> None:
        if self.selected:
            self.clear_selection()
        elif self.stack.currentWidget() is self.settings_page:
            self.stack.setCurrentWidget(self.list_page)

    # ---- 항목 동작 ----

    def _on_card_click(self, item_id: int) -> None:
        if self.selected:
            self.toggle_select(item_id)
            return
        item = self.manager.db.get(item_id)
        if not item:
            return
        if item.status == db.COMPLETED:
            self.play(item)
        elif item.status == db.FAILED:
            self._show_detail(item_id)

    def play(self, item: db.Item) -> None:
        if not item.output_path:
            return
        w = PlayerWindow(item.output_path, item.title or Path(item.output_path).stem,
                         item.media_type == options.AUDIO, item.thumbnail_path)
        self._players.append(w)
        w.destroyed.connect(lambda *_: self._players.remove(w) if w in self._players else None)
        w.show()

    def _context_menu(self, item_id: int, pos) -> None:
        item = self.manager.db.get(item_id)
        if not item:
            return
        m = QMenu(self)
        if item.status == db.COMPLETED and item.output_path:
            m.addAction("재생", lambda: self.play(item))
            m.addAction("다른 앱에서 열기", lambda: open_externally(item.output_path))
            m.addAction("폴더에서 보기", lambda: self._reveal(item.output_path))
            m.addSeparator()
        if item.status == db.FAILED:
            m.addAction("다시 시도", lambda: self.manager.retry(item_id))
            m.addAction("자세히", lambda: self._show_detail(item_id))
            m.addSeparator()
        if item.status in (db.RUNNING, db.QUEUED):
            m.addAction("취소", lambda: self.manager.delete([item_id]))
            m.addSeparator()
        m.addAction("링크 복사", lambda: QGuiApplication.clipboard().setText(item.url))
        m.addAction("선택 (Ctrl+클릭)", lambda: self.toggle_select(item_id))
        m.addAction("리스트에서 삭제", lambda: self._confirm_delete([item_id]))
        m.exec(pos)

    def _reveal(self, path: str) -> None:
        if paths.IS_WINDOWS:
            subprocess.Popen(["explorer", "/select,", str(Path(path))])
        else:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))

    def _show_detail(self, item_id: int) -> None:
        item = self.manager.db.get(item_id)
        if not item:
            return
        d = QDialog(self)
        d.setWindowTitle("실패 사유")
        d.setMinimumSize(520, 340)
        v = QVBoxLayout(d)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)
        v.addWidget(label(item.error or "실패", size=11, bold=True, wrap=True))
        hint = ""
        if options.is_bot_check(item.error_detail):
            hint = ("YouTube가 짧은 시간에 요청이 많다고 판단했어요. 3분쯤 뒤 다시 시도하고, 계속되면 VPN·회사망 대신 "
                    "집 Wi-Fi나 휴대폰 핫스팟을 써 보세요.")
        elif options.is_forbidden(item.error_detail):
            hint = "설정 → 다운로드 엔진에서 \"지금 확인\"으로 업데이트한 뒤 다시 시도해 보세요."
        if hint:
            v.addWidget(label(hint, "muted", 9.5, wrap=True))
        text = QPlainTextEdit(item.error_detail or item.error or "")
        text.setReadOnly(True)
        text.setStyleSheet(f"background: {C['surface']}; color: {C['text']}; border: 1px solid {C['border']};"
                           " border-radius: 10px; padding: 6px; font-family: Consolas, monospace; font-size: 9pt;")
        v.addWidget(text, 1)
        row = QHBoxLayout()
        copy = QPushButton("내용 복사")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(item.error_detail or item.error or ""))
        retry = QPushButton("다시 시도")
        retry.setStyleSheet(f"QPushButton {{ background: {C['primary']}; color: {C['on_primary']}; }}")
        retry.clicked.connect(lambda: (self.manager.retry(item_id), d.accept()))
        close = QPushButton("닫기")
        close.clicked.connect(d.reject)
        row.addWidget(copy)
        row.addStretch(1)
        row.addWidget(close)
        row.addWidget(retry)
        v.addLayout(row)
        d.exec()

    # ---- 복사한 링크 ----

    def show_clip(self, link: str) -> None:
        self.clip_link = link
        self.clip_text.setFullText(urls.short_display(link))
        self.clip_card.setVisible(not self.selected)

    def dismiss_clip(self) -> None:
        self.clip_link = None
        self.clip_card.hide()

    def _take_clip(self) -> None:
        link = self.clip_link
        self.dismiss_clip()
        if link:
            self.requestOptions.emit(link, True)

    def _paste(self) -> None:
        link = urls.extract_url(QGuiApplication.clipboard().text())
        if self.stack.currentWidget() is self.list_page:
            self.requestOptions.emit(link, bool(link))

    # ---- 창 ----

    def closeEvent(self, e):
        if self.settings["close_to_tray"] and self.tray_available:
            e.ignore()
            self.hide()
            first = not self.settings["tray_hint_shown"]
            if first:
                self.settings.set("tray_hint_shown", True)
            self.hiddenToTray.emit(first)
            return
        e.accept()
        self.quitRequested.emit()
