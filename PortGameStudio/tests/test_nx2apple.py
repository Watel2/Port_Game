import hashlib
import io
import json
import os
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from studio import core, nx2apple
from test_core import PROFILE, ipa_bytes, romfs_bytes


class NX2AppleTests(unittest.TestCase):
    def test_stage_reuses_romfs_and_isolates_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'prepared'
            (source / 'Documents/aoc').mkdir(parents=True)
            (source / 'extract/ExeFS').mkdir(parents=True)
            (source / 'extract/ExeFS/main').write_bytes(b'original-executable')
            image = source / 'Documents/RomFS.img'
            image.write_bytes(romfs_bytes())
            (source / 'Documents/aoc/1.img').write_bytes(b'dlc')
            report = dict(output=str(source), title_id=PROFILE.id, package=1,
                          romfs=dict(bytes=image.stat().st_size, identity=core.image_identity(image),
                                     sha256=core.sha_file(image, core.Context())),
                          dlc=[dict(file='1.img', sha256=hashlib.sha256(b'dlc').hexdigest())])
            work = nx2apple.stage(root, report, core.Context())
            staged = work / 'extract/v1/RomFS.img'
            self.assertTrue(os.path.samefile(image, staged))
            self.assertFalse(os.path.samefile(source / 'extract/ExeFS/main', work / 'extract/v1/ExeFS/main'))
            (work / 'extract/v1/ExeFS/main').write_bytes(b'rewritten')
            self.assertEqual((source / 'extract/ExeFS/main').read_bytes(), b'original-executable')
            self.assertEqual((work / 'aoc/1.img').read_bytes(), b'dlc')

    def test_low_space_stops_before_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = dict(output=tmp, romfs=dict(bytes=30 * nx2apple.GIB))
            with patch('studio.nx2apple.shutil.disk_usage') as usage:
                usage.return_value.free = nx2apple.GIB
                with self.assertRaisesRegex(RuntimeError, 'พื้นที่'):
                    nx2apple.stage(tmp, report, core.Context())
            self.assertEqual(list((Path(tmp) / 'Workspace/NX2Apple').iterdir()), [])

    def test_missing_tools_stop_before_build_or_staging(self):
        checked = dict(ready=False, disk=dict(free_bytes=50, required_bytes=100, reuse='hardlink'),
                       probes=[dict(name='Metal', required=True, state='missing')])
        with tempfile.TemporaryDirectory() as tmp, patch('studio.nx2apple.check', return_value=checked), \
                patch('studio.nx2apple.stage') as stage:
            with self.assertRaisesRegex(RuntimeError, 'Metal'):
                nx2apple.build(tmp, {}, 'Game', core.Context())
            stage.assert_not_called()

    def test_cleanup_requires_matching_verified_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / 'Workspace/NX2Apple/job'
            job.mkdir(parents=True)
            (job / 'keep.txt').write_text('keep')
            output = root / 'output'
            output.mkdir()
            nx2apple.save(job / 'studio-job.json', dict(backend='nx2apple', work=str(job.resolve())))
            nx2apple.save(output / 'delivery-receipt.json', dict(status='not-delivered'))
            with self.assertRaisesRegex(ValueError, 'receipt'):
                nx2apple.cleanup_job(root, job, output, core.Context())
            self.assertTrue((job / 'keep.txt').exists())
            with self.assertRaisesRegex(ValueError, 'outside'):
                nx2apple.cleanup_job(root, root, output, core.Context())

    def test_loose_icons_only_allowed_for_explicit_windows_backend(self):
        source = io.BytesIO(ipa_bytes())
        result = io.BytesIO()
        bundle = 'org.nxnative.' + PROFILE.id.lower() + '.nx2apple'
        with zipfile.ZipFile(source) as original, zipfile.ZipFile(result, 'w') as output:
            for item in original.infolist():
                if item.filename.endswith('Assets.car'):
                    continue
                value = original.read(item)
                if item.filename.endswith('Info.plist'):
                    info = plistlib.loads(value)
                    info['CFBundleIdentifier'] = bundle
                    info['CFBundleIcons'] = dict(CFBundlePrimaryIcon=dict(CFBundleIconFiles=['AppIcon60x60']))
                    value = plistlib.dumps(info)
                output.writestr(item, value)
            output.writestr('Payload/DmIOS.app/AppIcon60x60@3x.png', b'icon-fixture')
        with tempfile.TemporaryDirectory() as tmp:
            ipa = Path(tmp) / 'test.ipa'
            ipa.write_bytes(result.getvalue())
            with self.assertRaises(ValueError):
                core.validate_ipa(ipa, PROFILE, core.Context())
            with self.assertRaisesRegex(ValueError, 'ไอคอน'):
                core.validate_ipa(ipa, PROFILE, core.Context(), expected_bundle=bundle)
            check = core.validate_ipa(ipa, PROFILE, core.Context(), expected_bundle=bundle, allow_loose_icons=True)
            self.assertEqual(check['bundle_id'], bundle)

    def test_cleanup_success_keeps_original_and_verified_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / 'Workspace/NX2Apple/job'
            job.mkdir(parents=True)
            original = root / 'original.img'
            original.write_bytes(b'owned-original')
            os.link(original, job / 'RomFS.img')
            output = root / 'output'
            (output / 'Documents').mkdir(parents=True)
            os.link(original, output / 'Documents/RomFS.img')
            ipa = output / 'verified.ipa'
            ipa.write_bytes(b'verified-ipa')
            ctx = core.Context()
            marker = dict(backend='nx2apple', work=str(job.resolve()),
                          prepared=dict(romfs=dict(sha256=core.sha_file(original, ctx)), dlc=[]))
            nx2apple.save(job / 'studio-job.json', marker)
            nx2apple.save(output / 'delivery-receipt.json', dict(status='delivered', work=str(job.resolve()),
                           output=str(output.resolve()), ipa=str(ipa), sha256=core.sha_file(ipa, ctx)))
            nx2apple.cleanup_job(root, job, output, ctx)
            self.assertFalse(job.exists())
            self.assertEqual(original.read_bytes(), b'owned-original')
            self.assertEqual((output / 'Documents/RomFS.img').read_bytes(), b'owned-original')

    def test_preflight_reports_missing_data_even_when_compilers_pass(self):
        with tempfile.TemporaryDirectory() as tmp, patch('studio.nx2apple.invoke', return_value=dict(ready=True, probes=[])):
            result = nx2apple.check(tmp, dict(output=tmp, romfs=dict(bytes=1)), core.Context())
            self.assertFalse(result['ready'])
            self.assertIn('RomFS.img', result['error'])

    def test_missing_spirv_cross_stops_before_shader_stage(self):
        from studio.nx2apple_worker import toolchain_report
        tc = SimpleNamespace(check_all=lambda deep: [SimpleNamespace(
            id='spirv-cross', name='SPIRV-Cross', state='missing', detail='', hint='', path='', required=False)])
        report = toolchain_report(tc)
        self.assertFalse(report['ready'])
        self.assertTrue(report['probes'][0]['required'])

    def test_old_sdk_is_rejected_despite_passing_minimal_compile_probe(self):
        from studio.nx2apple_worker import toolchain_report
        rows = [SimpleNamespace(id=ident, name=ident, state='ok', detail='', hint='', path='', required=True)
                for ident in ('ios_sdk', 'spirv-cross', 'probe_compile')]
        tc = SimpleNamespace(check_all=lambda deep: rows, SDK_PINNED='iPhoneOS27.2.sdk',
                             ios_sdk=lambda: Path('sdk'), sdk_version=lambda p: ('26.5', 'old'))
        report = toolchain_report(tc)
        self.assertFalse(report['ready'])
        self.assertEqual(next(r for r in report['probes'] if r['id']=='ios_sdk')['state'], 'wrong')

    def test_resume_rejects_another_game_and_reuses_matching_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / 'Workspace/NX2Apple/job'
            (work / 'extract/v1').mkdir(parents=True)
            image = work / 'extract/v1/RomFS.img'
            image.write_bytes(b'owned-data')
            report = dict(title_id=PROFILE.id, version='1.0', package=1, build_id='a' * 32,
                          romfs=dict(sha256=core.sha_file(image, core.Context())), dlc=[])
            nx2apple.save(work / 'studio-job.json', dict(backend='nx2apple', work=str(work.resolve()), prepared=report))
            self.assertEqual(nx2apple.resume_input(root, report, work, core.Context()), work.resolve())
            with self.assertRaisesRegex(ValueError, 'does not match'):
                nx2apple.resume_input(root, dict(report, package=2), work, core.Context())
            with self.assertRaisesRegex(ValueError, 'outside'):
                nx2apple.resume_input(root, report, root, core.Context())

    def test_resume_can_continue_with_an_existing_empty_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / 'Workspace/NX2Apple/job'
            output = root / 'Output_IPA/Game-1.0-NX2Apple-job'
            output.mkdir(parents=True)
            report = dict(title_id=PROFILE.id, version='1.0', package=1, build_id='a' * 32)
            with patch('studio.nx2apple.check', return_value={'ready': True}), \
                    patch('studio.nx2apple.resume_input', return_value=work), \
                    patch('studio.nx2apple.invoke', side_effect=RuntimeError('reached compiler')):
                with self.assertRaisesRegex(RuntimeError, 'reached compiler'):
                    nx2apple.build(root, report, 'Game', core.Context(), resume_work=work)

    def test_ui_routes_nx2apple_without_github_or_wsm(self):
        from PySide6.QtWidgets import QApplication
        from studio.storage import Store
        from studio.ui import MainWindow
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'state')
            store.set('root', tmp)
            ident = store.add_project('Game', tmp, PROFILE.id)
            store.set('prepared:' + ident, dict(complete=True, title_id=PROFILE.id, package=1))
            window = MainWindow(store, offline=True)
            window.choose_project(ident)
            window.backend_combo.setCurrentIndex(window.backend_combo.findData('nx2apple'))
            with patch.object(window, 'start') as start, patch('studio.nx2apple.build', return_value={'output': tmp}) as build, \
                    patch('studio.core.dispatch') as dispatch, patch('studio.wsm.build') as wsm:
                window.build_current()
                self.assertEqual(start.call_args.args[0], 'Build NX2Apple')
                start.call_args.args[1](core.Context())
                build.assert_called_once()
                dispatch.assert_not_called()
                wsm.assert_not_called()
            window.close()

    def test_build_uses_clean_app_name_without_nx2apple_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / 'Workspace/NX2Apple/job'
            work.mkdir(parents=True)
            report = dict(title_id=PROFILE.id, version='7.3.0', package=1376256, build_id='a' * 32,
                          romfs=dict(bytes=100, identity=dict(size=100, index='0123')))
            captured = {}

            def fake_invoke(r, action, ctx, req=None):
                captured['request'] = req
                raise RuntimeError('stop before validate')

            with patch('studio.nx2apple.check', return_value={'ready': True}), \
                    patch('studio.nx2apple.stage', return_value=work), \
                    patch('studio.nx2apple.invoke', side_effect=fake_invoke):
                with self.assertRaisesRegex(RuntimeError, 'stop before validate'):
                    nx2apple.build(root, report, 'Inazuma Eleven Victory Road', core.Context())

            args = captured['request']['arguments']
            self.assertEqual(args[args.index('--app-name') + 1], 'Inazuma Eleven Victory Road')
            self.assertEqual(args[args.index('--bundle-id') + 1], f'org.nxnative.{PROFILE.id.lower()}.nx2apple')


if __name__ == '__main__':
    unittest.main()
