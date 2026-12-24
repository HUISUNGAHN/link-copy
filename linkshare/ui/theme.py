"""A안(클린) 테마: 웜그레이 바탕, 흰 카드(16px), 레드 포인트. 다크 모드는 같은 구조에 어두운 색."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette

LIGHT = {
    "bg": "#F6F5F3",
    "surface": "#FFFFFF",
    "surface2": "#F1EFEC",
    "text": "#1C1B1A",
    "muted": "#6B6763",
    "faint": "#8A8580",
    "border": "#DDD9D4",
    "divider": "#EFECE8",
    "primary": "#D32F2F",
    "primary_hover": "#B71C1C",
    "on_primary": "#FFFFFF",
    "primary_soft": "#FDECEA",
    "on_primary_soft": "#8E1B1B",
    "error": "#B3261E",
    "success": "#2E7D32",
    "success_soft": "#E8F3E9",
    "info_soft": "#EEF1F6",
    "on_info_soft": "#2F3D55",
    "track": "#E6E2DD",
    "scrim": "rgba(28,27,26,0.45)",
}

DARK = {
    "bg": "#151413",
    "surface": "#211F1E",
    "surface2": "#2B2927",
    "text": "#ECE9E6",
    "muted": "#A8A39E",
    "faint": "#8C8782",
    "border": "#3C3835",
    "divider": "#2E2B29",
    "primary": "#EF5350",
    "primary_hover": "#F47371",
    "on_primary": "#FFFFFF",
    "primary_soft": "#3D1F1E",
    "on_primary_soft": "#FFB4AB",
    "error": "#FF8A80",
    "success": "#81C784",
    "success_soft": "#1F2E21",
    "info_soft": "#232A36",
    "on_info_soft": "#C5D3EA",
    "track": "#3A3633",
    "scrim": "rgba(0,0,0,0.55)",
}

C = dict(LIGHT)


def is_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def font_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("Malgun Gothic", "맑은 고딕", "Noto Sans KR", "Noto Sans CJK KR", "Segoe UI"):
        if name in families:
            return name
    return QFont().defaultFamily()


def apply(app) -> None:
    C.clear()
    C.update(DARK if is_dark() else LIGHT)
    f = QFont(font_family())
    f.setPointSizeF(10)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(f)
    pal = app.palette()
    pal.setColor(QPalette.ColorRole.Window, QColor(C["bg"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(C["surface"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(C["text"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(C["text"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(C["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(C["primary"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(C["on_primary"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(C["faint"]))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet())


def check_icon() -> str:
    """체크박스 안의 흰 체크 표시 (스타일시트는 파일 경로로만 이미지를 받음)"""
    from .. import paths
    from .icons import svg

    f = paths.sub("ui") / "check-white.svg"
    try:
        f.write_bytes(svg("check", "#FFFFFF", 3.0))
    except OSError:
        pass
    return f.as_posix()


def stylesheet() -> str:
    c = C
    return f"""
* {{ outline: none; }}
QWidget#Root, QWidget#Page {{ background: {c['bg']}; }}
QLabel {{ color: {c['text']}; background: transparent; }}
QLabel[role="muted"] {{ color: {c['muted']}; }}
QLabel[role="faint"] {{ color: {c['faint']}; }}
QLabel[role="error"] {{ color: {c['error']}; }}
QLabel[role="title"] {{ font-size: 16pt; font-weight: 700; }}
QLabel[role="h1"] {{ font-size: 17pt; font-weight: 700; }}
QLabel[role="section"] {{ color: {c['muted']}; font-size: 9.5pt; font-weight: 700; }}
QFrame#Card, QFrame[card="true"] {{ background: {c['surface']}; border-radius: 16px; border: none; }}
QFrame#Card[selected="true"] {{ background: {c['primary_soft']}; }}
QFrame#Divider {{ background: {c['divider']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#Banner {{ background: {c['info_soft']}; border-radius: 12px; }}
QFrame#Banner QLabel {{ color: {c['on_info_soft']}; }}
QFrame#ClipCard {{ background: {c['surface']}; border: 1.5px solid {c['primary']}; border-radius: 16px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 3px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {c['faint']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QPushButton {{ font-family: inherit; border: none; border-radius: 18px; padding: 0 16px; min-height: 36px;
              background: {c['surface2']}; color: {c['text']}; font-weight: 600; }}
