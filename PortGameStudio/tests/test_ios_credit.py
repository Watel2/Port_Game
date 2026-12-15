import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import plistlib
import struct
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from PySide6.QtWidgets import QApplication

from studio import core, ios_credit
from studio.profiles import PROFILES
from studio.storage import Store
from studio.ui import MainWindow


def _minimal_ios_macho():
    # Mach-O 64-bit arm64 header + LC_BUILD_VERSION (0x32, platform=2 iOS)
    load_cmd = struct.pack("<IIIIII", 0x32, 24, 2, 0x1A0000, 0x1A0000, 0)
    header = struct.pack("<IiiIIIII", 0xFEEDFACF, 0x100000C, 0, 2, 1, len(load_cmd), 0, 0)
    return header + load_cmd


class IOSCreditTests(unittest.TestCase):
    def test_validate_ipa_accepts_credit_badge_and_reports_credit(self):
        profile = PROFILES[0]
        with tempfile.TemporaryDirectory() as tmp:
            ipa = Path(tmp) / "test.ipa"
            app = "Payload/DmIOS.app/"
            plist = {
                "CFBundleExecutable": "DmIOS",
                "CFBundleIdentifier": "org.nxnative." + profile.id.lower(),
                "CFBundleShortVersionString": profile.version,
                "DTPlatformName": "iphoneos",
                "UIFileSharingEnabled": True,
                "MinimumOSVersion": "26.0",
            }
            with ZipFile(ipa, "w") as z:
                z.writestr(app + "Info.plist", plistlib.dumps(plist))
                exec_info = ZipInfo(app + "DmIOS")
                exec_info.create_system = 3
                exec_info.external_attr = 0o100755 << 16
                z.writestr(exec_info, _minimal_ios_macho())
                z.writestr(app + "Assets.car", b"car")
                z.writestr(app + "romfs.id", f"DMROMFSID1 title={profile.id} version={profile.version} build=v{profile.package} size=100 index=0123456789abcdef")

            default_logo = ios_credit.default_logo_path()
            self.assertIsNotNone(default_logo)
            self.assertTrue(default_logo.is_file())
            self.assertLess(default_logo.stat().st_size, 100 * 1024)
            ios_credit.inject_credit_into_ipa(ipa, "Port by WaTel2", logo_path=default_logo)
            with ZipFile(ipa, "r") as z:
                self.assertIn(app + "credit_logo.png", z.namelist())
                dmios_info = z.getinfo(app + "DmIOS")
                self.assertEqual(dmios_info.create_system, 3)
                self.assertEqual(dmios_info.external_attr, 0o100755 << 16)
                logo_info = z.getinfo(app + "credit_logo.png")
                self.assertEqual(logo_info.create_system, 3)
                self.assertEqual(logo_info.external_attr, 0o100644 << 16)
            report = core.validate_ipa(ipa, profile, core.Context())
            self.assertEqual(report["credit"], "Port by WaTel2")
            self.assertEqual(report["version"], profile.version)

    def test_settings_persists_build_credit(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = Store(root / "state")
            store.set("root", str(root))
            window = MainWindow(store, offline=True)
            self.assertEqual(window.build_credit(), "Port by WaTel2")
            self.assertEqual(window.credit_edit.text(), "Port by WaTel2")

            window.credit_edit.setText("WaTel2 Studio")
            window.save_settings()
            self.assertEqual(store.get("build_credit"), "WaTel2 Studio")
            self.assertEqual(window.build_credit(), "WaTel2 Studio")
            window.close()


if __name__ == "__main__":
    unittest.main()
