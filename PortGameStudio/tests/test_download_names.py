import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from studio import core
from studio.profiles import PROFILES, download_filename
from test_core import ipa_bytes, PROFILE


class DownloadNameTests(unittest.TestCase):
    def test_all_profiles_and_unicode_names_are_safe(self):
        for p in PROFILES:
            name=download_filename(p)
            self.assertTrue(name.endswith('-'+p.version+'-unsigned.ipa'))
            self.assertFalse(any(c in name for c in '<>:"/\\|?*'))
        g=replace(PROFILE,name='MOBILE SUIT GUNDAM',version='1.0.1')
        self.assertEqual(download_filename(g),'MobileSuitGundam-1.0.1-unsigned.ipa')
        thai=replace(g,name='เกมภาษาไทย ทดสอบ')
        self.assertEqual(download_filename(thai),'เกมภาษาไทยทดสอบ-1.0.1-unsigned.ipa')
        self.assertLess(len(download_filename(replace(g,name='長'*1000)).encode('utf-16-le')),400)

    def test_release_keeps_remote_lookup_and_renames_only_verified_local_file(self):
        p=replace(PROFILE,name='MOBILE SUIT GUNDAM',filename='Studio-fixture-unsigned.ipa')
        data=ipa_bytes(); checksum=hashlib.sha256(data).hexdigest()
        release=dict(html_url='https://github.com/fixture/private/releases/tag/tag',assets=[
            dict(id=1,name=p.filename,size=len(data)),dict(id=2,name='SHA256SUMS.txt',size=200)])
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            with patch.object(core,'gh_json',side_effect=lambda endpoint,ctx:release if '/releases/' in endpoint else {'private':True}), \
                 patch.object(core,'gh_path',return_value='fake'), \
                 patch.object(core.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=b'fixture-token')), \
                 patch.object(core,'read_small_asset',return_value=f'{checksum}  {p.filename}\n'.encode()), \
                 patch.object(core,'private_location',return_value=('',data)):
                report=core.download_release('fixture/private','tag',p,dest,core.Context())
            new=dest/download_filename(p)
            self.assertEqual(new.read_bytes(),data)
            self.assertFalse((dest/p.filename).exists())
            self.assertEqual(report['source_filename'],p.filename)
            self.assertEqual(report['file'],new.name)
            self.assertEqual(json.loads((dest/'verification.json').read_text())['ipa'],str(new))
            self.assertEqual((dest/'SHA256SUMS.txt').read_text(),f'{checksum}  {new.name}\n')

    def test_artifact_delivery_uses_same_name_policy(self):
        p=replace(PROFILE,name='MOBILE SUIT GUNDAM',filename='Studio-fixture-unsigned.ipa',release_prefix='')
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            def download(args,ctx,**kwargs):
                folder=Path(args[args.index('--dir')+1]); folder.mkdir()
                (folder/p.filename).write_bytes(ipa_bytes())
            with patch.object(core,'run_status',return_value=dict(status='completed',conclusion='success',workflow_path=p.workflow,url='https://github.com/fixture/run')), \
                 patch.object(core,'gh_json',return_value={'artifacts':[{'expired':False}]}), \
                 patch.object(core,'gh_path',return_value='fake'),patch.object(core,'command',side_effect=download):
                report=core.download_run('fixture/code','fixture/private',p,123,dest,core.Context())
            self.assertEqual(Path(report['ipa']).name,download_filename(p))
            self.assertEqual(report['file'],download_filename(p))

    def test_existing_download_renames_without_changing_bytes_and_rejects_collision(self):
        p=replace(PROFILE,name='MOBILE SUIT GUNDAM',filename='Studio-fixture-unsigned.ipa')
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp); old=dest/p.filename; data=ipa_bytes(); old.write_bytes(data)
            (dest/'verification.json').write_text(json.dumps(dict(sha256=hashlib.sha256(data).hexdigest())))
            collision=dest/download_filename(p); collision.write_bytes(b'keep-existing')
            with self.assertRaises(ValueError):
                core.rename_existing_download(old,p,core.Context())
            self.assertEqual(collision.read_bytes(),b'keep-existing')
            self.assertEqual(old.read_bytes(),data)
            collision.unlink()
            result=core.rename_existing_download(old,p,core.Context())
            self.assertEqual(Path(result['ipa']).read_bytes(),data)
            self.assertFalse(old.exists())

    def test_case_only_rename_updates_windows_directory_entry(self):
        p=replace(PROFILE,name='MOBILE SUIT GUNDAM',filename='MOBILESUITGUNDAM-16.0.2-unsigned.ipa')
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp); old=dest/p.filename; data=ipa_bytes(); old.write_bytes(data)
            (dest/'verification.json').write_text(json.dumps(dict(sha256=hashlib.sha256(data).hexdigest())))
            core.rename_existing_download(old,p,core.Context())
            self.assertIn(download_filename(p),[f.name for f in dest.iterdir()])


if __name__=='__main__':
    unittest.main()