QPushButton:hover {{ background: {c['divider']}; }}
QPushButton:disabled {{ color: {c['faint']}; }}
QPushButton[kind="primary"] {{ background: {c['primary']}; color: {c['on_primary']}; border-radius: 16px;
                               min-height: 50px; font-size: 11.5pt; font-weight: 700; }}
QPushButton[kind="primary"]:hover {{ background: {c['primary_hover']}; }}
QPushButton[kind="primary"]:disabled {{ background: {c['border']}; color: {c['surface']}; }}
QPushButton[kind="outline"] {{ background: {c['surface']}; color: {c['on_primary_soft'] if not is_dark() else c['primary']};
                               border: 1px solid {c['primary']}; }}
QPushButton[kind="outline"]:hover {{ background: {c['primary_soft']}; }}
QPushButton[kind="text"] {{ background: transparent; color: {c['primary']}; padding: 0 8px; min-height: 30px; }}
QPushButton[kind="text"]:hover {{ background: {c['primary_soft']}; }}
QPushButton[kind="small"] {{ min-height: 30px; border-radius: 15px; padding: 0 12px; font-size: 9.5pt; }}
QToolButton {{ border: none; border-radius: 20px; background: transparent; padding: 0; }}
QToolButton:hover {{ background: {c['divider']}; }}
QToolButton:pressed {{ background: {c['border']}; }}
QToolButton#Fab {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 22px; }}
QToolButton#Fab:hover {{ background: {c['surface2']}; }}

QPushButton[chip="true"] {{ min-height: 32px; border-radius: 16px; padding: 0 14px; font-weight: 600;
                            background: {c['surface']}; border: 1px solid {c['border']}; color: {c['text']}; }}
QPushButton[chip="true"]:checked {{ background: {c['primary_soft']}; border: 1px solid {c['primary']};
                                    color: {c['on_primary_soft']}; }}
QPushButton[choice="true"] {{ min-height: 62px; border-radius: 14px; padding: 4px; text-align: center;
                              background: {c['surface']}; border: 1px solid {c['border']}; color: {c['text']}; }}
QPushButton[choice="true"]:hover {{ border: 1px solid {c['faint']}; }}
QPushButton[choice="true"]:checked {{ background: {c['primary_soft']}; border: 2px solid {c['primary']};
                                      color: {c['on_primary_soft']}; }}
QFrame#Segment {{ background: {c['surface2']}; border-radius: 14px; }}
QPushButton[segment="true"] {{ min-height: 40px; border-radius: 11px; background: transparent; color: {c['muted']};
                               font-weight: 700; }}
QPushButton[segment="true"]:checked {{ background: {c['surface']}; color: {c['text']}; }}

QLineEdit {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 12px;
             padding: 0 12px; min-height: 42px; selection-background-color: {c['primary']}; }}
QLineEdit:focus {{ border: 1.5px solid {c['primary']}; }}
QCheckBox, QRadioButton {{ color: {c['text']}; spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1.5px solid {c['faint']};
                        background: {c['surface']}; }}
QCheckBox::indicator:checked {{ background: {c['primary']}; border: 1.5px solid {c['primary']};
                                image: url({check_icon()}); }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 10px; border: 2px solid {c['faint']};
                           background: {c['surface']}; }}
QRadioButton::indicator:checked {{ width: 8px; height: 8px; border-radius: 10px; border: 6px solid {c['primary']};
                                   background: {c['surface']}; }}
QProgressBar {{ background: {c['track']}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {c['primary']}; border-radius: 3px; }}
QLabel#Chip {{ border-radius: 10px; padding: 2px 9px; font-size: 8.5pt; font-weight: 700; }}
QLabel#Toast {{ background: {'#ECE9E6' if is_dark() else '#2B2927'}; color: {'#1C1B1A' if is_dark() else '#FFFFFF'};
                border-radius: 12px; padding: 12px 18px; }}
QMenu {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['surface2']}; }}
QMenu::item:disabled {{ color: {c['faint']}; }}
QMenu::separator {{ height: 1px; background: {c['divider']}; margin: 4px 8px; }}
QToolTip {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px 8px; }}
QDialog {{ background: {c['bg']}; }}
QSlider::groove:horizontal {{ height: 4px; background: rgba(255,255,255,0.25); border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: #EF5350; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: #FFFFFF; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
"""
