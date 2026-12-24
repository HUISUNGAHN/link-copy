"""다운로드 옵션 창: 미리보기(제목·썸네일) → 영상/음성 → 화질·음질 카드(3열) → 다음에도 이 설정 → 다운로드."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLayout, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .. import options, urls
from . import icons
from .theme import C
from .widgets import ElidedLabel, Thumb, label


@dataclass
class Request:
    url: str
    title: str | None
    media_type: str
    resolution: int | None
    sample_rate: int | None


class ChoiceButton(QPushButton):
    def __init__(self, main: str, hint: str):
        super().__init__()
        self.setCheckable(True)
        self.setProperty("choice", "true")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 8)
        lay.setSpacing(1)
        self.main = QLabel(main)
        f = self.main.font()
        f.setPointSizeF(11)
        f.setBold(True)
        self.main.setFont(f)
        self.hint = QLabel(hint)
        hf = self.hint.font()
        hf.setPointSizeF(8.5)
        self.hint.setFont(hf)
        for l in (self.main, self.hint):
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(l)
        self.setAccessibleName(f"{main} {hint}")
        self.toggled.connect(self._recolor)
        self._recolor(False)

    def _recolor(self, on: bool):
        self.main.setStyleSheet(f"color: {C['on_primary_soft'] if on else C['text']};")
        self.hint.setStyleSheet(f"color: {C['on_primary_soft'] if on else C['muted']};")


class OptionsDialog(QDialog):
    def __init__(self, settings, fetcher, url: str | None, from_clipboard: bool = False, parent=None,
                 preset: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("다운로드 옵션")
        self.setModal(True)
        self.settings = settings
        self.fetcher = fetcher
        self.result_request: Request | None = None
        self._title = ""
        self._preview_for = None
        remember = settings["remember_options"]
        self._type = settings["last_media_type"] if remember else options.VIDEO
        self._res = int(settings["last_resolution"]) if remember else options.DEFAULT_RESOLUTION
        self._sr = int(settings["last_sample_rate"]) if remember else options.DEFAULT_SAMPLE_RATE
        # 웹 페이지(링크 공유 페이지)에서 고른 옵션을 미리 골라 둔다
        preset = preset or {}
        self._type = preset.get("media_type", self._type)
        self._res = int(preset.get("resolution", self._res))
        self._sr = int(preset.get("sample_rate", self._sr))

        root = QVBoxLayout(self)
        root.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)  # 내용에 맞춰 창 크기 결정
        root.setContentsMargins(22, 20, 22, 22)
        root.setSpacing(16)

        if from_clipboard:
            hint = label("복사한 링크로 받아요", "muted", 9)
            root.addWidget(hint)

        # 링크 입력 (직접 입력일 때만)
        self.url_row = QWidget()
        ur = QHBoxLayout(self.url_row)
        ur.setContentsMargins(0, 0, 0, 0)
        ur.setSpacing(8)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("YouTube 링크를 붙여넣으세요")
        self.url_edit.textChanged.connect(self._on_url_text)
        ur.addWidget(self.url_edit, 1)
        paste = QPushButton("붙여넣기")
        paste.setIcon(icons.icon("paste", C["text"], 16))
        paste.setIconSize(QSize(16, 16))
        paste.setMinimumHeight(42)
        paste.setCursor(Qt.CursorShape.PointingHandCursor)
        paste.clicked.connect(lambda: self.url_edit.setText(QGuiApplication.clipboard().text().strip()))
        ur.addWidget(paste)
        root.addWidget(self.url_row)
        self.url_row.setVisible(url is None)

        # 미리보기
        prev = QHBoxLayout()
        prev.setSpacing(12)
        self.thumb = Thumb(112, 63, 10)
        self.thumb.setPlaceholderIcon("video")
        prev.addWidget(self.thumb, 0, Qt.AlignmentFlag.AlignTop)
        pcol = QVBoxLayout()
        pcol.setSpacing(4)
        self.preview_title = ElidedLabel("", lines=2)
        tf = self.preview_title.font()
        tf.setPointSizeF(10.5)
        tf.setBold(True)
        self.preview_title.setFont(tf)
        pcol.addWidget(self.preview_title)
        self.preview_url = ElidedLabel("", lines=1)
        self.preview_url.setProperty("role", "muted")
        pf = self.preview_url.font()
        pf.setPointSizeF(9)
        self.preview_url.setFont(pf)
        pcol.addWidget(self.preview_url)
        pcol.addStretch(1)
        prev.addLayout(pcol, 1)
        self.preview_box = QWidget()
        self.preview_box.setLayout(prev)
        self.preview_box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.preview_box.setVisible(url is not None)
        root.addWidget(self.preview_box)

        # 영상 / 음성
        seg = QFrame()
        seg.setObjectName("Segment")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(4)
        self.tab_video = QPushButton("  영상")
        self.tab_audio = QPushButton("  음성")
        group = QButtonGroup(self)
        for b, name, t in ((self.tab_video, "video", options.VIDEO), (self.tab_audio, "music", options.AUDIO)):
            b.setCheckable(True)
            b.setProperty("segment", "true")
            b.setIconSize(QSize(18, 18))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=t: self._set_type(t))
            group.addButton(b)
            sl.addWidget(b)
        root.addWidget(seg)

        self.group_label = label("", "section")
        root.addWidget(self.group_label)
        self.grid_host = QWidget()
        self.grid_host.setFixedWidth(416)
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(8)
        root.addWidget(self.grid_host)

        self.remember = QCheckBox("다음에도 이 설정 사용")
        self.remember.setChecked(bool(remember))
        root.addWidget(self.remember)

        self.cta = QPushButton()
        self.cta.setProperty("kind", "primary")
        self.cta.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cta.clicked.connect(self._confirm)
        self.cta.setDefault(True)
        root.addWidget(self.cta)

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.reject)
        fetcher.previewReady.connect(self._on_preview)

        self._choice_buttons: list[ChoiceButton] = []
        self._set_type(self._type)
        if url:
            self._show_link(url)
        else:
            clip = urls.youtube_link_in(QGuiApplication.clipboard().text())
            if clip:
                self.url_edit.setText(clip)
            QTimer.singleShot(0, self.url_edit.setFocus)
            self._update_cta()

    # ---- 링크·미리보기 ----

    def _current_url(self) -> str | None:
        if self.url_row.isVisible() or self.url_edit.text():
            return urls.extract_url(self.url_edit.text())
        return self._preview_for

    def _on_url_text(self, text: str):
        link = urls.extract_url(text)
        if link and link != self._preview_for:
            self._show_link(link, keep_input=True)
        elif not link:
            self._preview_for = None
            self.preview_box.hide()
            self.adjustSize()
            self.preview_title.setFullText("")
            self.preview_url.setFullText("")
            self.thumb.setImagePath(None)
        self._update_cta()

    def _show_link(self, link: str, keep_input: bool = False):
        self._preview_for = link
        self._title = ""
        if not self.preview_box.isVisible():
            self.preview_box.show()
            QTimer.singleShot(0, self.adjustSize)
        self.preview_title.setFullText("제목을 불러오는 중…" if urls.is_youtube(link) else urls.short_display(link))
        self.preview_url.setFullText(urls.short_display(link))
        self.thumb.setImagePath(None)
        if not keep_input:
            self.url_edit.blockSignals(True)
            self.url_edit.setText(link)
            self.url_edit.blockSignals(False)
        if urls.is_youtube(link):
            self.fetcher.fetch_preview(link)
        self._update_cta()

    def _on_preview(self, link: str, title: str, image: bytes):
        if link != self._preview_for:
            return
        self._title = title
        self.preview_title.setFullText(title or urls.short_display(link))
        if image:
            self.thumb.setImageData(image)

    # ---- 옵션 ----

    def _set_type(self, t: str):
        self._type = t
        is_video = t == options.VIDEO
        self.tab_video.setChecked(is_video)
        self.tab_audio.setChecked(not is_video)
        self.tab_video.setIcon(icons.icon("video", C["text"] if is_video else C["muted"], 18))
        self.tab_audio.setIcon(icons.icon("music", C["muted"] if is_video else C["text"], 18))
        self.thumb.setPlaceholderIcon("video" if is_video else "music")
        self.group_label.setText("화질 (선택한 값 이하에서 가장 좋은 화질)" if is_video else "음질 (MP3, 앨범 아트 포함)")
        for b in self._choice_buttons:
            self.grid.removeWidget(b)
            b.deleteLater()
        self._choice_buttons = []
        if is_video:
            values = [(r, f"{r}p", options.RESOLUTION_HINTS[r]) for r in options.RESOLUTIONS]
            current = self._res
        else:
            values = [(s, f"{options.format_khz(s)} kHz", options.SAMPLE_RATE_HINTS[s]) for s in options.SAMPLE_RATES]
            current = self._sr
        group = QButtonGroup(self)
        for i, (v, main, hint) in enumerate(values):
            b = ChoiceButton(main, hint)
            b.setChecked(v == current)
            b.clicked.connect(lambda _=False, v=v: self._pick(v))
            group.addButton(b)
            self.grid.addWidget(b, i // 3, i % 3)
            self._choice_buttons.append(b)
        self._update_cta()

    def _pick(self, v: int):
        if self._type == options.VIDEO:
            self._res = v
        else:
            self._sr = v
        self._update_cta()

    def _update_cta(self):
        label_text = options.option_label(self._type, self._res, self._sr)
        self.cta.setText(f"{label_text} 다운로드")
        self.cta.setEnabled(bool(self._current_url()))

    def _confirm(self):
        link = self._current_url()
        if not link:
            return
        remember = self.remember.isChecked()
        self.settings.set("remember_options", remember)
        if remember:
            self.settings.set("last_media_type", self._type)
            self.settings.set("last_resolution", self._res)
            self.settings.set("last_sample_rate", self._sr)
        self.result_request = Request(
            url=link,
            title=self._title or None,
            media_type=self._type,
            resolution=self._res if self._type == options.VIDEO else None,
            sample_rate=self._sr if self._type == options.AUDIO else None,
        )
        self.accept()
