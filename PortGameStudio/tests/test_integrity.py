import hashlib
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from studio import core, integrity
from studio.storage import Store
from studio.ui import MainWindow


def make_pfs0(entries):
    """Build a valid PFS0 container from a list of (filename, data_bytes)."""
    names = b"".join(name.encode("utf-8") + b"\0" for name, _ in entries)
    table = bytearray()
    payload = bytearray()
    name_offset = 0
    for name, data in entries:
        table += struct.pack("<QQII", len(payload), len(data), name_offset, 0)
        payload += data
        name_offset += len(name.encode("utf-8")) + 1
    header = struct.pack("<4sIII", b"PFS0", len(entries), len(names), 0)
    return bytes(header) + bytes(table) + names + bytes(payload)


class IntegrityTests(unittest.TestCase):
    def test_valid_nsp_matches_content_ids(self):
        data_a = b"nca-payload-alpha" * 32
        data_b = b"nca-payload-cnmt" * 16
        name_a = hashlib.sha256(data_a).hexdigest()[:32] + ".nca"
        name_b = hashlib.sha256(data_b).hexdigest()[:32] + ".cnmt.nca"
        with tempfile.TemporaryDirectory() as tmp:
            nsp = Path(tmp) / "valid.nsp"
            nsp.write_bytes(make_pfs0([(name_a, data_a), (name_b, data_b)]))
            report = integrity.check_nsp(nsp, core.Context(), path_adapter=core.io_path)
            self.assertTrue(report["container_bounds_valid"])
            self.assertTrue(report["all_content_ids_match"])
            self.assertEqual(len(report["nca"]), 2)
            self.assertTrue(all(item["matches_content_id"] for item in report["nca"]))

    def test_corrupted_nca_reports_mismatch(self):
        original = b"good-nca-bytes" * 20
        corrupted = b"bad!-nca-bytes" * 20
        name = hashlib.sha256(original).hexdigest()[:32] + ".nca"
        with tempfile.TemporaryDirectory() as tmp:
            nsp = Path(tmp) / "corrupt.nsp"
            nsp.write_bytes(make_pfs0([(name, corrupted)]))
            report = integrity.check_nsp(nsp, core.Context(), path_adapter=core.io_path)
            self.assertTrue(report["container_bounds_valid"])
            self.assertFalse(report["all_content_ids_match"])
            self.assertEqual(len(report["nca"]), 1)
            self.assertFalse(report["nca"][0]["matches_content_id"])

    def test_invalid_magic_and_truncated_entry_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_magic = Path(tmp) / "bad.nsp"
            bad_magic.write_bytes(b"NOTPFS0" + b"\0" * 32)
            with self.assertRaises(ValueError):
                integrity.check_nsp(bad_magic, core.Context())

            data = b"short"
            name = hashlib.sha256(data).hexdigest()[:32] + ".nca"
            raw = bytearray(make_pfs0([(name, data)]))
            # Truncate payload so entry extends beyond EOF
            truncated = Path(tmp) / "truncated.nsp"
            truncated.write_bytes(bytes(raw[:-2]))
            with self.assertRaises(ValueError):
                integrity.check_nsp(truncated, core.Context())

    def test_ui_verify_nsp_routes_nsp_and_skips_non_nsp(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = b"ui-nsp-content" * 8
            nca_name = hashlib.sha256(data).hexdigest()[:32] + ".nca"
            nsp = root / "game.nsp"
            nsp.write_bytes(make_pfs0([(nca_name, data)]))
            xci = root / "game.xci"
            xci.write_bytes(b"xci")

            store = Store(root / "state")
            store.set("root", str(root))
            ident = store.add_project("Test", str(root), "010093C01F256000")
            window = MainWindow(store, offline=True)
            window.choose_project(ident)
            window.current_records = [
                dict(path=str(xci), name="game.xci", kind="Base", title_id="010093C01F256000", package=0, size=3, verified=True),
                dict(path=str(nsp), name="game.nsp", kind="Update", title_id="010093C01F256000", package=65536, size=nsp.stat().st_size, verified=True),
            ]
            window.render_files()

            # Selecting .xci should not dispatch integrity check
            window.files.selectRow(0)
            with patch.object(window, "start") as start_mock:
                window.verify_nsp_current()
                start_mock.assert_not_called()
            self.assertIn(".nsp", window.status.text())

            # Selecting .nsp should dispatch check_nsp and update status on completion
            window.files.selectRow(1)
            with patch.object(window, "start") as start_mock:
                window.verify_nsp_current()
                start_mock.assert_called_once()
                self.assertEqual(start_mock.call_args.args[0], "ตรวจความสมบูรณ์ NSP")
                result = start_mock.call_args.args[1](core.Context())
                self.assertTrue(result["all_content_ids_match"])
                start_mock.call_args.args[2](result)
            self.assertIn("ผ่าน", window.status.text())
            window.close()


if __name__ == "__main__":
    unittest.main()
