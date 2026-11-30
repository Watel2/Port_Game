import sys,json,struct,bisect
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
repo=Path(__file__).resolve().parents[2];work=repo/'Game/MONSTER HUNTER RISE/0100B04011742000-work'
sys.path.insert(0,str(repo/'Workspace/nxnative/dm/tools'));import nso,nso_code
m=nso.read(work/'extract/ExeFS/main');b=m.image;cs=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN)
rs=nso_code.fde_ranges(b);starts=[a for a,z in rs];out=[]
for p,(w,) in enumerate(struct.iter_unpack('<I',bytes(b[:m.text_end]))):
 pc=p*4
 if w&0x9f000000!=0x90000000:continue
 imm=((w>>5&0x7ffff)<<2)|(w>>29&3)
 if imm&0x100000:imm-=0x200000
 if (pc&~4095)+(imm<<12)!=0x12a6d000:continue
 reg=w&31
 for q in range(pc+4,pc+44,4):
  n=struct.unpack_from('<I',b,q)[0]
  if n&0xffc00000==0xf9400000 and n>>5&31==reg and (n>>10&4095)*8==0x7c0:
   i=bisect.bisect_right(starts,pc)-1;fn=rs[i] if i>=0 and pc<rs[i][1] else None
   out.append(dict(pc=hex(pc),load=hex(q),function=[hex(x) for x in fn] if fn else None,assembly='\n'.join(f'{x.address:08x} {x.mnemonic} {x.op_str}' for x in cs.disasm(bytes(b[max(0,pc-12):pc+112]),max(0,pc-12)))))
(work/'money-candidates.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
print('Global pointer references:',len(out),'saved to',work/'money-candidates.json')
wallet=[x for x in out if '#0x58]' in x['assembly'] and '#0x18]' in x['assembly']]
print('Wallet-chain candidates:',len(wallet))
for x in wallet[:3]:print(json.dumps(x))
