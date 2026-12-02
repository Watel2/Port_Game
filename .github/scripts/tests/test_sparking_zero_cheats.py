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
