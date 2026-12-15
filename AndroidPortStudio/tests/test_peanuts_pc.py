import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import peanuts_pc as pc


class PcPackTests(unittest.TestCase):
    def test_code_pack_not_marked_playable_without_shaders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'pack.tsv').write_text('format\t1\ntitle_id\t010062E01FE0C000\nversion\t196608\ntarget\tandroid\nmodules\tmain\n')
            for suffix in ('.patched.bin', '.android.key', '.fixups.tsv'): (root / ('main' + suffix)).write_bytes(b'code')
            plan = {'title_id':'010062E01FE0C000', 'version':'v196608'}
            result = pc.validate_code_pack(root, plan)
            self.assertFalse(result['shaders_ready'])
            with self.assertRaises(ValueError): pc.validate_code_pack(root, {**plan, 'version':'v262144'})

    def test_dump_links_do_not_copy_or_overwrite_originals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); original = root / 'original'; original.mkdir()
            (original / 'asset').write_bytes(b'own game')
            target = root / 'dump'
            pc.link_tree(original, target)
            self.assertTrue(__import__('os').path.samefile(original / 'asset', target / 'asset'))
            (target / 'asset').unlink(); (target / 'asset').write_bytes(b'unexpected')
            with self.assertRaises(ValueError): pc.link_tree(original, target)
            self.assertEqual((original / 'asset').read_bytes(), b'own game')

    def test_pc_requires_opt_in_and_handoff_requires_completed_code(self):
        with self.assertRaisesRegex(ValueError, 'ทดลอง'):
            pc.prepare_pc(None, None, {'compatibility':{'supported':False}}, None, 1, False)
        device = Mock()
        with self.assertRaises(ValueError): pc.send_hybrid(device, {'pc_code_ready':False})
        device.run.assert_not_called()
