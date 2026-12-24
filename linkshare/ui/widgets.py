"""공용 위젯: 스위치, 아이콘 버튼, 둥근 썸네일, 말줄임 라벨, 아래 안내(토스트), 시각 표시."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import icons
from .theme import C


def label(text: str = "", role: str | None = None, size: float | None = None, bold: bool = False,
          wrap: bool = False) -> QLabel:
    l = QLabel(text)
    if role:
        l.setProperty("role", role)
    f = l.font()
    if size:
        f.setPointSizeF(size)
    if bold:
        f.setBold(True)
    l.setFont(f)
    l.setWordWrap(wrap)
    return l


def card(name: str = "Card") -> QFrame:
    f = QFrame()
    f.setObjectName(name)
    return f


def divider() -> QFrame:
    f = QFrame()
    f.setObjectName("Divider")
    f.setFrameShape(QFrame.Shape.NoFrame)
    return f


def icon_button(name: str, tip: str, color: str | None = None, size: int = 40, icon_size: int = 22) -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.icon(name, color or C["text"], icon_size))
    b.setIconSize(QSize(icon_size, icon_size))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def format_time(ts: float | None) -> str:
    """"12월 15일 오후 6:20", 올해가 아니면 연도 포함"""
    if not ts:
        return ""
    d = datetime.fromtimestamp(ts)
    ampm = "오전" if d.hour < 12 else "오후"
    h = d.hour % 12 or 12
    year = "" if d.year == datetime.now().year else f"{d.year}년 "
    return f"{year}{d.month}월 {d.day}일 {ampm} {h}:{d.minute:02d}"


class ElidedLabel(QLabel):
    """너비에 맞게 최대 N줄, 넘치면 …"""

    def __init__(self, text: str = "", lines: int = 1, parent=None):
        super().__init__(parent)
        self._full = text
        self._lines = lines
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setWordWrap(lines > 1)
        self._refresh()

    def setFullText(self, text: str) -> None:
        if text != self._full:
            self._full = text
            self.setToolTip(text if len(text) > 30 else "")
            self._refresh()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refresh()

    def _refresh(self) -> None:
        fm = self.fontMetrics()
        w = max(40, self.width())
        if self._lines <= 1:
            self.setText(fm.elidedText(self._full, Qt.TextElideMode.ElideRight, w))
            return
        # 단어 단위로 줄을 채우고 마지막 줄만 말줄임
        words, out, cur = list(self._full), [], ""
        for ch in words:
            if fm.horizontalAdvance(cur + ch) > w and cur:
                out.append(cur)
                cur = ch
                if len(out) == self._lines - 1:
                    break
            else:
                cur += ch
        rest = self._full[len("".join(out)):]
        out.append(fm.elidedText(rest, Qt.TextElideMode.ElideRight, w))
        self.setText("\n".join(out[: self._lines]))
        self.setMinimumHeight(fm.lineSpacing() * min(self._lines, len(out)))


class Thumb(QLabel):
    """둥근 모서리 16:9 썸네일. 없으면 빈 칸(옅은 회색)."""

    def __init__(self, w: int = 120, h: int = 68, radius: int = 10, parent=None):
        super().__init__(parent)
        self._w, self._h, self._r = w, h, radius
        self._path: str | None = None
        self._pm: QPixmap | None = None
        self._placeholder_icon: str | None = None
        self.setFixedSize(w, h)

    def setPlaceholderIcon(self, name: str | None) -> None:
        self._placeholder_icon = name
        self.update()

    def setImagePath(self, path: str | None) -> None:
        if path == self._path:
            return
        self._path = path
        pm = QPixmap(path) if path else QPixmap()
        self._pm = pm if not pm.isNull() else None
        self.update()

    def setImageData(self, data: bytes) -> None:
        pm = QPixmap()
        pm.loadFromData(data)
        self._path = None
        self._pm = pm if not pm.isNull() else None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, self._r, self._r)
        p.setClipPath(path)
        p.fillPath(path, QColor(C["surface2"]))
        if self._pm:
            src = self._pm
            # 가운데를 잘라 16:9로 채운다 (hqdefault는 4:3에 검은 띠가 있음)
            scale = max(rect.width() / src.width(), rect.height() / src.height())
            sw, sh = rect.width() / scale, rect.height() / scale
            p.drawPixmap(rect, src, QRectF((src.width() - sw) / 2, (src.height() - sh) / 2, sw, sh))
        elif self._placeholder_icon:
            s = min(28, int(self.height() * 0.42))
            pm = icons.pixmap(self._placeholder_icon, C["faint"], s, 2.0)
            p.drawPixmap(int((self.width() - s) / 2), int((self.height() - s) / 2), pm)
        p.end()


class Toggle(QAbstractButton):
    """머티리얼 스위치 (켜짐: 레드)"""

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 28)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, on: bool):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def getPos(self):
        return self._pos

    def setPos(self, v):
        self._pos = v
        self.update()

    pos = Property(float, getPos, setPos)

    def sizeHint(self):
        return QSize(46, 28)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = QColor(C["primary"])
        off = QColor(C["track"])
        t = self._pos
        track = QColor(
            int(off.red() + (on.red() - off.red()) * t),
            int(off.green() + (on.green() - off.green()) * t),
            int(off.blue() + (on.blue() - off.blue()) * t),
        )
        r = QRectF(1, 3, 44, 22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(r, 11, 11)
        d = 16 + 2 * t
        x = 4 + t * (44 - 6 - d) + (1 - t) * 1
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 3 + (22 - d) / 2, d, d))
        p.end()


class Toast(QLabel):
    """창 아래쪽 안내 한 줄. 3초 뒤 사라진다."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade)

    def show_message(self, text: str, ms: int = 3200) -> None:
        self.setText(text)
        pw = self.parentWidget().width()
        w = min(pw - 32, 440)
        self.setFixedWidth(w)
        self.adjustSize()
        self.move(int((pw - w) / 2), self.parentWidget().height() - self.height() - 24)
        self._anim.stop()
        self._fx.setOpacity(1.0)
        self.show()
        self.raise_()
        self._timer.start(ms)

    def _fade(self):
        self._anim.setDuration(250)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self.hide)
        self._anim.start()


def status_chip() -> QLabel:
    l = QLabel()
    l.setObjectName("Chip")
    return l


def set_chip(l: QLabel, text: str, kind: str) -> None:
    """kind: done / failed / running / queued"""
    colors = {
        "done": (C["success_soft"], C["success"]),
        "failed": (C["primary_soft"], C["error"]),
        "running": (C["primary_soft"], C["on_primary_soft"]),
        "queued": (C["surface2"], C["muted"]),
    }[kind]
    l.setText(text)
    l.setStyleSheet(f"QLabel#Chip {{ background: {colors[0]}; color: {colors[1]}; }}")
