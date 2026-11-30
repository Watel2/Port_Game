"""Bounded local checks of MHR hook words and the actual portable callback code."""
import ast,struct,subprocess
from pathlib import Path
repo=Path(__file__).resolve().parents[2];work=repo/'Game/MONSTER HUNTER RISE/0100B04011742000-work'
tree=ast.parse((repo/'.github/scripts/build_thin_ipa.py').read_text(encoding='utf-8'))
gates=next(ast.literal_eval(a.value) for a in tree.body if isinstance(a,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='MHR_MONEY_GATES' for t in a.targets))
with (work/'main.bin').open('rb') as stream:
 for address,gate,word,_ in gates:
  stream.seek(address);value=struct.unpack('<I',stream.read(4))[0]
  assert f'{value:08x}'==word
  assert value&0xffc00000==0xb9400000 and (value>>10&4095)*4==0x18
  assert (value>>5&31)==(8 if gate==27 else 9)
source=(repo/'Source/MonsterHunterMoneyMenu.m').read_text(encoding='utf-8')
block=source[source.index('enum { ZennyMax'):source.index('__attribute__((constructor))')]
unit=work/'money-callback-check.c';binary=work/'money-callback-check.exe'
test=r'''
int main(void) {
 uint64_t regs[32]={0}; uint32_t wallet[16]={0}; wallet[6]=500;
 atomic_store(&pendingZenny,99999999); readMenuWallet(regs,0);
 assert(atomic_load(&pendingZenny)==99999999);
 regs[8]=(uintptr_t)wallet; readMenuWallet(regs,0);
 assert(wallet[6]==99999999 && atomic_load(&pendingZenny)==UINT32_MAX);
 wallet[6]=450; readMenuWallet(regs,0); assert(wallet[6]==450);
 atomic_store(&pendingZenny,0); regs[9]=(uintptr_t)wallet; readShopWallet(regs,0);
 assert(wallet[6]==0 && atomic_load(&pendingZenny)==UINT32_MAX);
 puts("MHR hook signatures and one-shot/null/zero wallet callback checks passed.");
}
'''
unit.write_text('#include <stdint.h>\n#include <stdatomic.h>\n#include <stdio.h>\n#include <assert.h>\n'+block+test,encoding='utf-8')
subprocess.run(['gcc','-std=c11','-O2',str(unit),'-o',str(binary)],check=True)
subprocess.run([str(binary)],check=True)
