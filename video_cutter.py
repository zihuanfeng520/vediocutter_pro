import os
import sys

# Must be configured BEFORE importing PyQt6.QtMultimedia!
os.environ.setdefault(
    "QT_LOGGING_RULES",
    "qt.multimedia.*.warning=false;qt.multimedia.*.debug=false",
)
if os.name == "nt":
    # Force Windows Media Foundation backend to prevent green-screen decode bugs
    # on high-bitrate / high-fps NVIDIA ShadowPlay / OBS captures.
    os.environ.setdefault("QT_MEDIA_BACKEND", "windows")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from core.utils import get_tool_path
from ui.main_window import VideoCutter


def main():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VideoCutterPro.Desktop.1")
        except Exception:
            pass

    if hasattr(Qt.HighDpiScaleFactorRoundingPolicy, "PassThrough"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("VideoCutter Pro")

    icon_path = get_tool_path("app.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    window = VideoCutter()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
