import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from studio import core, delivery
from test_core import PROFILE, ipa_bytes, romfs_bytes


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
        self.source=self.root/'prepared'; docs=self.source/'Documents'; (docs/'aoc').mkdir(parents=True)
        image=docs/'RomFS.img'; image.write_bytes(romfs_bytes())
        dlc=docs/'aoc/12.img'; dlc.write_bytes(romfs_bytes(b'dlc'))
        self.identity=core.image_identity(image)
        self.prepared=dict(complete=True,title_id=PROFILE.id,version=PROFILE.version,package=PROFILE.package,
            build_id=PROFILE.build_id,output=str(self.source),romfs=dict(identity=self.identity,sha256=core.sha_file(image)),
            dlc=[dict(file='12.img',sha256=core.sha_file(dlc))])
        self.old=self.root/'old-run'; self.old.mkdir()
        with zipfile.ZipFile(io.BytesIO(ipa_bytes())) as src, zipfile.ZipFile(self.old/PROFILE.filename,'w') as dst:
            for info in src.infolist():
                data=src.read(info)
                if info.filename.endswith('/romfs.id'):
                    data=(f'DMROMFSID1 title={PROFILE.id} version={PROFILE.version} build=v{PROFILE.package} '
                          f'size={self.identity["size"]} index={self.identity["index"]}\n').encode()
                dst.writestr(info,data)
        report=core.validate_ipa(self.old/PROFILE.filename,PROFILE,core.Context(),expected_romfs=self.identity)
        report['release']='https://github.com/fixture/private/releases/tag/mhr-123-1'
        (self.old/'verification.json').write_text(json.dumps(report))
        self.out=delivery.destination(self.root/'output',PROFILE,123)

    def tearDown(self):
        self.temp.cleanup()

    def deliver(self,prepared=None):
        return delivery.deliver('fixture/code','fixture/private',PROFILE,123,self.out,
                                [self.prepared] if prepared is None else prepared,[self.old],core.Context())

    def test_bundle_copies_verified_data_and_reopens_without_original_prepared_report(self):
        with patch.object(core,'download_run') as download:
            result=self.deliver(); download.assert_not_called()
        self.assertTrue(result['bundle_ready'])
        for relative in ('Documents/RomFS.img','Documents/aoc/12.img'):
            self.assertEqual((self.out/relative).read_bytes(),(self.source/relative).read_bytes())
        manifest=json.loads((self.out/'package-manifest.json').read_text())
        self.assertEqual(manifest['status'],'complete'); self.assertEqual(manifest['dlc_count'],1)
        self.assertEqual(manifest['run_id'],123)
        self.assertEqual(len((self.out/'SHA256SUMS.txt').read_text().splitlines()),3)
        self.assertTrue(self.deliver(prepared=[])['bundle_ready'])

    def test_wrong_game_or_image_is_never_marked_matched(self):
        wrong=dict(self.prepared,title_id='0100000000000000')
        result=self.deliver(prepared=[wrong])
        self.assertFalse(result['bundle_ready'])
        self.assertEqual(json.loads((self.out/'package-manifest.json').read_text())['status'],'data_missing')
        self.assertFalse((self.out/'Documents').exists())

    def test_corrupt_source_is_rejected_and_staging_cleaned(self):
        with (self.source/'Documents/RomFS.img').open('r+b') as stream:
            stream.seek(32); stream.write(b'changed')
        with self.assertRaises(ValueError):
            self.deliver()
        self.assertFalse((self.out/'Documents').exists())
        self.assertFalse(list(self.out.glob('.Documents-stage-*')))

    def test_extra_dlc_is_not_deleted_or_silently_included(self):
        self.deliver(); foreign=self.out/'Documents/aoc/99.img'; foreign.write_bytes(b'keep')
        with self.assertRaises(ValueError):
            self.deliver()
        self.assertEqual(foreign.read_bytes(),b'keep')

    def test_different_runs_use_separate_sets(self):
        self.deliver()
        other=delivery.destination(self.root/'output',PROFILE,124)
        self.assertNotEqual(other,self.out)
        self.assertEqual(other.parent,self.out)

    def test_ipa_from_another_run_is_not_reused(self):
        file=self.old/'verification.json'; data=json.loads(file.read_text())
        data['release']='https://github.com/fixture/private/releases/tag/mhr-999-1'; file.write_text(json.dumps(data))
        with patch.object(core,'download_run',side_effect=RuntimeError('expected fresh fetch')) as download:
            with self.assertRaisesRegex(RuntimeError,'expected fresh fetch'):
                self.deliver()
            download.assert_called_once()
