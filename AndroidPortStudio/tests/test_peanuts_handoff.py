import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peanuts_handoff import prepare_hybrid


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        pack = Path(self.tmp.name)
        (pack / 'pack.tsv').write_text('title_id\t010057D006492000\nversion\t327680\ntarget\tandroid\nmodules\tmain\n')
        for suffix in ('.patched.bin', '.android.key', '.fixups.tsv'): (pack / ('main' + suffix)).write_bytes(b'converted')
        self.plan = {'title_id':'010057D006492000','version':'v327680','pc_pack':str(pack), 'compatibility':{'supported':True},
                     'hybrid_remote':'/sdcard/AndroidPortStudio/PeanutsHybrid/010057D006492000/50199b0ba0c23371'}
        self.remote = self.plan['hybrid_remote'] + '/010057D006492000-work/android-pack'

    def device(self, path):
        device = Mock()
        device.ctl.side_effect = [{'studio_result':{'ok':False,'error':'built'}},
            {'library':[{'title_id':self.plan['title_id'],'listed':True,'pack':path}]}, {'studio_result':{'ok':True}}]
        device.run.return_value = hashlib.sha256(b'converted').hexdigest() + ' file'
        return device

    def test_existing_identical_pack_prepares_without_overwriting(self):
        device = self.device(self.remote.replace('/sdcard/', '/storage/emulated/0/'))
        result = prepare_hybrid(device, self.plan, False)
        self.assertEqual(result['status'], 'android_prepare_requested')
        self.assertTrue(result['code_hashes_matched']); self.assertFalse(result['pack_ready'])
        self.assertEqual(device.ctl.call_args.args[0], 'prepare')
        self.assertTrue(all(c.args[0][:2] == ['shell','sha256sum'] for c in device.run.call_args_list))

    def test_existing_other_pack_requires_manual_import(self):
        device = self.device('/sdcard/OtherGamePack')
        result = prepare_hybrid(device, self.plan, False)
        self.assertEqual(result['status'], 'manual_pack_import_required')
        self.assertEqual(device.ctl.call_count, 2); device.run.assert_not_called()

    def test_different_code_never_prepares_or_overwrites(self):
        device = self.device(self.remote); device.run.return_value = '0'*64 + ' file'
        self.assertEqual(prepare_hybrid(device, self.plan, False)['status'], 'manual_pack_import_required')
        self.assertEqual(device.ctl.call_count, 2)
