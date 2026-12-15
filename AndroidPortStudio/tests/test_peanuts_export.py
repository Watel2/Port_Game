import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peanuts_export import selection, pull_verified, export_game


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plan = {'title_id':'010057D006492000', 'name':'Octopath Traveler', 'version':'v327680'}
        self.status = {'job':{'title_id':self.plan['title_id'], 'state':'done'}, 'app':{'version':'0.1.11'},
            'library':[{'title_id':self.plan['title_id'], 'listed':True, 'game':'/sdcard/Game/Dump', 'pack':'/sdcard/Game/pack'}]}

    def test_incomplete_or_other_title_rejected(self):
        for job in ({'title_id':self.plan['title_id'],'state':'running'}, {'title_id':'OTHER','state':'done'}):
            self.status['job'] = job
            with self.assertRaises(ValueError): selection(self.status, self.plan)

    def test_private_path_rejected(self):
        self.status['library'][0]['game'] = '/data/user/0/private'
        with self.assertRaises(ValueError): selection(self.status, self.plan)

    def test_hash_mismatch_rejected(self):
        d = Mock(); d.run.side_effect = ['0'*64+'  /sdcard/Dump/a\n', '']
        target = self.root/'Dump'; target.mkdir(); (target/'a').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'SHA-256'): pull_verified(d, '/sdcard/Dump', target, lambda x:None)

    def test_complete_export_has_guide_and_manifest(self):
        dump=self.root/'phone-dump'; dump.mkdir(); (dump/'game').write_bytes(b'game')
        pack=self.root/'phone-pack'; pack.mkdir()
        (pack/'pack.tsv').write_text('title_id\t010057D006492000\nversion\t327680\nshaders\tshaders/lib\n')
        (pack/'shaders').mkdir(); (pack/'shaders/lib').write_bytes(b'shader')
        d=Mock(); d.ctl.return_value=self.status
        def run(args, **kwargs):
            if args[:3] == ['shell','pm','path']: return 'package:/data/app/peanuts/base.apk\n'
            if args[0] == 'shell':
                source = dump if '/Dump' in args[1] else pack
                remote = '/sdcard/Game/Dump' if source == dump else '/sdcard/Game/pack'
                return ''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+remote+'/'+p.relative_to(source).as_posix()+'\n' for p in source.rglob('*') if p.is_file())
            if args[1].endswith('.apk'): Path(args[2]).write_bytes(b'apk')
            else: shutil.copytree(dump if args[1].endswith('Dump') else pack, args[2])
            return ''
        d.run.side_effect=run
        result=export_game(d,self.plan,self.root/'out',lambda x:None)
        dest=Path(result['output'])
        self.assertTrue((dest/'README-TH.txt').is_file())
        self.assertTrue((dest/'SHA256SUMS.txt').is_file())
        self.assertFalse(dest.name.endswith('.partial'))
        self.assertEqual(result['status'],'export_complete')
