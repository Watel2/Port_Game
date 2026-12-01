import io
import json
import unittest
from zipfile import ZipFile

from verify_shader_inventory import verify_shader_inventory


class ShaderInventoryTests(unittest.TestCase):
    def bundle(self, folded):
        memory = io.BytesIO()
        prefix = 'Payload/DmIOS.app/msl/b-test/'
        with ZipFile(memory, 'w') as z:
            z.writestr(prefix + '0000000000000001_b.metallib', b'MTLB')
            z.writestr(prefix + '0000000000000001_b.json', '{}')
            if folded is not None:
                z.writestr(prefix + '0000000000000002_b.json', json.dumps(folded))
        return ZipFile(memory)

    def test_supported_fold_is_coverage_not_missing_library(self):
        meta = dict(stage='gs', key='0000000000000002_b', dm_ctl='0000000000000002', gs_slice=dict(loc=1, comp='x'))
        with self.bundle(meta) as z:
            report = verify_shader_inventory(z, {'0000000000000001', '0000000000000002'})
        self.assertEqual(report['libraries'], 1)
        self.assertEqual(report['folded_geometry'], ['0000000000000002'])

    def test_missing_or_invalid_outputs_still_fail(self):
        for meta in (None, {}, dict(stage='ps', gs_slice=dict(loc=1, comp='x')),
                     dict(stage='gs', key='0000000000000002_b', dm_ctl='0000000000000002', gs_slice=dict(loc=1, comp='bad'))):
            with self.subTest(meta=meta), self.bundle(meta) as z:
                with self.assertRaises(ValueError):
                    verify_shader_inventory(z, {'0000000000000001', '0000000000000002'})


if __name__ == '__main__':
    unittest.main()
