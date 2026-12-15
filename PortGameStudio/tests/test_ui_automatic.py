import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import time
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from studio.profiles import Profile
from studio.storage import Store
from studio.ui import MainWindow


class AutomaticUITests(unittest.TestCase):
    def test_prepare_enables_build_and_keeps_profile_snapshot(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(Path(tmp)/'state'); store.set('root',tmp)
            ident=store.add_project('Gundam',tmp,'010093C01F256000')
            window=MainWindow(store,offline=True); window.choose_project(ident)
            errors=[]; window.error=errors.append
            row=dict(path=str(Path(tmp)/'Game.xci'),name='Game.xci',kind='Base',title_id='010093C01F256000',package=0,size=10,verified=True)
            window.current_records=[row]; window.render_files()
            self.assertFalse(window.build_btn.isEnabled())
            profile=Profile('010093C01F256000','Gundam','Gundam','1.0.1',65536,'build-studio-game.yml',
                            'Studio-010093C01F256000-1.0.1-unsigned.ipa','Gundam','#537fc1','PG',
                            inputs={'input_tag':'fixture'},release_prefix='studio')
            result=dict(complete=True,title_id=profile.id,package=65536,build_id='',dynamic_profile=asdict(profile))

            def wait():
                until=time.monotonic()+10
                while window.worker and time.monotonic()<until:
                    app.processEvents(); QTest.qWait(10)
                self.assertFalse(window.worker)
                app.processEvents()

            with patch('studio.build_inputs.prepare_automatic',return_value=result):
                window.prepare_btn.click(); wait()
            self.assertFalse(errors,errors)
            self.assertTrue(window.build_btn.isEnabled())
            self.assertEqual(window.project_profile().workflow,'build-studio-game.yml')
            with patch('studio.core.dispatch',return_value=dict(run_id=123,status='queued',url='https://github.com/owner/repo/actions/runs/123')) as dispatch:
                window.build_btn.click(); wait()
                self.assertEqual(dispatch.call_args.args[2],profile)
            jobs=[j for j in store.jobs() if j['kind']=='สั่ง Build']
            self.assertEqual(jobs[0]['payload']['profile_data'],asdict(profile))
            with patch('studio.core.dispatch') as again:
                window.build_current()
                again.assert_not_called()
            window.close(); app.processEvents()
