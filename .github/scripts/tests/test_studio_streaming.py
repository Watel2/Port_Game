import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).resolve().parents[1] / 'studio_game_build.py'
spec = importlib.util.spec_from_file_location('studio_streaming_ci', path)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class StreamTests(unittest.TestCase):
    def test_consumed_part_is_removed_before_next_download(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            blocks = [b'first', b'second', b'third']
            rows = [dict(name=f'input.part.{i:03d}', bytes=len(data), sha256=hashlib.sha256(data).hexdigest()) for i,data in enumerate(blocks)]
            def fetch(name):
                self.assertEqual(list(root.iterdir()), [])
                (root/name).write_bytes(blocks[int(name.rsplit('.',1)[1])])
            stream = runner.VerifiedParts(rows,root,fetch)
            try:
                self.assertEqual(stream.read(7),b'firstse')
                self.assertEqual(stream.read(100),b'condthird')
                self.assertEqual(list(root.iterdir()),[])
            finally:
                stream.close()

    def test_bad_part_is_never_returned_and_cleanup_works(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            rows = [dict(name='input.part.000',bytes=3,sha256=hashlib.sha256(b'yes').hexdigest())]
            stream = runner.VerifiedParts(rows,root,lambda name:(root/name).write_bytes(b'bad'))
            try:
                with self.assertRaises(AssertionError): stream.read(1)
            finally:
                stream.close()
            self.assertEqual(list(root.iterdir()),[])

    def test_large_game_uses_one_part_of_cache(self):
        required=runner.required_storage({'files':[{'bytes':32_134_583_301}], 'parts':[{'bytes':1_500_000_000}]*22})
        self.assertLess(required, 45 << 30)
        self.assertGreaterEqual(required, 32_134_583_301 + (8 << 30))
