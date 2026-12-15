import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from metadata_inspect import read_versions


class MetadataTests(unittest.TestCase):
    def test_merged_xci_uses_patch_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); source = folder / 'part0000.xci'; source.write_bytes(b'original')
            output = 'package 0 part0000.xci\ncontent Application 010093c01f256000 0\ncontent Patch 010093c01f256800 65536\n'
            with patch('metadata_inspect.subprocess.run', return_value=subprocess.CompletedProcess([], 0, output, '')):
                result = read_versions(folder, 'prod.keys', 'dotnet', 'reader.dll')
            self.assertEqual(result[source.name]['version'], 65536)
            self.assertEqual(source.read_bytes(), b'original')
            self.assertEqual(json.loads((folder / 'studio-cnmt.json').read_text())[source.name]['version'], 65536)

    def test_bad_reader_does_not_invent_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); (folder / 'part0000.xci').write_bytes(b'x')
            with patch('metadata_inspect.subprocess.run', return_value=subprocess.CompletedProcess([], 3, '', 'damaged content')):
                with self.assertRaisesRegex(RuntimeError, 'damaged content'):
                    read_versions(folder, 'keys', 'dotnet', 'reader.dll')
            self.assertFalse((folder / 'studio-cnmt.json').exists())
