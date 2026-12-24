"""받은 영상·음성 재생 창: 검은 배경, 위에 뒤로·제목·다른 앱에서 열기, 아래 재생 컨트롤.
음성은 썸네일을 크게 보여 준다. 재생할 수 없으면 안내와 다른 앱에서 열기."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QSlider, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from . import icons
from .widgets import ElidedLabel, Thumb

WHITE = "#FFFFFF"


def _fmt(ms: int) -> str:
    s = max(0, ms // 1000)
    h, m, s = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _btn(name: str, tip: str, size: int = 44, icon_size: int = 22) -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.icon(name, WHITE, icon_size))
    b.setIconSize(QSize(icon_size, icon_size))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setStyleSheet("QToolButton { border-radius: %dpx; background: transparent; }"
                    "QToolButton:hover { background: rgba(255,255,255,0.14); }" % (size // 2))
    return b


def open_externally(path: str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


class PlayerWindow(QWidget):
    def __init__(self, path: str, title: str, is_audio: bool, thumbnail: str | None, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet("PlayerWindow, QWidget#PlayerBg { background: #000000; } QLabel { color: #FFFFFF; }")
        self.setObjectName("PlayerBg")
        self.resize(960, 600 if not is_audio else 560)
        self.path = path

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(8, 8, 12, 8)
        back = _btn("back", "닫기 (Esc)")
        back.clicked.connect(self.close)
        top.addWidget(back)
        top.addSpacing(6)
        t = ElidedLabel(title, lines=1)
        f = t.font()
        f.setPointSizeF(11)
        f.setBold(True)
        t.setFont(f)
        top.addWidget(t, 1)
        ext = QPushButton("  다른 앱에서 열기")
        ext.setIcon(icons.icon("external", WHITE, 16))
        ext.setIconSize(QSize(16, 16))
        ext.setCursor(Qt.CursorShape.PointingHandCursor)
        ext.setStyleSheet("QPushButton { color: #FFFFFF; background: rgba(255,255,255,0.12); border-radius: 16px;"
                          " padding: 0 14px; min-height: 32px; border: none; }"
                          "QPushButton:hover { background: rgba(255,255,255,0.22); }")
        ext.clicked.connect(lambda: open_externally(self.path))
        top.addWidget(ext)
        root.addLayout(top)

        self.stack = QStackedWidget()
        self.video = QVideoWidget()
        self.video.setStyleSheet("background: #000000;")
        audio_view = QWidget()
        av = QVBoxLayout(audio_view)
        av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cover = Thumb(480, 270, 16)
        cover.setPlaceholderIcon("music")
        cover.setImagePath(thumbnail)
        av.addWidget(cover, 0, Qt.AlignmentFlag.AlignCenter)
        self.error_view = QWidget()
        ev = QVBoxLayout(self.error_view)
        ev.setAlignment(Qt.AlignmentFlag.AlignCenter)
        msg = QLabel("재생할 수 없어요. 파일이 삭제됐거나 옮겨졌을 수 있어요")
        msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ev.addWidget(msg)
        retry_ext = QPushButton("다른 앱에서 열기")
        retry_ext.setStyleSheet(ext.styleSheet())
        retry_ext.clicked.connect(lambda: open_externally(self.path))
        ev.addWidget(retry_ext, 0, Qt.AlignmentFlag.AlignCenter)
        for w in (self.video, audio_view, self.error_view):
            self.stack.addWidget(w)
        self.stack.setCurrentWidget(audio_view if is_audio else self.video)
        root.addWidget(self.stack, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(12, 6, 16, 14)
        bottom.setSpacing(10)
        self.play_btn = _btn("pause", "재생/일시정지 (Space)")
        self.play_btn.clicked.connect(self.toggle)
        bottom.addWidget(self.play_btn)
        self.pos_label = QLabel("0:00")
        bottom.addWidget(self.pos_label)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(lambda v: self.player.setPosition(v))
        bottom.addWidget(self.slider, 1)
        self.dur_label = QLabel("0:00")
        bottom.addWidget(self.dur_label)
        vol_icon = QLabel()
        vol_icon.setPixmap(icons.pixmap("volume", WHITE, 18))
        bottom.addWidget(vol_icon)
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(80)
        self.vol.setFixedWidth(90)
        bottom.addWidget(self.vol)
        root.addLayout(bottom)

        self.audio_out = QAudioOutput(self)
        self.audio_out.setVolume(0.8)
        self.vol.valueChanged.connect(lambda v: self.audio_out.setVolume(v / 100))
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_out)
        self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self._on_pos)
        self.player.durationChanged.connect(self._on_dur)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(lambda *_: self._show_error())

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.close)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.toggle)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self.player.setPosition(self.player.position() + 5000))
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self.player.setPosition(max(0, self.player.position() - 5000)))

        if not Path(path).exists():
            self._show_error()
        else:
            self.player.setSource(QUrl.fromLocalFile(path))
            self.player.play()

    def _show_error(self):
        self.stack.setCurrentWidget(self.error_view)
        self.play_btn.setEnabled(False)

    def toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _on_pos(self, ms: int):
        if not self.slider.isSliderDown():
            self.slider.setValue(ms)
        self.pos_label.setText(_fmt(ms))

    def _on_dur(self, ms: int):
        self.slider.setRange(0, ms)
        self.dur_label.setText(_fmt(ms))

    def _on_state(self, state):
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setIcon(icons.icon("pause" if playing else "play", WHITE, 22))

    def closeEvent(self, e):
        self.player.stop()
        super().closeEvent(e)
