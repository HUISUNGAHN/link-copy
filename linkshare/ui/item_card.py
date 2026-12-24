"""리스트 항목 카드: 썸네일 120×68, 제목, 형식·시각, 상태 칩 / 진행률+취소 / 실패 사유+자세히+다시 시도."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import db, options
from . import icons
from .theme import C
from .widgets import ElidedLabel, Thumb, format_time, icon_button, set_chip, status_chip


class ItemCard(QFrame):
    clicked = Signal(int)          # 완료 → 재생 / 선택 모드 → 선택 토글
    ctrlClicked = Signal(int)      # 선택 모드 시작
    contextRequested = Signal(int, object)
    retryRequested = Signal(int)
    cancelRequested = Signal(int)
    detailRequested = Signal(int)

    def __init__(self, item: db.Item, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.item_id = item.id
        self._status = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.contextRequested.emit(self.item_id, self.mapToGlobal(pos)))

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 12, 14, 12)
        row.setSpacing(12)

        self.check = QCheckBox()
        self.check.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.check.hide()
        row.addWidget(self.check, 0, Qt.AlignmentFlag.AlignVCenter)

        self.thumb = Thumb(120, 68, 10)
        row.addWidget(self.thumb, 0, Qt.AlignmentFlag.AlignTop)

        col = QVBoxLayout()
        col.setSpacing(4)
        col.setContentsMargins(0, 0, 0, 0)
        self.title = ElidedLabel("", lines=2)
        f = self.title.font()
        f.setPointSizeF(10.5)
        f.setBold(True)
        self.title.setFont(f)
        col.addWidget(self.title)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        self.meta = ElidedLabel("", lines=1)
        self.meta.setProperty("role", "muted")
        mf = self.meta.font()
        mf.setPointSizeF(9)
        self.meta.setFont(mf)
        meta_row.addWidget(self.meta, 1)
        self.chip = status_chip()
        meta_row.addWidget(self.chip, 0)
        col.addLayout(meta_row)

        # 진행 중: 진행률 바 + % + 취소
        self.progress_row = QWidget()
        pr = QHBoxLayout(self.progress_row)
        pr.setContentsMargins(0, 2, 0, 0)
        pr.setSpacing(10)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        pr.addWidget(self.bar, 1)
        self.percent = QLabel("0%")
        self.percent.setProperty("role", "muted")
        self.percent.setMinimumWidth(38)
        self.percent.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        pr.addWidget(self.percent)
        self.cancel = icon_button("close", "취소", C["muted"], 30, 16)
        self.cancel.clicked.connect(lambda: self.cancelRequested.emit(self.item_id))
        pr.addWidget(self.cancel)
        col.addWidget(self.progress_row)

        # 실패: 사유 + 자세히 + 다시 시도
        self.fail_row = QWidget()
        fr = QHBoxLayout(self.fail_row)
        fr.setContentsMargins(0, 0, 0, 0)
        fr.setSpacing(6)
        self.reason = ElidedLabel("", lines=1)
        self.reason.setProperty("role", "error")
        rf = self.reason.font()
        rf.setPointSizeF(9)
        self.reason.setFont(rf)
        fr.addWidget(self.reason, 1)
        self.detail_btn = QPushButton("자세히")
        self.detail_btn.setProperty("kind", "text")
        self.detail_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.detail_btn.clicked.connect(lambda: self.detailRequested.emit(self.item_id))
        fr.addWidget(self.detail_btn)
        self.retry_btn = QPushButton("  다시 시도")
        self.retry_btn.setProperty("kind", "small")
        self.retry_btn.setIcon(icons.icon("retry", C["text"], 15))
        self.retry_btn.setIconSize(QSize(15, 15))
        self.retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_btn.clicked.connect(lambda: self.retryRequested.emit(self.item_id))
        fr.addWidget(self.retry_btn)
        col.addWidget(self.fail_row)
        col.addStretch(1)

        row.addLayout(col, 1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.update_item(item, 0.0, waiting_wifi=False, cooldown=False)

    def set_selection(self, mode: bool, selected: bool) -> None:
        self.check.setVisible(mode)
        self.check.setChecked(selected)
        if self.property("selected") != selected:
            self.setProperty("selected", selected)
            self.style().unpolish(self)
            self.style().polish(self)

    def update_item(self, item: db.Item, progress: float, waiting_wifi: bool, cooldown: bool) -> None:
        self.item = item
        is_audio = item.media_type == options.AUDIO
        self.title.setFullText(item.title or item.url)
        label = options.option_label(item.media_type, item.resolution, item.sample_rate)
        when = format_time(item.finished_at) if item.status in (db.COMPLETED, db.FAILED) else ""
        self.meta.setFullText(f"{label} · {when}" if when else label)
        self.thumb.setPlaceholderIcon("music" if is_audio else "video")
        self.thumb.setImagePath(item.thumbnail_path)

        running = item.status == db.RUNNING
        failed = item.status == db.FAILED
        self.progress_row.setVisible(running)
        self.fail_row.setVisible(failed)
        if item.status == db.COMPLETED:
            set_chip(self.chip, "완료 · 눌러서 재생", "done")
        elif failed:
            set_chip(self.chip, "실패", "failed")
            self.reason.setFullText(item.error or "실패")
        elif running:
            set_chip(self.chip, "받는 중", "running")
            value = max(progress, item.progress or 0.0)
            self.bar.setValue(int(value * 10))
            self.percent.setText(f"{int(value)}%")
        elif waiting_wifi:
            set_chip(self.chip, "Wi-Fi 연결 대기 중", "queued")
        elif cooldown:
            set_chip(self.chip, "잠시 후 이어서 받아요", "queued")
        else:
            set_chip(self.chip, "대기 중", "queued")
        self.setToolTip("눌러서 재생 · 오른쪽 클릭: 메뉴" if item.status == db.COMPLETED else "오른쪽 클릭: 메뉴")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.ctrlClicked.emit(self.item_id)
            else:
                self.clicked.emit(self.item_id)
        super().mouseReleaseEvent(e)
