import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

class SparkingCallbacks(unittest.TestCase):
    def test_actual_callback_code(self):
        code = r'''
#include "SparkingZeroCheatCore.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    uint64_t r[32]={0}, saved[32];
    uint8_t actor[0x2b00]={0}, before[sizeof(actor)];
    r[20]=(uintptr_t)actor; memcpy(before,actor,sizeof(actor));
    sz_battle(r,0); assert(!memcmp(actor,before,sizeof(actor)));
    sz_battle(r,SZ_FLAG(SZ_HP));
    float n; memcpy(&n,actor+0x29e4,4); assert(n==80000.f);
    assert(!memcmp(actor+0x29e8,before+0x29e8,0x2b00-0x29e8));
    sz_battle(r,SZ_FLAG(SZ_KI)|SZ_FLAG(SZ_TRANSFORM)|SZ_FLAG(SZ_SKILL));
    memcpy(&n,actor+0x29e8,4); assert(n==50000.f);
    memcpy(&n,actor+0x2a00,4); assert(n==50000.f);
    int32_t skill; memcpy(&skill,actor+0x2a18,4); assert(skill==4);
    r[8]=17; sz_wallet(r,0); assert(r[8]==17);
    sz_wallet(r,SZ_FLAG(SZ_ZENI)); assert(r[8]==17);
    r[0]=(uintptr_t)actor; sz_wallet(r,SZ_FLAG(SZ_ZENI)); assert(r[8]==99999999);
    uint8_t task[64], meta[0x100]={0}, container[32]={0};
    memset(task,0xa5,sizeof(task));
    uint64_t p=(uintptr_t)meta; memcpy(container+8,&p,8);
    int32_t cap=50,current=3; memcpy(meta+0xb8,&cap,4); memcpy(task+4,&current,4);
    r[8]=(uintptr_t)task; r[24]=(uintptr_t)container; r[9]=4;
    memcpy(saved,r,sizeof(r)); sz_progress(r,0,24,0); assert(!memcmp(r,saved,sizeof(r)));
    sz_progress(r,SZ_FLAG(SZ_ORDERS),24,0); assert(r[9]==50);
    assert(task[0xa]==0xa5 && task[0xd]==0xa5); /* no adjacent flag overwrite */
    memcpy(&current,task+4,4); assert(current==3); /* original STR performs save */
    r[9]=4; cap=0; memcpy(meta+0xb8,&cap,4);
    sz_progress(r,SZ_FLAG(SZ_ORDERS),24,0); assert(r[9]==4);
    cap=50; memcpy(meta+0xb8,&cap,4); r[22]=(uintptr_t)container;
    sz_progress(r,SZ_FLAG(SZ_MASTERY),22,1); assert(r[9]==4);
    cap=4; memcpy(meta+0xb8,&cap,4); r[9]=3;
    sz_progress(r,SZ_FLAG(SZ_MASTERY),22,1); assert(r[9]==4);
    current=100; memcpy(task+4,&current,4); r[9]=100;
    sz_progress(r,SZ_FLAG(SZ_MASTERY),22,1); assert(r[9]==100); /* do not reduce */
    memset(r,0,sizeof(r)); sz_battle(r,127); sz_wallet(r,127); sz_progress(r,127,24,0);
    uint8_t save[0x2c0]={0}, entries[5*20], original[sizeof(entries)];
    memset(entries,0xff,sizeof(entries));
    p=(uintptr_t)entries; memcpy(save+0x260,&p,8);
    int32_t slots=5,capacity=5,bits=5,bitCapacity=128,freeSlots=2;
    uint32_t allocation=0x15;
    memcpy(save+0x268,&slots,4);memcpy(save+0x26c,&capacity,4);
    memcpy(save+0x270,&allocation,4);memcpy(save+0x288,&bits,4);
    memcpy(save+0x28c,&bitCapacity,4);memcpy(save+0x294,&freeSlots,4);
    for(int i=0;i<5;i+=2){uint64_t name=i+1;memcpy(entries+i*20,&name,8);entries[i*20+8]=i==2?2:0;entries[i*20+9]=0;entries[i*20+10]=i==4?1:0;}
    memcpy(original,entries,sizeof(entries));
    entries[4*20+8]=9;
    assert(sz_unlock_characters((uintptr_t)save)==-1);
    assert(entries[8]==0); /* reject malformed tail before writing first slot */
    entries[4*20+8]=3;
    assert(sz_unlock_characters((uintptr_t)save)==2);
    assert(entries[8]==1 && entries[9]==1 && entries[10]==0);
    assert(entries[4*20+8]==1 && entries[4*20+9]==1 && entries[4*20+10]==1);
    assert(entries[2*20+8]==2 && entries[2*20+9]==0); /* preserve existing unlocked */
    assert(!memcmp(entries+20,original+20,20)); /* deleted slot untouched */
    assert(!memcmp(entries+60,original+60,20));
    assert(sz_unlock_characters((uintptr_t)save)==0); /* idempotent */
    slots=8193;memcpy(save+0x268,&slots,4);assert(sz_unlock_characters((uintptr_t)save)==-1);
    assert(sz_unlock_characters(0)==-1);
    puts("Sparking ZERO callback guards, toggles and field boundaries passed");
}
'''
        compiler = shutil.which('gcc') or shutil.which('clang')
        self.assertIsNotNone(compiler, 'A C compiler is required')
        with tempfile.TemporaryDirectory() as temp:
            unit=Path(temp)/'callbacks.c'; unit.write_text(code)
            binary=Path(temp)/'callbacks.exe'
            subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-O2',
                '-I',str(ROOT/'Source'),str(unit),'-o',str(binary)],check=True)
            subprocess.run([str(binary)],check=True)

if __name__ == '__main__': unittest.main()
