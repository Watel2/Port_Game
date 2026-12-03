import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
class DemonCallbacks(unittest.TestCase):
 def test_actual_callbacks_and_saved_float_frame(self):
  code=r'''
#include "DemonSlayerCheatCore.h"
#include <assert.h>
#include <stdio.h>
static void put32(uint8_t *p,int at,uint32_t v){memcpy(p+at,&v,4);}
static void putf(uint8_t *p,int at,float v){memcpy(p+at,&v,4);}
int main(void){
 uint64_t r[100]={0};uint8_t actor[0x400]={0};r[24]=(uintptr_t)actor;r[19]=(uintptr_t)actor;
 DSCharacterUnlockState unlock={0};DSCharacterInventory shadow={0};uint64_t characterKey=0x12345678;
 uint8_t typedMap[0x50]={0},typedElements[3*24]={0},charRow[0x18]={0},deletedRow[0x18]={0};
 uint64_t tableData=(uintptr_t)typedElements,rowPointer=(uintptr_t)charRow,deletedPointer=(uintptr_t)deletedRow;
 memcpy(typedMap,&tableData,8);put32(typedMap,8,3);put32(typedMap,12,3);put32(typedMap,0x10,5);
 put32(typedMap,0x28,3);put32(typedMap,0x2c,128);put32(typedMap,0x34,1);
 charRow[8]=1;memcpy(charRow+12,&characterKey,8);deletedRow[8]=2;uint64_t deletedKey=987;memcpy(deletedRow+12,&deletedKey,8);
 memcpy(typedElements+8,&rowPointer,8);memcpy(typedElements+24+8,&deletedPointer,8);memcpy(typedElements+48+8,&rowPointer,8);
 ds_character_rows(&unlock,(uintptr_t)typedMap);assert(atomic_load(&unlock.keyCount)==1);
 ds_character_rows(&unlock,(uintptr_t)typedMap);assert(atomic_load(&unlock.keyCount)==1);
 r[0]=123;r[1]=(uintptr_t)&characterKey;r[2]=456;
 assert(!ds_character_quantity(r,0,&unlock,&shadow)&&r[0]==123&&r[2]==456);
 assert(ds_character_quantity(r,DS_FLAG(DS_UNLOCK_CHARACTERS),&unlock,&shadow));
 assert(r[0]==(uintptr_t)&shadow.handle&&r[1]==(uintptr_t)&characterKey&&r[2]==456);
 assert(shadow.handle==(uintptr_t)shadow.map&&ds_u32((uintptr_t)shadow.map+8)==1);
 uint64_t syntheticKey;memcpy(&syntheticKey,shadow.row,8);assert(syntheticKey==characterKey);
 uint16_t syntheticQuantity;memcpy(&syntheticQuantity,shadow.row+0x10,2);assert(syntheticQuantity==1);
 assert(ds_u32((uintptr_t)shadow.map+0x38)==0&&ds_u32((uintptr_t)shadow.map+0x48)==1);
 r[0]=123;r[1]=(uintptr_t)&deletedKey;assert(!ds_character_quantity(r,DS_FLAG(DS_UNLOCK_CHARACTERS),&unlock,&shadow)&&r[0]==123);
 put32(typedMap,0x28,4);ds_character_rows(&unlock,(uintptr_t)typedMap);assert(atomic_load(&unlock.keyCount)==1);
 put32(actor,0x20,7);putf(actor,0x58,20);putf(actor,0x5c,100);
 ds_health(r,0,7);assert(ds_float((uintptr_t)actor+0x58)==20);
 ds_health(r,DS_FLAG(DS_HP),UINT32_MAX);assert(ds_float((uintptr_t)actor+0x58)==20);
 ds_health(r,DS_FLAG(DS_HP),7);assert(ds_float((uintptr_t)actor+0x58)==100);
 ds_setfp(r,1,20);ds_setfp(r,9,10);ds_damage(r,DS_FLAG(DS_KILL),7);assert(ds_fp(r,1)==20);
 ds_damage(r,DS_FLAG(DS_HP),7);assert(ds_fp(r,1)==100);
 put32(actor,0x20,8);ds_setfp(r,1,20);ds_damage(r,DS_FLAG(DS_KILL),7);assert(ds_fp(r,1)==0);
 ds_setfp(r,1,20);ds_setfp(r,9,-1);ds_damage(r,DS_FLAG(DS_KILL),7);assert(ds_fp(r,1)==20);
 putf(actor,0xbc,50);ds_setfp(r,8,1);ds_skill(r,DS_FLAG(DS_SKILL),7);assert(ds_fp(r,8)==1);
 put32(actor,0x20,7);ds_skill(r,DS_FLAG(DS_SKILL),7);assert(ds_fp(r,8)==50);
 putf(actor,0x2e8,300);putf(actor,0x2e4,5);ds_setfp(r,8,1);
 assert(!ds_ultimate(r,DS_FLAG(DS_ULTIMATE),0,1));assert(ds_fp(r,8)==1);
 assert(ds_ultimate(r,DS_FLAG(DS_ULTIMATE),1,1));assert(ds_fp(r,8)==300);
 assert(ds_float((uintptr_t)actor+0x2e4)==5); /* original STR performs write */
 assert(ds_ultimate(r,DS_FLAG(DS_ULTIMATE),1,0));assert(ds_float((uintptr_t)actor+0x2e4)==300);
 put32(actor,0x68,1);ds_setfp(r,8,3);assert(!ds_ultimate(r,DS_FLAG(DS_ULTIMATE),1,1));assert(ds_fp(r,8)==3);
 put32(actor,0x68,0);putf(actor,0x2fc,100);putf(actor,0x2f8,10);ds_support(r,DS_FLAG(DS_SUPPORT));assert(ds_float((uintptr_t)actor+0x2f8)==100);
 memset((uint8_t *)r+256,0xa5,512);ds_setfp(r,0,.5f);ds_setfp(r,1,99.f);
 ds_timer(r,0);assert(ds_fp(r,1)==99.f);ds_timer(r,DS_FLAG(DS_TIME));assert(ds_fp(r,1)-ds_fp(r,0)==99.5f);assert(ds_fp(r,0)==.5f);
 for(int i=4;i<16;i++)assert(((uint8_t *)r)[256+16+i]==0xa5); /* upper SIMD lanes preserved */
 uint8_t entry[16]={0};r[8]=(uintptr_t)(entry+4);r[19]=10;ds_points_scale(r,1);assert(r[19]==10);
 ds_points_scale(r,32);assert(r[19]==320);r[19]=INT32_MAX;ds_points_scale(r,32);assert(r[19]==999999);
 r[9]=100;ds_points_gain(r,0);assert(r[9]==100);ds_points_gain(r,DS_FLAG(DS_GAIN_POINTS));assert(r[9]==888888);
 entry[0]=1;r[19]=10;r[9]=100;ds_points_scale(r,32);ds_points_gain(r,DS_FLAG(DS_GAIN_POINTS));assert(r[19]==10&&r[9]==100);
 uint8_t manager[0x200]={0},records[3*16]={0};uint64_t ptr=(uintptr_t)records;memcpy(manager+0x100,&ptr,8);
 put32(manager,0x108,3);put32(manager,0x10c,3);put32(manager,0x110,5);put32(manager,0x128,3);put32(manager,0x12c,128);put32(manager,0x134,1);
 records[0]=1;put32(records,4,111);put32(records,16+4,333);put32(records,32+4,10);
 assert(!ds_points_menu((uintptr_t)manager,0));assert(ds_points_menu((uintptr_t)manager,DS_FLAG(DS_VIEW_POINTS)));
 assert(ds_u32((uintptr_t)records+4)==111&&ds_u32((uintptr_t)records+20)==333&&ds_u32((uintptr_t)records+36)==777777);
 put32(manager,0x128,4);put32(records,36,99);assert(!ds_points_menu((uintptr_t)manager,DS_FLAG(DS_VIEW_POINTS)));assert(ds_u32((uintptr_t)records+36)==99);
 puts("Demon 1.81: toggle off/on, player/enemy guards, FP ABI lanes, gauge guards, timer delta, point caps and resource isolation passed.");
}
'''
  compiler=shutil.which('gcc') or shutil.which('clang');self.assertIsNotNone(compiler)
  with tempfile.TemporaryDirectory() as temp:
   unit=Path(temp)/'checks.c';exe=Path(temp)/'checks.exe';unit.write_text(code)
   subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-O2','-I',str(ROOT/'Source'),str(unit),'-o',str(exe)],check=True)
   subprocess.run([str(exe)],check=True)
if __name__=='__main__':unittest.main()
