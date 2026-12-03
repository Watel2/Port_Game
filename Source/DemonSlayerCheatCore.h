#pragma once
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <limits.h>
#include <stdatomic.h>

enum { DS_HP, DS_SKILL, DS_ULTIMATE, DS_SUPPORT, DS_KILL, DS_VIEW_POINTS, DS_GAIN_POINTS, DS_TIME, DS_UNLOCK_CHARACTERS, DS_FLAGS };
#define DS_FLAG(n) (1u<<(n))
/* Pinned dm/host/entry.S saves q0..q31 at frame+256, 16 bytes each,
   and restores them after gate_dispatch. Only the low float lane changes. */
static inline float ds_fp(uint64_t *r,int n) {float f;memcpy(&f,(uint8_t *)r+256+n*16,4);return f;}
static inline void ds_setfp(uint64_t *r,int n,float f) {memcpy((uint8_t *)r+256+n*16,&f,4);}
static inline uint32_t ds_u32(uint64_t p) {uint32_t v;memcpy(&v,(void *)(uintptr_t)p,4);return v;}
/* Copy FName keys from exact-typed CharacterUnlockItemDataTable row maps.
   The shared native quantity reader sees a thread-local one-record view for
   those keys only. The real inventory, table and save are never written. */
typedef struct { _Atomic uint64_t keys[256];_Atomic unsigned keyCount,queries,hits; } DSCharacterUnlockState;
typedef struct { uint64_t handle;uint8_t map[0x50];uint8_t row[0x1c]; } DSCharacterInventory;
static inline void ds_character_key(DSCharacterUnlockState *s,uint64_t key) {
    if(!key)return;
    for(unsigned i=0;i<256;i++) {
        uint64_t seen=atomic_load(&s->keys[i]);if(seen==key)return;
        if(!seen&&atomic_compare_exchange_strong(&s->keys[i],&seen,key)) {atomic_fetch_add(&s->keyCount,1);return;}
        if(seen==key)return;
    }
}
static inline void ds_character_rows(DSCharacterUnlockState *s,uint64_t address) {
    if(!address)return;
    uint8_t *map=(uint8_t *)(uintptr_t)address;
    uint64_t data=0,heap=0;int32_t count=0,cap=0,bits=0,maxBits=0,freeCount=0;
    memcpy(&data,map,8);memcpy(&count,map+8,4);memcpy(&cap,map+12,4);
    memcpy(&heap,map+0x20,8);memcpy(&bits,map+0x28,4);memcpy(&maxBits,map+0x2c,4);memcpy(&freeCount,map+0x34,4);
    if(!data||count<=0||count>1024||cap<count||cap>8192||bits!=count||maxBits<bits||freeCount<0||freeCount>=count||(!heap&&bits>128)||(data&7)||(heap&3))return;
    uint8_t *allocation=heap?(uint8_t *)(uintptr_t)heap:map+0x10;
    for(int i=0;i<count;i++) {
        uint32_t mask;memcpy(&mask,allocation+(i/32)*4,4);if(!(mask&(1u<<(i%32))))continue;
        uint64_t row=0,key=0;memcpy(&row,(void *)(uintptr_t)(data+i*24+8),8);if(!row||(row&3))continue;
        uint8_t code=*(uint8_t *)(uintptr_t)(row+8);if(!code||code==255)continue;
        memcpy(&key,(void *)(uintptr_t)(row+12),8);ds_character_key(s,key);
    }
}
static inline int ds_character_quantity(uint64_t *r,unsigned flags,DSCharacterUnlockState *s,DSCharacterInventory *view) {
    atomic_fetch_add(&s->queries,1);
    if(!(flags&DS_FLAG(DS_UNLOCK_CHARACTERS))||!r[1])return 0;
    uint64_t key=0;memcpy(&key,(void *)(uintptr_t)r[1],8);if(!key)return 0;
    for(unsigned i=0;i<256;i++) {
        uint64_t seen=atomic_load(&s->keys[i]);if(!seen)return 0;if(seen!=key)continue;
        memset(view,0,sizeof(*view));view->handle=(uintptr_t)view->map;
        uint64_t row=(uintptr_t)view->row;uint32_t one=1;int32_t end=-1;uint16_t quantity=1;
        memcpy(view->map,&row,8);memcpy(view->map+8,&one,4);memcpy(view->map+12,&one,4);
        memcpy(view->map+0x10,&one,4);memcpy(view->map+0x28,&one,4);memcpy(view->map+0x2c,&one,4);
        memcpy(view->map+0x48,&one,4); /* hash size 1; inline bucket at +0x38 is 0 */
        memcpy(view->row,&key,8);memcpy(view->row+0x10,&quantity,2);memcpy(view->row+0x14,&end,4);
        r[0]=(uintptr_t)&view->handle;atomic_fetch_add(&s->hits,1);return 1;
    }return 0;
}
static inline float ds_float(uint64_t p) {float v;memcpy(&v,(void *)(uintptr_t)p,4);return v;}
static inline int ds_capacity(float f) {return isfinite(f)&&f>0.f&&f<1.e9f;}
static inline void ds_health(uint64_t *r,unsigned flags,uint32_t player) {
    uint64_t obj=r[24];if(!(flags&DS_FLAG(DS_HP))||!obj||player==UINT32_MAX||ds_u32(obj+0x20)!=player)return;
    float maximum=ds_float(obj+0x5c);if(ds_capacity(maximum))memcpy((void *)(uintptr_t)(obj+0x58),&maximum,4);
}
static inline void ds_damage(uint64_t *r,unsigned flags,uint32_t player) {
    uint64_t obj=r[19];if(!obj||player==UINT32_MAX)return;
    if(ds_u32(obj+0x20)==player) {
        if(flags&DS_FLAG(DS_HP)) {float maximum=ds_float(obj+0x5c);if(ds_capacity(maximum))ds_setfp(r,1,maximum);}
    } else if((flags&DS_FLAG(DS_KILL))&&isfinite(ds_fp(r,9))&&ds_fp(r,9)>0.f) ds_setfp(r,1,0.f);
}
static inline void ds_skill(uint64_t *r,unsigned flags,uint32_t player) {
    uint64_t obj=r[19];if(!(flags&DS_FLAG(DS_SKILL))||!obj||player==UINT32_MAX||ds_u32(obj+0x20)!=player)return;
    float maximum=ds_float(obj+0xbc);if(ds_capacity(maximum))ds_setfp(r,8,maximum);
}
static inline int ds_gauge_side(uint64_t obj) {return obj&&!(ds_u32(obj+0x68)&1);}
static inline int ds_ultimate(uint64_t *r,unsigned flags,int requested,int store) {
    uint64_t obj=r[19];if(!(flags&DS_FLAG(DS_ULTIMATE))||!requested||!ds_gauge_side(obj))return 0;
    float maximum=ds_float(obj+0x2e8);if(!ds_capacity(maximum))return 0;
    if(store)ds_setfp(r,8,maximum);else memcpy((void *)(uintptr_t)(obj+0x2e4),&maximum,4);
    return 1;
}
static inline void ds_support(uint64_t *r,unsigned flags) {
    uint64_t obj=r[19];if(!(flags&DS_FLAG(DS_SUPPORT))||!ds_gauge_side(obj))return;
    float maximum=ds_float(obj+0x2fc);if(ds_capacity(maximum))memcpy((void *)(uintptr_t)(obj+0x2f8),&maximum,4);
}
/* Native APKUiSetKimetsuPoint sets key byte 0 of the map at manager+0x100.
   Change only an existing matching record. Never insert, retain a pointer,
   or confuse its neighboring resource keys with Kimetsu points. */
