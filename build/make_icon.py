"""앱 로고(레드 둥근 사각형 + 다운로드 화살표)를 assets/icon.ico, icon.png로 만든다."""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

from linkshare.ui.icons import app_icon

app = QGuiApplication([])
assets = Path(__file__).resolve().parent.parent / "assets"
assets.mkdir(exist_ok=True)
pm = app_icon(256)
buf = QBuffer()
buf.open(QIODevice.OpenModeFlag.WriteOnly)
pm.save(buf, "PNG")
img = Image.open(io.BytesIO(bytes(buf.data())))
img.save(assets / "icon.png")
img.save(assets / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon:", assets / "icon.ico")
