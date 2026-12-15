import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from studio import core

script = Path(__file__).resolve().parents[2] / '.github/scripts/studio_game_build.py'
if not script.is_file():
    script = Path(__file__).resolve().parents[1] / 'WorkflowScripts/studio_game_build.py'
spec = importlib.util.spec_from_file_location('studio_runner_stream_tests', script)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class StreamingTests(unittest.TestCase):
    def test_parts_are_verified_and_released_before_next_download(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            data = [b'first', b'second', b'last']
            rows = [dict(name=f'input.part.{i:03d}', bytes=len(b), sha256=hashlib.sha256(b).hexdigest()) for i,b in enumerate(data)]
            calls = []
            def download(name):
                self.assertEqual(list(directory.iterdir()), [])
                calls.append(name)
                (directory/name).write_bytes(data[int(name.rsplit('.',1)[1])])
            stream = runner.VerifiedParts(rows, directory, download)
            try:
                self.assertEqual(stream.read(7), b'firstse')
                self.assertEqual(stream.read(100), b'condlast')
                self.assertEqual(stream.read(10), b'')
                self.assertEqual(calls, [r['name'] for r in rows])
                self.assertEqual(list(directory.iterdir()), [])
            finally:
                stream.close()

    def test_corruption_is_rejected_before_bytes_are_exposed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            row = dict(name='input.part.000', bytes=3, sha256=hashlib.sha256(b'yes').hexdigest())
            stream = runner.VerifiedParts([row],path,lambda name:(path/name).write_bytes(b'bad'))
            try:
                with self.assertRaisesRegex(AssertionError,'checksum mismatch'):
                    stream.read(1)
            finally:
                stream.close()
            self.assertEqual(list(path.iterdir()), [])

    def test_partial_read_cleanup_and_streaming_capacity(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            row = dict(name='input.part.000',bytes=3,sha256=hashlib.sha256(b'yes').hexdigest())
            stream=runner.VerifiedParts([row],p,lambda name:(p/name).write_bytes(b'yes'))
            self.assertEqual(stream.read(1),b'y')
            stream.close()
            self.assertEqual(list(p.iterdir()),[])
        manifest = {'files':[{'bytes':30 << 30}], 'parts':[{'bytes':1_500_000_000}]*22}
        self.assertLess(runner.required_storage(manifest),45 << 30)
        self.assertGreater(runner.required_storage(manifest),38 << 30)


class FailureReasonTests(unittest.TestCase):
    def test_action_error_annotation_is_returned(self):
        info={'status':'completed','conclusion':'failure','html_url':'url','run_attempt':2}
        jobs={'jobs':[{'conclusion':'failure','check_run_url':'https://api.github.com/repos/owner/repo/check-runs/123',
                       'steps':[{'name':'Fetch inputs','status':'completed','conclusion':'failure'}]}]}
        annotations=[{'annotation_level':'failure','title':'Studio build failed','message':'Runner disk full'}]
        with patch.object(core,'gh_json',side_effect=[info,jobs,annotations]):
            self.assertEqual(core.run_status('owner/repo',1,core.Context())['failure_reason'],'Runner disk full')

    def test_missing_annotation_still_names_failed_step(self):
        info={'status':'completed','conclusion':'failure','html_url':'url'}
        jobs={'jobs':[{'conclusion':'failure','steps':[{'name':'Fetch inputs','status':'completed','conclusion':'failure'}]}]}
        with patch.object(core,'gh_json',side_effect=[info,jobs]):
            self.assertIn('Fetch inputs',core.run_status('owner/repo',1,core.Context())['failure_reason'])
