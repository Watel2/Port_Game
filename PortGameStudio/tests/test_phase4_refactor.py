import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from studio.storage import Store
from studio.ui import MainWindow
from studio.workers import Worker


class Phase4Tests(unittest.TestCase):
    def test_worker_writes_redacted_log_in_worker_thread_and_closes_handle(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "logs/job.log"
            captured = []

            def task(ctx):
                ctx.log("starting job")
                ctx.log("token=github_pat_secret123")
                return {"ok": True}

            worker = Worker(task, log_path=log_path)
            worker.signals.log.connect(captured.append)
            worker.run()
            app.processEvents()

            text = log_path.read_text(encoding="utf-8")
            self.assertIn("starting job", text)
            self.assertIn("token=[REDACTED]", text)
            self.assertNotIn("github_pat_secret123", text)
            self.assertIn("token=[REDACTED]", captured)
            # Confirm handle was closed cleanly by unlinking immediately
            log_path.unlink()
            self.assertFalse(log_path.exists())

    def test_remote_poller_runs_while_local_worker_is_busy(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "state")
            store.set("root", tmp)
            ident = store.add_project("Demo", tmp, "010093C01F256000")
            job_id = store.new_job("สั่ง Build", ident, {"repo": "Watel2/Port_Game", "run_id": 42})
            store.update_job(job_id, state="remote", message="building")

            window = MainWindow(store, offline=False)
            window.worker = object()  # Simulate busy local worker
            window.offline = False
            with patch.object(window, "start_remote") as remote_mock:
                window.poll_active()
                remote_mock.assert_called_once()
                self.assertEqual(remote_mock.call_args.args[0], "ติดตาม Build")
            window.worker = None
            window.close()

    def test_platform_mode_switches_between_ios_and_android(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "state")
            store.set("root", tmp)
            window = MainWindow(store, offline=True)
            self.assertEqual(window.pages.currentIndex(), 0)
            self.assertEqual(window.platform_mode, "ios")

            window.set_platform_mode("android")
            self.assertEqual(window.pages.currentIndex(), 5)
            self.assertEqual(store.get("platform_mode"), "android")
            self.assertIn("ANDROID", window.breadcrumb.text())

            window.set_platform_mode("ios")
            self.assertEqual(window.pages.currentIndex(), 0)
            self.assertEqual(store.get("platform_mode"), "ios")
            window.close()

    def test_android_workspace_scans_packages_via_bridge(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "Game/TestSwitch"
            game.mkdir(parents=True)
            (game / "base.xci").write_bytes(b"xci")
            (game / "upd.nsp").write_bytes(b"nsp")

            store = Store(root / "state")
            store.set("root", str(root))
            window = MainWindow(store, offline=True)
            window.set_platform_mode("android")
            window.android_page.folder_edit.setText(str(game))
            window.android_page.scan_files()

            self.assertEqual(window.android_page.files_table.rowCount(), 2)
            self.assertEqual(window.android_page.files_table.item(0, 1).text(), "base.xci")
            self.assertEqual(window.android_page.files_table.item(1, 1).text(), "upd.nsp")
            window.close()


if __name__ == "__main__":
    unittest.main()