static inline int ds_points_menu(uint64_t manager,unsigned flags) {
    if(!(flags&DS_FLAG(DS_VIEW_POINTS))||!manager)return 0;
    uint8_t *map=(uint8_t *)(uintptr_t)(manager+0x100);uint64_t data=0,bitsPtr=0;
    int32_t count=0,capacity=0,bits=0,maxBits=0,freeCount=0;
    memcpy(&data,map,8);memcpy(&count,map+8,4);memcpy(&capacity,map+12,4);
    memcpy(&bitsPtr,map+0x20,8);memcpy(&bits,map+0x28,4);memcpy(&maxBits,map+0x2c,4);memcpy(&freeCount,map+0x34,4);
    if(!data||count<=0||count>1024||capacity<count||capacity>8192||bits!=count||maxBits<bits||
       freeCount<0||freeCount>=count||(!bitsPtr&&bits>128)||(data&3)||(bitsPtr&3))return 0;
    uint8_t *bitData=bitsPtr?(uint8_t *)(uintptr_t)bitsPtr:map+0x10;
    for(int i=0;i<count;i++) {
        uint32_t word;memcpy(&word,bitData+(i/32)*4,4);if(!(word&(1u<<(i%32))))continue;
        uint8_t *entry=(uint8_t *)(uintptr_t)data+i*16;
        if(entry[0]!=0)continue;
        uint32_t value=777777;memcpy(entry+4,&value,4);return 1;
    }
    return 0;
}
static inline int ds_point_record(uint64_t value) {return value&&*(uint8_t *)(uintptr_t)(value-4)==0;}
static inline void ds_points_scale(uint64_t *r,unsigned multiplier) {
    if(!ds_point_record(r[8])||(int32_t)r[19]<=0)return;
    if(multiplier!=2&&multiplier!=4&&multiplier!=8&&multiplier!=16&&multiplier!=32)return;
    uint64_t amount=(uint64_t)(uint32_t)r[19]*multiplier;r[19]=amount>999999?999999:amount;
}
static inline void ds_points_gain(uint64_t *r,unsigned flags) {
    if((flags&DS_FLAG(DS_GAIN_POINTS))&&ds_point_record(r[8]))r[9]=888888;
}
static inline void ds_timer(uint64_t *r,unsigned flags) {
    if(!(flags&DS_FLAG(DS_TIME)))return;
    float delta=ds_fp(r,0),remain=ds_fp(r,1);
    if(!isfinite(delta)||delta<0.f||delta>10.f||!isfinite(remain)||remain<=0.f)return;
    float input=remain+2.f*delta;
    if(isfinite(input))ds_setfp(r,1,input); /* original FSUB now increases time, as the supplied FADD cheat did */
}
