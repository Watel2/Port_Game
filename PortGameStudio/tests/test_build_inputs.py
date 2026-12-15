import hashlib
import io
import json
import tarfile
import tempfile
import unittest
import importlib.util
from pathlib import Path
from unittest.mock import patch

from studio import build_inputs, core
from test_core import romfs_bytes


class AutomaticInputsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.out = Path(self.temp.name)
        (self.out/'Documents').mkdir()
        image = self.out/'Documents/RomFS.img'
        image.write_bytes(romfs_bytes())
        exe = self.out/'extract/ExeFS'
        exe.mkdir(parents=True)
        (exe/'main').write_bytes(b'owned-main')
        (exe/'main.npdm').write_bytes(b'owned-npdm')
        (exe/'prod.keys').write_bytes(b'never-upload-this')
        (self.out/'extract/control.nacp').write_bytes(b'control')
        (self.out/'extract/icon.jpg').write_bytes(b'icon')
        self.report = dict(complete=True, output=str(self.out),title_id='010093C01F256000',version='1.0.1',package=65536,
            build_id='cabb3b5447c2f79f07f3df24ad398cd8',romfs=dict(identity=core.image_identity(image),sha256=core.sha_file(image)))

    def tearDown(self):
        self.temp.cleanup()

    def test_parts_reconstruct_whitelisted_inputs_and_resume(self):
        folder, manifest = build_inputs.package_inputs(self.report, core.Context(), part_size=1024)
        archive = b''.join((folder/r['name']).read_bytes() for r in manifest['parts'])
        for r in manifest['parts']:
            self.assertEqual(hashlib.sha256((folder/r['name']).read_bytes()).hexdigest(),r['sha256'])
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            self.assertEqual(set(tar.getnames()),{r['name'] for r in manifest['files']})
            self.assertFalse(any('keys' in n for n in tar.getnames()))
        self.assertEqual(build_inputs.package_inputs(self.report, core.Context(),part_size=1024)[1],manifest)

    def test_changed_romfs_blocks_upload_packaging(self):
        with (self.out/'Documents/RomFS.img').open('r+b') as stream:
            stream.seek(32); stream.write(b'changed')
        with self.assertRaises(ValueError):
            build_inputs.package_inputs(self.report,core.Context())

    def test_invalid_cached_manifest_is_rebuilt_without_following_paths(self):
        folder, manifest=build_inputs.package_inputs(self.report,core.Context(),part_size=1024)
        bad=json.loads(json.dumps(manifest)); bad['parts'][0]['name']='../../prod.keys'
        (folder/'build-manifest.json').write_text(json.dumps(bad))
        _, repaired=build_inputs.package_inputs(self.report,core.Context(),part_size=1024)
        self.assertEqual(repaired,manifest)

    def test_runner_rejects_manifest_paths_and_part_sequences(self):
        _, manifest = build_inputs.package_inputs(self.report,core.Context(),part_size=1024)
        script=Path(__file__).resolve().parents[2]/'.github/scripts/studio_game_build.py'
        if not script.is_file():
            script=Path(__file__).resolve().parents[1]/'WorkflowScripts/studio_game_build.py'
        spec=importlib.util.spec_from_file_location('studio_game_build_test',script)
        module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        module.validate_manifest(manifest)
        bad=json.loads(json.dumps(manifest)); bad['files'][0]['name']='extract/v65536/../../prod.keys'
        with self.assertRaises(AssertionError):
            module.validate_manifest(bad)
        bad=json.loads(json.dumps(manifest)); bad['parts'][0]['name']='input.part.999'
        with self.assertRaises(AssertionError):
            module.validate_manifest(bad)

    def test_upload_creates_dynamic_profile_only_after_publication(self):
        folder, manifest = build_inputs.package_inputs(self.report,core.Context(),part_size=1024)
        calls=[]
        def command(args, *extra, **kwargs):
            calls.append(args)
            return json.dumps(dict(assets=[],isDraft=True)) if 'view' in args else ''
        with patch.object(core,'github_status',return_value={}), patch.object(core,'gh_json',return_value={'state':'active'}), patch.object(core,'gh_path',return_value='gh'), patch.object(core,'command',side_effect=command):
            profile=build_inputs.upload_inputs('owner/code','owner/private',folder,manifest,'Gundam',core.Context())
        self.assertEqual(profile['workflow'],'build-studio-game.yml')
        self.assertEqual(profile['inputs']['input_repo'],'owner/private')
        self.assertEqual(profile['build_id'],self.report['build_id'])
        self.assertTrue(any('--draft=false' in c for c in calls))
        with patch.object(core,'github_status',side_effect=ValueError('Public storage')), patch.object(core,'command') as upload:
            with self.assertRaises(ValueError):
                build_inputs.upload_inputs('owner/code','owner/public',folder,manifest,'Gundam',core.Context())
            upload.assert_not_called()


if __name__=='__main__':
    unittest.main()
