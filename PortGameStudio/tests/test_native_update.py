import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from studio import native_update


class NativeUpdateTests(unittest.TestCase):
    def test_validates_required_scripts_and_rejects_bad_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            for name in ('scripts/build_ipa_from_nsp.py', 'dm/games/game.py', 'dm/tools/patch_nso.py'):
                p = source / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('answer = 42\n')
            self.assertFalse(native_update.validate(source)['build_tested'])
            (source / 'dm/tools/patch_nso.py').write_text('def broken(')
            with self.assertRaises(SyntaxError):
                native_update.validate(source)

    def test_does_not_overwrite_local_changes_or_fetch_after_dirty_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'Tools/NxNative/source').mkdir(parents=True)
            with patch.object(native_update, 'git', side_effect=[native_update.NATIVE, ' M edited.py']) as git:
                with self.assertRaisesRegex(RuntimeError, 'เก็บงาน'):
                    native_update.apply(tmp)
                self.assertEqual(git.call_count, 2)

    def test_wide_window_and_native_update_button_route(self):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QRect
        from studio.storage import Store
        from studio.ui import MainWindow
        from studio import core
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'state')
            store.set('root', tmp)
            screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 1920, 1080))
            with patch('studio.ui.QApplication.primaryScreen', return_value=screen):
                window = MainWindow(store, offline=True)
            self.assertEqual(window.width(), 1680)
            self.assertLessEqual(window.height(), 1040)
            result = dict(update_ok=True, after='a' * 40, scope='independent_source')
            with patch.object(window, 'start') as start, patch('studio.nx2apple.update_native', return_value=result) as update:
                window.check_native_updates(apply=True)
                start.call_args.args[1](core.Context())
                update.assert_called_once()
                start.call_args.args[2](result)
                self.assertIn('aaaaaaaaaaaa', window.native_version.text())
            window.close()
