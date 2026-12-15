import json
import os
import sys
import tempfile
import unittest
import zipfile
import subprocess
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backend as b


class BackendTests(unittest.TestCase):
    def test_embedded_runtime_imports_sibling_modules(self):
        runtime = Path(__file__).resolve().parents[1] / 'runtime/python.exe'
        if not runtime.is_file(): self.skipTest('Embedded runtime is not beside this source checkout')
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'sibling_probe.py').write_text('VALUE = 37\n')
            script = folder / 'entry.py'
            script.write_text('import sibling_probe\nprint(sibling_probe.VALUE)\n')
            result = subprocess.run([str(runtime), str(script)], cwd=runtime.parent, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), '37')
    def test_device_shader_failure_is_actionable(self):
        text = json.dumps({'ev': 'say', 'msg': "[RED] Game's shaders need preparation: connect it (adb) and port again (no device connected)"})
        message = b.failure_message(text, 1, 'build.log')
        self.assertIn('USB debugging', message)
        self.assertIn('build.log', message)
        self.assertNotIn('"ev"', message)
        self.assertNotIn('รออุปกรณ์', b.failure_message(json.dumps({'ev':'say','msg':'[RED] shader compilation failed'}), 1, 'x.log'))
    def test_scan_and_hardlink_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); game = root / 'game'; game.mkdir()
            (game / 'Base[010062E01FE0C000][v196608].xci').write_bytes(b'base')
            (game / 'DLC.nsp').write_bytes(b'dlc')
            (game / 'old-work').mkdir(); (game / 'old-work' / 'duplicate.nsp').write_bytes(b'ignore')
            rows = b.scan(game); self.assertEqual(len(rows), 2)
            stage = b.stage(root / 'engine', 'test', rows[:1])
            linked = next(stage.glob('part*'))
            self.assertTrue(os.path.samefile(linked, rows[0]['path']))
            self.assertIn('[v196608]', linked.name)
            self.assertEqual(len(list(stage.glob('part*'))), 1)
            Path(rows[0]['path']).write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'เปลี่ยน'): b.stage(root / 'engine', 'test', rows[:1])

    def test_unsupported_inspect_is_still_data(self):
        info = b.parse_json('{"supported":false,"title_id":"123","reason":"not ported"}')
        self.assertFalse(info['supported']); self.assertEqual(info['reason'], 'not ported')

    def test_install_never_replaces_signer(self):
        args = b.install_args({'apk': 'a.apk', 'data': 'a-data'}, 'serial1')
        self.assertNotIn('--replace-signer', args)
        self.assertEqual(args[args.index('--device') + 1], 'serial1')
        with self.assertRaises(ValueError): b.install_args({}, '')

    def test_verify_real_apk_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); apk = root / 'game.apk'; data = root / 'game-data'; data.mkdir()
            with zipfile.ZipFile(apk, 'w') as z:
                z.writestr('AndroidManifest.xml', 'manifest'); z.writestr('lib/arm64-v8a/libgame.so', 'native')
            with self.assertRaises(ValueError): b.verify_result({'apk': str(apk), 'data': str(data)})
            (data / 'nx2a-data.json').write_text('{}')
            self.assertGreater(b.verify_result({'apk': str(apk), 'data': str(data)})['bytes'], 0)
            wrong = root / 'wrong.apk'
            with zipfile.ZipFile(wrong, 'w') as z: z.writestr('Payload/old.app/Info.plist', 'ipa')
            with self.assertRaises(ValueError): b.verify_result({'apk': str(wrong), 'data': str(data)})


if __name__ == '__main__': unittest.main()
