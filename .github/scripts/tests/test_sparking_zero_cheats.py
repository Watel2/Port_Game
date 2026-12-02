import shutil
import subprocess
import tempfile
import unittest
import hashlib
import json
import plistlib
import sys
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

class SparkingCallbacks(unittest.TestCase):
    def test_shader_reuse_checks_identity_and_preserves_library_paths(self):
        sys.path.insert(0,str(ROOT/'.github/scripts'))
        import sparking_zero_build as build
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp); fixture=base/'fixture.ipa'
            prefix='Payload/DmIOS.app/'
            with ZipFile(fixture,'w') as z:
                z.writestr(prefix+'Info.plist',plistlib.dumps(dict(CFBundleIdentifier='org.nxnative.'+build.TITLE.lower(),CFBundleShortVersionString=build.VERSION)))
                z.writestr(prefix+'dm/main.obs.tsv','# BUILD_ID\t'+build.BUILD+'\n')
                z.writestr(prefix+'romfs.id','identity\n')
                for name in ('c1_full.tsv','cb_extent.tsv'):z.writestr(prefix+'dm/'+name,'table\n')
                for i in range(1001):z.writestr(prefix+f'msl/b-chain/{i}_b.metallib',str(i))
            sha=hashlib.sha256(fixture.read_bytes()).hexdigest()
            filename=f'DragonBallSparkingZero-{build.VERSION}-cheats-unsigned.ipa'
            def download(args,**kwargs):
                dest=Path(args[args.index('-D')+1])
                shutil.copyfile(fixture,dest/filename)
                (dest/'SHA256SUMS.txt').write_text(sha+'  '+filename+'\n')
                (dest/'verification.json').write_text(json.dumps(dict(sha256=sha,build_id=build.BUILD,build_mode='cheats',version=build.VERSION)))
            up=SimpleNamespace(romfs_image=SimpleNamespace(identity=lambda *a:'identity'))
            work=base/'work';work.mkdir();profile=base/'profile';profile.mkdir()
            with patch.dict(sys.modules,{'build_ipa_from_nsp':up}), patch.object(build.subprocess,'check_output',return_value=b'{"private":true}'),patch.object(build.subprocess,'run',side_effect=download):
                build.reuse_shaders(base,work,'studio-1-1','owner/private',dict(package=327680))
                destination=up.build_shaders(None,None,None,None,None,None,SimpleNamespace(dir=profile))
                self.assertEqual((destination/'b-chain/1000_b.metallib').read_text(),'1000')
                self.assertEqual((profile/'c1_full.tsv').read_text(),'table\n')
                self.assertFalse((work/'shader-reuse-download'/filename).exists())
                wrong=base/'wrong-work';wrong.mkdir()
                up.romfs_image.identity=lambda *a:'different-data-identity'
                build.reuse_shaders(base,wrong,'studio-1-1','owner/private',dict(package=327680))
                with self.assertRaises(AssertionError):
                    up.build_shaders(None,None,None,None,None,None,SimpleNamespace(dir=profile))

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
    sz_progress(r,SZ_FLAG(SZ_MASTERY),22,1); assert(r[9]==3); /* unrelated four-step task */
    meta[0xb4]=0x45; /* ESSMissionType::CharaProficiencyRank */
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
