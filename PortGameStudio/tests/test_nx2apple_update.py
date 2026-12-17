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

    def test_advance_to_falls_back_to_switch_on_unrelated_histories(self):
        calls = []

        def fake_git(folder, *args):
            calls.append(args)
            if args[0] == 'merge':
                raise RuntimeError('fatal: refusing to merge unrelated histories')
            return ''

        target = 'e' * 40
        with patch.object(updater, 'git', side_effect=fake_git):
            updater.advance_to(Path('repo'), target)
        self.assertEqual(calls, [('merge', '--ff-only', target), ('switch', '-C', 'main', target)])

        with patch.object(updater, 'git', side_effect=RuntimeError('network timeout')):
            with self.assertRaisesRegex(RuntimeError, 'network timeout'):
                updater.advance_to(Path('repo'), target)

    def test_native_update_handles_shallow_unrelated_histories(self):
        from studio import native_update
        head = [SOURCE]
        target = 'f' * 40

        def fake_git(folder, *args):
            if args[0] == 'remote':
                return updater.NATIVE
            if args[0] == 'status':
                return ''
            if args[:2] == ('rev-parse', 'HEAD'):
                return head[0]
            if args[:2] == ('rev-parse', 'FETCH_HEAD'):
                return target
            if args[0] == 'merge':
                raise RuntimeError('fatal: refusing to merge unrelated histories')
            if args[0] == 'switch':
                head[0] = args[-1]
            return ''

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'Tools/NxNative/source'
            src.mkdir(parents=True)
            with patch.object(native_update, 'git', side_effect=fake_git), \
                    patch.object(native_update, 'advance_to', side_effect=lambda s, t: updater.advance_to(s, t)) as adv, \
                    patch.object(updater, 'git', side_effect=fake_git), \
                    patch.object(native_update, 'validate', return_value=dict(source_syntax_checked=[], build_tested=False)):
                res = native_update.apply(tmp)
            self.assertTrue(res['update_ok'])
            self.assertTrue(res['changed'])
            self.assertEqual(res['after'], target)
            adv.assert_called_once()
