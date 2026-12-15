import unittest
from unittest.mock import patch
from studio import wsm,core
from studio.wsm_probe import summarize

class ProbeTests(unittest.TestCase):
 def test_false_reason_text_never_causes_block(self):
  result=summarize(dict(graphics=['nvn',''],oodle_packs=[False,'Oodle'],ue_legacy=[False,'Mac']),{})
  self.assertEqual(result['status'],'no_known_blocker');self.assertFalse(result['guarantee'])
 def test_inline_unreal_requires_native_host(self):
  result=summarize(dict(graphics=['nvn',''],ue_legacy=[True,'inline shader archives']),{})
  self.assertEqual(result['status'],'requires_apple_silicon')
 def test_dlc_decoder_detected(self):
  result=summarize(dict(graphics=['nvn','']),dict(oodle_packs=[True,'DLC Oodle']))
  self.assertIn('dlc.oodle_packs',result['blockers'])
 def test_gl_path_not_blocked_by_unused_nvn_archives(self):
  result=summarize(dict(graphics=['gl',''],ue_legacy=[True,'unused']),{})
  self.assertEqual(result['status'],'no_known_blocker')
 def test_shared_archives_not_automatically_oodle(self):
  result=summarize(dict(graphics=['nvn',''],ue_decode=[True,'LZ4 or Oodle']),{})
  self.assertEqual(result['status'],'unknown')
 def test_runtime_capture_requires_native_host(self):
  result=summarize(dict(graphics=['vulkan',''],vk_capture=[True,'runtime capture']),{})
  self.assertEqual(result['status'],'requires_apple_silicon')
 def test_unknown_stops_before_wsm_connection(self):
  with patch('studio.wsm_check.analyze',return_value={'status':'unknown','error':'encrypted archive not inspected'}),patch('studio.wsm.load_backend') as load:
   with self.assertRaises(RuntimeError):wsm.build(None,{},'Unknown',core.Context())
   load.assert_not_called()


 def test_iostore_shader_libraries_require_current_native_host(self):
  result=summarize(dict(graphics=['nvn',''],ue_decode=[True,'shared']),{},dict(shader_library_count=2))
  self.assertEqual(result['status'],'requires_apple_silicon')
  self.assertIn('ue_iostore_shader_libraries',result['blockers'])
 def test_content_only_iostore_does_not_prove_oodle_requirement(self):
  result=summarize(dict(graphics=['nvn',''],ue_decode=[True,'shared']),{},dict(shader_library_count=0))
  self.assertEqual(result['status'],'unknown')
