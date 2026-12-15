import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from studio import nx2apple_update as updater

SOURCE = 'a' * 40
PIN = 'b' * 40
ENGINE = 'c' * 40
SNAP = dict(nx2apple=SOURCE, upstream=PIN, patched_engine=ENGINE)


class UpdateTests(unittest.TestCase):
    def test_native_head_alone_does_not_trigger_a_fork_upgrade(self):
        with patch.object(updater, 'snapshot', return_value=SNAP), \
                patch.object(updater, 'remote_head', side_effect=[SOURCE, 'd' * 40]), \
                patch.object(updater.urllib.request, 'urlopen') as download:
            download.return_value.__enter__.return_value = io.BytesIO((PIN + '\n').encode())
            result = updater.inspect(Path('source'))
            self.assertFalse(result['update_available'])
            self.assertTrue(result['upstream_differs_from_pin'])
            self.assertEqual(result['latest_official_pin'], PIN)

    def test_update_refuses_user_edits_before_fetching(self):
        def git(folder, *args):
            return updater.ORIGIN if args[0] == 'remote' else ' M edited.py'
        with tempfile.TemporaryDirectory() as tmp, patch.object(updater, 'git', side_effect=git) as calls:
            with self.assertRaisesRegex(RuntimeError, 'เก็บงาน'):
                updater.apply(tmp, Path('worker.py'))
            self.assertFalse(any('fetch' in call.args for call in calls.call_args_list))

    def test_failed_verification_records_and_restores_previous_source(self):
        head = [SOURCE]
        target = 'd' * 40
        def git(folder, *args):
            if args[0] == 'remote':
                return updater.ORIGIN
            if args[:2] == ('rev-parse', 'FETCH_HEAD'):
                return target
            if args[:2] == ('rev-parse', 'HEAD'):
                return head[0]
            if args[0] == 'merge':
                head[0] = target
            if args[0] == 'switch':
                head[0] = args[-1]
            return ''
        with tempfile.TemporaryDirectory() as tmp, patch.object(updater, 'git', side_effect=git), \
                patch.object(updater, 'clean'), patch.object(updater, 'snapshot', return_value=SNAP), \
                patch.object(updater, 'sync', return_value='synced') as sync, \
                patch.object(updater, 'verify', side_effect=RuntimeError('CLI contract changed')):
            with self.assertRaisesRegex(RuntimeError, 'Rollback: restored'):
                updater.apply(tmp, Path('worker.py'))
            self.assertEqual(head[0], SOURCE)
            self.assertEqual(sync.call_count, 2)
            receipt = next((Path(tmp) / 'Tools/NX2Apple/state').glob('update-*/receipt.json'))
            journal = json.loads(receipt.read_text())
            self.assertEqual(journal['status'], 'failed')
            self.assertEqual(journal['rollback'], 'restored')

    def test_success_records_paired_versions_despite_missing_metal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(updater, 'git', return_value=updater.ORIGIN), \
                patch.object(updater, 'clean'), patch.object(updater, 'snapshot', return_value=SNAP), \
                patch.object(updater, 'sync', return_value='synced'), \
                patch.object(updater, 'verify', return_value=dict(ready=False, probes=[
                    dict(name='Metal', required=True, state='missing')])):
            result = updater.apply(tmp, Path('worker.py'))
            self.assertTrue(result['update_ok'])
            self.assertFalse(result['toolchain_ready'])
            self.assertFalse(result['changed'])
            versions = json.loads((Path(tmp) / 'Tools/NX2Apple/versions.json').read_text())
            self.assertEqual(versions['upstream'], PIN)
