"""Desktop entry point. --screenshot and --offline support repeatable UI checks."""
import argparse
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox

from studio.ui import MainWindow, app_icon
from studio.storage import data_home


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Do not contact GitHub automatically")
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--page", type=int, default=0, choices=range(6))
    parser.add_argument("--scan-folder", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--scan-report", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--inspect-metadata", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--wsm-probe-engine", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--wsm-probe-report", type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--nx2apple-check-report', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--nx2apple-prepared-report', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.wsm_probe_engine and args.wsm_probe_report:
        from studio.wsm_probe import run
        return run(args.wsm_probe_engine,args.wsm_probe_report)
    if args.nx2apple_check_report:
        import json
        from studio import core, nx2apple
        from studio.storage import default_root
        prepared = json.loads(args.nx2apple_prepared_report.read_text(encoding='utf-8')) if args.nx2apple_prepared_report else None
        checked = nx2apple.check(Path(default_root()), prepared, core.Context())
        nx2apple.save(args.nx2apple_check_report, checked)
        return 0 if checked['ready'] else 2
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Port Game Studio")
    app.setOrganizationName("PortGameStudio")
    app.setStyle("Fusion")
    # Explicitly register installed Windows fonts: the offscreen Qt platform does not
    # enumerate DirectWrite fonts. No Microsoft font is copied or redistributed.
    font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in ("segoeui.ttf", "segoeuib.ttf", "LeelawUI.ttf", "LeelaUIb.ttf", "seguisym.ttf", "consola.ttf"):
        if (font_dir / name).is_file():
            QFontDatabase.addApplicationFont(str(font_dir / name))
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(app_icon())
    data_home().mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(data_home() / "studio.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, "Port Game Studio", "โปรแกรมเปิดอยู่แล้ว กรุณากลับไปใช้หน้าต่างเดิม")
        return 0
    if args.scan_folder:
        import json
        from studio import core
        report = args.scan_report or data_home() / "scan-report.json"
        try:
            rows = core.scan_packages(args.scan_folder)
            if args.inspect_metadata:
                from studio.storage import default_root
                root = Path(default_root())
                keys = root / "ProdKeys.-v22.5.0/prod.keys"
                rows = core.inspect_packages(root, keys, rows, "", core.Context())
            report.write_text(json.dumps({"success": True, "count": len(rows), "files": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
            return 0
        except Exception as error:
            report.write_text(json.dumps({"success": False, "error": str(error)}, ensure_ascii=False), encoding="utf-8")
            return 1
    window = MainWindow(offline=args.offline or bool(args.screenshot))
    window.navigate(args.page)
    window.show()
    if args.screenshot:
        def capture():
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            if not window.grab().save(str(args.screenshot)):
                app.exit(1)
            else:
                app.quit()
        QTimer.singleShot(1500, capture)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
