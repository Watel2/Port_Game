import json
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from studio import core, disk_manager
from studio.storage import Store
from studio.ui import MainWindow


class DiskManagerTests(unittest.TestCase):
    def _build_fixture(self, root: Path):
        (root / "Game").mkdir(parents=True)
        (root / "Game/MyGame.nsp").write_bytes(b"game-data" * 10)
        (root / "prod.keys").write_bytes(b"secret-keys")

        pgs = root / "PortGameStudio"
        (pgs / "dist").mkdir(parents=True)
        (pgs / "dist/old.bin").write_bytes(b"a" * 100)
        (pgs / "dist-0.4.2").mkdir()
        (pgs / "dist-0.4.2/old2.bin").write_bytes(b"b" * 120)
        (pgs / "dist-0.4.3").mkdir()
        (pgs / "dist-0.4.3/latest.bin").write_bytes(b"c" * 150)
        (pgs / "PortGameStudio-0.4.2-Windows-x64.zip").write_bytes(b"z1" * 50)
        (pgs / "PortGameStudio-0.4.2-Windows-x64.zip.sha256").write_text("0" * 64)
        (pgs / "PortGameStudio-0.4.3-Windows-x64.zip").write_bytes(b"z2" * 60)

        aps = root / "AndroidPortStudio"
        aps.mkdir()
        (aps / "preview-0.3.2.png").write_bytes(b"png" * 20)
        (aps / "peanuts-plan.jsonl").write_text("{}\n")

        ws = root / "Workspace"
        (ws / "Studio-032-Exe-Smoke").mkdir(parents=True)
        (ws / "Studio-032-Exe-Smoke/tmp.txt").write_text("smoke")
        (ws / "PortGameStudio-Build").mkdir()
        (ws / "PortGameStudio-Build/work.bin").write_bytes(b"w" * 40)

        # NX2Apple jobs: one delivered, one unverified
        delivered_job = ws / "NX2Apple/0100-delivered"
        delivered_job.mkdir(parents=True)
        (delivered_job / "studio-job.json").write_text("{}")
        (delivered_job / "scratch.bin").write_bytes(b"d" * 80)

        unverified_job = ws / "NX2Apple/0100-unverified"
        unverified_job.mkdir(parents=True)
        (unverified_job / "studio-job.json").write_text("{}")
        (unverified_job / "scratch.bin").write_bytes(b"u" * 90)

        out_dir = root / "Output_IPA/Game-NX2Apple-123"
        out_dir.mkdir(parents=True)
        (out_dir / "delivery-receipt.json").write_text(
            json.dumps({"backend": "nx2apple", "status": "delivered", "work": str(delivered_job.resolve())})
        )

    def test_scan_keeps_newest_dist_and_marks_older_reclaimable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_fixture(root)
            report = disk_manager.scan_workspace(root)
            reclaimable_names = {c["name"] for c in report["candidates"] if c["reclaimable"]}
            non_reclaimable_names = {c["name"] for c in report["candidates"] if not c["reclaimable"]}

            self.assertIn("PortGameStudio/dist", reclaimable_names)
            self.assertIn("PortGameStudio/dist-0.4.2", reclaimable_names)
            self.assertNotIn("PortGameStudio/dist-0.4.3", reclaimable_names)
            self.assertIn("PortGameStudio/PortGameStudio-0.4.2-Windows-x64.zip", reclaimable_names)
            self.assertIn("PortGameStudio/PortGameStudio-0.4.2-Windows-x64.zip.sha256", reclaimable_names)
            self.assertNotIn("PortGameStudio/PortGameStudio-0.4.3-Windows-x64.zip", reclaimable_names)
            self.assertIn("AndroidPortStudio/preview-0.3.2.png", reclaimable_names)
            self.assertIn("AndroidPortStudio/peanuts-plan.jsonl", reclaimable_names)
            self.assertIn("Workspace/Studio-032-Exe-Smoke", reclaimable_names)
            self.assertIn("Workspace/PortGameStudio-Build", reclaimable_names)
            self.assertIn("Workspace/NX2Apple/0100-delivered", reclaimable_names)
            self.assertIn("Workspace/NX2Apple/0100-unverified", non_reclaimable_names)
            self.assertGreater(report["reclaimable_bytes"], 0)

    def test_reclaim_dry_run_and_actual_delete_preserve_game_and_newest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_fixture(root)
            report = disk_manager.scan_workspace(root)
            paths = [c["path"] for c in report["candidates"] if c["reclaimable"]]

            dry = disk_manager.reclaim_candidates(root, paths, dry_run=True)
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["freed_bytes"], report["reclaimable_bytes"])
            self.assertTrue((root / "PortGameStudio/dist-0.4.2").exists())

            actual = disk_manager.reclaim_candidates(root, paths, dry_run=False)
            self.assertFalse(actual["dry_run"])
            self.assertEqual(actual["freed_bytes"], report["reclaimable_bytes"])
            self.assertFalse((root / "PortGameStudio/dist-0.4.2").exists())
            self.assertFalse((root / "Workspace/Studio-032-Exe-Smoke").exists())
            # Preserved items
            self.assertTrue((root / "Game/MyGame.nsp").is_file())
            self.assertTrue((root / "prod.keys").is_file())
            self.assertTrue((root / "PortGameStudio/dist-0.4.3/latest.bin").is_file())
            self.assertTrue((root / "PortGameStudio/PortGameStudio-0.4.3-Windows-x64.zip").is_file())
            self.assertTrue((root / "Workspace/NX2Apple/0100-unverified").is_dir())

    def test_reclaim_blocks_protected_and_unverified_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_fixture(root)
            for bad in (
                root / "Game/MyGame.nsp",
                root / "prod.keys",
                root / "PortGameStudio/dist-0.4.3",
                root / "Workspace/NX2Apple/0100-unverified",
                root.parent / "outside",
            ):
                with self.assertRaises(ValueError):
                    disk_manager.reclaim_candidates(root, [bad], dry_run=False)

    def test_ui_storage_scan_updates_summary(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_fixture(root)
            store = Store(root / "state")
            store.set("root", str(root))
            window = MainWindow(store, offline=True)
            with patch.object(window, "start") as start_mock:
                window.scan_storage_current()
                start_mock.assert_called_once()
                self.assertEqual(start_mock.call_args.args[0], "สแกนพื้นที่ดิสก์")
                report = start_mock.call_args.args[1](core.Context())
                start_mock.call_args.args[2](report)
            self.assertIn("พื้นที่ว่างไดรฟ์:", window.storage_summary.text())
            self.assertIn("ล้างได้ปลอดภัย:", window.storage_summary.text())
            window.close()


if __name__ == "__main__":
    unittest.main()
