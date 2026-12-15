import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import peanuts_bridge as p


class PeanutsTests(unittest.TestCase):
    def test_actual_profile_version_is_not_relabeled(self):
        old = p.check_version('010062E01FE0C000', 'v196608')
        new = p.check_version('010062E01FE0C000', 'v262144')
        self.assertFalse(old['supported']); self.assertTrue(new['supported'])
        self.assertFalse(p.check_version('010093C01F256000', 'v65536')['supported'])

    def test_plan_separates_engine_and_preserves_real_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); staged = root / 'staged'; staged.mkdir()
            game = root / 'base.nsp'; game.write_bytes(b'base'); st = game.stat()
            (staged / 'sources.json').write_text(json.dumps([{'name':'base.nsp','path':str(game),'size':st.st_size,'mtime':st.st_mtime_ns}]))
            (staged / 'studio-cnmt.json').write_text(json.dumps({'part.nsp':{'contents':[{'type':'Application','title_id':'010062E01FE0C000','version':0},{'type':'Patch','title_id':'010062E01FE0C800','version':196608}]}}))
            plan = p.make_plan(root / 'nx2arm', staged, 'Digimon')
            self.assertEqual(plan['version'], 'v196608')
            self.assertFalse(plan['compatibility']['supported']); self.assertFalse(plan['pack_ready'])
            self.assertIn('PeanutsStudio', plan['plan'])
            self.assertTrue(__import__('os').path.samefile(game, plan['sources'][0]['input']))

    def test_bad_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'bad.json'
            file.write_text(json.dumps({'engine':'peanuts','title_id':'010062E01FE0C000','remote':'/sdcard/Android/data/another.app/files'}))
            with self.assertRaises(ValueError): p.load_plan(file)

    def test_untested_send_requires_explicit_flag(self):
        with self.assertRaisesRegex(ValueError, 'โหมดทดลอง'):
            p.send_inputs(None, {'compatibility':{'supported':False}}, False)

    def test_build_anyway_only_after_explicit_opt_in(self):
        from unittest.mock import Mock
        plan = {'title_id':'010062E01FE0C000','compatibility':{'supported':False}}
        device = Mock()
        with self.assertRaises(ValueError): p.request_build(device, plan, False)
        device.ctl.assert_not_called()
        device.ctl.side_effect = [{'studio_result':{'ok':False,'error':'wrong_version'}}, {'studio_result':{'ok':True}}]
        self.assertTrue(p.request_build(device, plan, True)['studio_result']['ok'])
        self.assertEqual(device.ctl.call_args.kwargs['do'], 'try_anyway')
