import importlib.util,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ffrs_hybrid_build as hybrid

class IPSValidation(unittest.TestCase):
 def record(self,offset,data):return b'IPS32'+struct.pack('>IH',offset,len(data))+data+b'EEOF'
 def test_header_shift_is_removed(self):
  self.assertEqual(hybrid.ips_records(self.record(0x110,b'1234'),0x100),[(0x10,b'1234')])
 def test_writes_outside_text_rejected(self):
  with self.assertRaises(AssertionError):hybrid.ips_records(self.record(0x200,b'1234'),0x100)
 def test_unaligned_instruction_rejected(self):
  with self.assertRaises(AssertionError):hybrid.ips_records(self.record(0x111,b'1234'),0x100)
 def test_overlapping_records_rejected(self):
  r=struct.pack('>IH',0x110,4)+b'1234'
  with self.assertRaises(AssertionError):hybrid.ips_records(b'IPS32'+r+r+b'EEOF',0x100)
 def test_trailing_payload_rejected(self):
  with self.assertRaises(AssertionError):hybrid.ips_records(self.record(0x110,b'1234')+b'EEOF',0x100)

if __name__=='__main__':unittest.main()
