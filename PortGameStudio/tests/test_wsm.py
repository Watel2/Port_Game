import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from studio import wsm, core
from studio.storage import Store
from studio.ui import MainWindow


class WSMTests(unittest.TestCase):
    def test_observed_apple_silicon_requirement_stops_before_transfer(self):
        report=dict(title_id='0100309016E7A000',build_id='14c878ecca9d7cb5b57e9b492b1bdb92')
        self.assertIn('Apple Silicon',wsm.unsupported_reason(report))
        with patch('studio.wsm.load_backend') as load:
            with self.assertRaisesRegex(RuntimeError,'Apple Silicon'):
                wsm.build(None,report,'Demon Slayer',core.Context())
            load.assert_not_called()
        self.assertFalse(wsm.unsupported_reason(dict(report,build_id='0'*32)))

    def test_backend_persist_and_route_without_workflow(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'state'); store.set('root',tmp)
            ident=store.add_project('Test',tmp,'010093C01F256000')
            window=MainWindow(store,offline=True)
            window.choose_project(ident)
            window.backend_combo.setCurrentIndex(1)
            self.assertEqual(store.get('build_backend'),'wsm')
            row=dict(path=str(Path(tmp)/'Game.xci'),name='Game.xci',kind='Base',title_id='010093C01F256000',package=0,size=10,verified=True)
            window.current_records=[row]; window.render_files()
            with patch.object(window,'start') as prepared_start, patch('studio.wsm.prepare',return_value={}) as prepare, patch('studio.build_inputs.prepare_automatic') as github_prepare:
                window.prepare_current()
                prepared_start.call_args.args[1](core.Context())
                prepare.assert_called_once()
                github_prepare.assert_not_called()
            report=dict(complete=True,title_id='010093C01F256000',package=65536)
            store.set('prepared:'+ident,report)
            window.choose_project(ident)
            self.assertTrue(window.build_btn.isEnabled())
            with patch.object(window,'start') as start, patch('studio.core.dispatch') as dispatch, patch('studio.wsm.build',return_value={'output':tmp}) as build:
                window.build_current()
                self.assertEqual(start.call_args.args[0],'Build WSM')
                start.call_args.args[1](core.Context())
                build.assert_called_once()
                dispatch.assert_not_called()
            window.close()

    def test_preflight_result_disables_wsm_without_dispatching_github(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'state');store.set('root',tmp)
            ident=store.add_project('Test',tmp,'010093C01F256000')
            report=dict(complete=True,title_id='010093C01F256000',package=1)
            store.set('prepared:'+ident,report)
            window=MainWindow(store,offline=True);window.choose_project(ident);window.backend_combo.setCurrentIndex(1)
            result=dict(status='requires_apple_silicon',blockers={'ue_legacy':'inline'})
            with patch.object(window,'start') as start,patch('studio.wsm_check.analyze',return_value=result),patch('studio.core.dispatch') as dispatch:
                window.check_wsm_current()
                self.assertEqual(start.call_args.args[1](core.Context()),result)
                start.call_args.args[2](result)
                self.assertFalse(window.build_btn.isEnabled())
                self.assertEqual(store.get('build_backend'),'wsm')
                dispatch.assert_not_called()
            window.close()

    def test_wsm_prepare_does_not_archive_or_upload(self):
        report={'complete':True}
        with patch('studio.wsm.reusable_report',return_value=report),patch('studio.wsm.package_inputs') as package,patch('studio.build_inputs.upload_inputs') as upload,patch('studio.wsm_check.analyze',return_value={'status':'no_known_blocker'}):
            self.assertEqual(wsm.prepare(None,None,None,None,None,None,core.Context())['backend'],'wsm')
            self.assertFalse(package.call_args.kwargs['archive'])
            upload.assert_not_called()

    def test_survey_work_is_inside_managed_job(self):
        from studio.wsm_guest_build import prepare_build_work
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'job';root.mkdir();(root/'extract').mkdir()
            (root/'build-manifest.json').write_text('{}')
            try:build=prepare_build_work(root)
            except OSError as e:
                if getattr(e,'winerror',None)==1314:self.skipTest('Windows symlink privilege unavailable')
                raise
            self.assertEqual(build.parent,root)
            self.assertEqual((build/'extract').resolve(),(root/'extract').resolve())
            survey=build.parent/'010093C01F256000_survey'
            self.assertTrue(survey.is_relative_to(root))
            (build/'extract').unlink()
            (build/'extract').symlink_to(Path(tmp),target_is_directory=True)
            with self.assertRaises(ValueError):prepare_build_work(root)

    def test_direct_manifest_does_not_bypass_github_archive_validation(self):
        import importlib.util
        path=Path(__file__).resolve().parents[2]/'.github/scripts/studio_game_build.py'
        spec=importlib.util.spec_from_file_location('pipeline_validation',path)
        pipeline=importlib.util.module_from_spec(spec);spec.loader.exec_module(pipeline)
        prefix='extract/v1/'
        manifest=dict(schema=1,nxnative_commit=pipeline.COMMIT,title_id='010093C01F256000',version='1.0.1',package=1,
                      build_id='0'*32,romfs=dict(index='0'*16,size=1),
                      files=[dict(name=prefix+n,bytes=1,sha256='0'*64) for n in ('RomFS.img','control.nacp','icon.jpg','ExeFS/main','ExeFS/main.npdm')])
        pipeline.validate_manifest(manifest,local_inputs=True)
        with self.assertRaises(KeyError):pipeline.validate_manifest(manifest)
        manifest['files'][0]['sha256']='bad'
        with self.assertRaises(AssertionError):pipeline.validate_manifest(manifest,local_inputs=True)

    def test_scp_strips_extended_windows_prefix(self):
        import os
        if os.name != 'nt': self.skipTest('Windows path behavior')
        result=wsm.scp_source(core.io_path('C:/Port_Game/Game/data.img'), cwd='C:/Port_Game')
        self.assertNotIn(':',result)
        self.assertNotIn('\\\\?\\',result)
        self.assertEqual(result,'Game/data.img')
        with patch('os.getcwd', return_value='C:\\Port_Game'):
            default_result = wsm.scp_source(core.io_path('C:/Port_Game/Game/data.img'))
        self.assertEqual(default_result, 'Game/data.img')

    def test_scp_cross_drive_does_not_crash(self):
        import os
        if os.name != 'nt': self.skipTest('Windows path behavior')
        result = wsm.scp_source(core.io_path('D:/Games/Test/data.img'), cwd='C:/Port_Game')
        self.assertNotIn('\\\\?\\', result)
        self.assertEqual(result, 'D:/Games/Test/data.img')
        arg, workdir = wsm.scp_transfer(core.io_path('D:/Games/Test/data.img'), cwd='C:/Port_Game')
        self.assertEqual(arg, 'data.img')
        self.assertNotIn(':', arg)
        self.assertEqual(Path(workdir), Path('D:/Games/Test'))

    def test_local_input_rejects_escape(self):
        report=dict(package=1,output='C:/unused')
        for bad in ('extract/v1/../outside','extract/v2/main','/etc/passwd'):
            with self.assertRaises(ValueError): wsm.local_input(report,bad)

    def test_bad_dlc_preserved_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'Documents/aoc').mkdir(parents=True)
            (root/'Documents/aoc/1.img').write_bytes(b'original')
            report=dict(output=str(root),dlc=[dict(file='1.img',sha256='0'*64)])
            with self.assertRaises(ValueError):
                wsm.preserve_dlc(report,root/'export',core.Context())
            self.assertEqual((root/'Documents/aoc/1.img').read_bytes(),b'original')

    def test_delivery_not_called_after_compile_failure(self):
        import contextlib
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            report=dict(output=tmp,package=1)
            from unittest.mock import MagicMock
            helper=MagicMock()
            helper.STATE=Path(tmp)
            helper.operation=contextlib.nullcontext
            manifest=dict(title_id='010093C01F256000',version='1.0.1',files=[])
            with patch('studio.wsm_check.analyze',return_value={'status':'no_known_blocker'}),patch('studio.wsm.load_backend',return_value=helper),patch('studio.wsm.package_inputs',return_value=(Path(tmp),manifest)),patch('studio.core.command',side_effect=RuntimeError('failed')):
                with self.assertRaises(RuntimeError): wsm.build(tmp,report,'Test',core.Context())
            helper.finalize.assert_not_called()

if __name__=='__main__': unittest.main()
