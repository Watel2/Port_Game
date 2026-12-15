"""Real Qt worker/metadata smoke check; reads owned packages, never builds or installs."""
import os
import sys
import time
from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from studio.storage import Store
from studio.ui import MainWindow


def main():
    root = Path(__file__).resolve().parents[2]
    app = QApplication([])
    app.setStyle("Fusion")
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in ("segoeui.ttf", "segoeuib.ttf", "LeelawUI.ttf", "LeelaUIb.ttf", "seguisym.ttf"):
        QFontDatabase.addApplicationFont(str(fonts / name))
    store = Store(root / "Workspace/Studio-Smoke-State")
    store.set("root", str(root))
    window = MainWindow(store, offline=True)
    window.show()
    project = next(p for p in window.projects if p["title_id"] == "0100B04011742000")
    window.choose_project(project["id"])

    def wait():
        until = time.monotonic() + 40
        while window.worker and time.monotonic() < until:
            app.processEvents()
            QTest.qWait(30)
        if window.worker:
            raise AssertionError("UI worker did not finish")
        app.processEvents()

    errors = []
    window.error = errors.append
    window.scan_current()
    wait()
    assert len(window.current_records) == 254, len(window.current_records)
    window.inspect_current()
    wait()
    assert not errors, errors
    assert all(r["verified"] for r in window.current_records)
    assert sum(r["kind"] == "DLC" for r in window.current_records) == 252
    assert window.base_combo.count() == 1 and window.update_combo.count() == 2
    directory = root / "Workspace/Studio-Preview"
    directory.mkdir(exist_ok=True)
    for page, filename in ((1, "prepare.png"), (2, "builds.png"), (3, "reports.png"), (4, "settings.png"), (0, "library.png")):
        window.navigate(page)
        app.processEvents()
        QTest.qWait(100)
        assert window.grab().save(str(directory / filename))
    window.close()
    print("Qt UI smoke passed: 254 real package metadata records, 252 DLC, five pages rendered; no Build dispatched.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
