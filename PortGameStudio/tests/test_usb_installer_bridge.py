import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from studio import usb_installer_bridge as bridge
from studio.storage import Store
from studio.ui import MainWindow


class USBInstallerBridgeTests(unittest.TestCase):
    def test_find_usb_installer_prefers_configured_then_highest_semver(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            rel = home / 'Desktop/Install_IOS/Releases/USBAppInstaller'
            for ver in ('v2.0.0', 'v2.3.0', 'v2.10.0'):
                exe = rel / ver / 'USBAppInstaller/USBAppInstaller.exe'
                exe.parent.mkdir(parents=True)
                exe.write_bytes(b'MZ')
            custom = home / 'custom/USBAppInstaller.exe'
            custom.parent.mkdir(parents=True)
            custom.write_bytes(b'MZ')

            with patch.object(Path, 'home', return_value=home):
                self.assertEqual(bridge.find_usb_installer(str(custom)), custom)
                self.assertEqual(bridge.find_usb_installer(), rel / 'v2.10.0/USBAppInstaller/USBAppInstaller.exe')

    def test_find_ipa_in_payload_and_launch_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / 'Output_IPA/Game'
            out.mkdir(parents=True)
            base_ipa = out / 'Game-unsigned.ipa'
            th_ipa = out / 'Game-TH-unsigned.ipa'
            base_ipa.write_bytes(b'PK')
            th_ipa.write_bytes(b'PK')

            self.assertEqual(bridge.find_ipa_in_payload({'ipa': str(base_ipa)}), base_ipa)
            self.assertEqual(bridge.find_ipa_in_payload({'output': str(out)}), th_ipa)

            exe = root / 'USBAppInstaller.exe'
            exe.write_bytes(b'MZ')
            calls = []
            res = bridge.launch_usb_installer(
                ipa_path=th_ipa,
                configured_path=str(exe),
                sign_mode=True,
                popen=lambda cmd, cwd=None: calls.append((cmd, cwd)),
            )
            self.assertEqual(res['command'], [str(exe), '--ipa', str(th_ipa), '--sign'])
            self.assertEqual(calls[0][1], str(root))

            with patch.object(bridge, 'find_usb_installer', return_value=None):
                with self.assertRaises(FileNotFoundError):
                    bridge.launch_usb_installer(ipa_path=th_ipa)

    def test_settings_persists_usb_installer_path(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = Store(root / 'state')
            store.set('root', str(root))
            window = MainWindow(store, offline=True)
            window.usb_installer_edit.setText(r'C:\Custom\USBAppInstaller.exe')
            window.save_settings()
            self.assertEqual(store.get('usb_installer_path'), r'C:\Custom\USBAppInstaller.exe')
            self.assertEqual(window.usb_installer_path(), r'C:\Custom\USBAppInstaller.exe')
            window.close()


if __name__ == '__main__':
    unittest.main()
