import sys
from PySide6.QtWidgets import QApplication
from studio.ui import app_icon

app = QApplication([])
if not app_icon().pixmap(128, 128).save(sys.argv[1], "ICO"):
    raise SystemExit("Could not save icon")
