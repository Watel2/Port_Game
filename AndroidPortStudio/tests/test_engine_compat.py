import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine_compat import adapt_progress, fix_datapack


class CompatibilityTests(unittest.TestCase):
    def test_old_and_new_callbacks(self):
        rows = []
        adapt_progress(lambda what: rows.append(what))('RomFS', 3, 7)
        self.assertEqual(rows, ['RomFS'])
        adapt_progress(lambda what, done, total: rows.append((what, done, total)))('RomFS', 3, 7)
        self.assertEqual(rows[-1], ('RomFS', 3, 7))

    def test_wrapper_preserves_result_and_does_not_hide_internal_errors(self):
        def build(*, progress):
            progress('mods', 1, 2)
            return {'files': 1}
        module = SimpleNamespace(build=build)
        fix_datapack(module)
        rows = []
        self.assertEqual(module.build(progress=lambda what: rows.append(what)), {'files': 1})
        self.assertEqual(rows, ['mods'])
        def broken(what): raise TypeError('internal failure')
        with self.assertRaisesRegex(TypeError, 'internal failure'):
            module.build(progress=broken)
