#pragma once
#include <stdint.h>
#include <string.h>

enum { SZ_HP, SZ_KI, SZ_TRANSFORM, SZ_SKILL, SZ_ORDERS, SZ_ZENI, SZ_MASTERY, SZ_COUNT };
#define SZ_FLAG(n) (1u << (n))

/* Build 68edafd68c7bc1a1af50b82aac838018 only. Called BEFORE the
   original instruction. No code caves, injected guest code or saved pointers. */
static inline void sz_battle(uint64_t *r, unsigned flags) {
    if (!flags || !r[20]) return;
    uint8_t *actor = (uint8_t *)(uintptr_t)r[20];
    const float hp = 80000.f, ki = 50000.f;
    const int32_t skills = 4;
    if (flags & SZ_FLAG(SZ_HP)) memcpy(actor + 0x29e4, &hp, 4);
    if (flags & SZ_FLAG(SZ_KI)) memcpy(actor + 0x29e8, &ki, 4);
    if (flags & SZ_FLAG(SZ_TRANSFORM)) memcpy(actor + 0x2a00, &ki, 4);
    if (flags & SZ_FLAG(SZ_SKILL)) memcpy(actor + 0x2a18, &skills, 4);
}

static inline void sz_wallet(uint64_t *r, unsigned flags) {
    if ((flags & SZ_FLAG(SZ_ZENI)) && r[0]) r[8] = 99999999u;
}

/* The old code wrote an unaligned word at record+0xa as well. That
   overwrites adjacent status bytes; this port changes ONLY the progress
   value that the game's own STR is about to save. Read its real cap from
   the live metadata rather than forcing 10000 into every task. */
static inline void sz_progress(uint64_t *r, unsigned flags, int containerRegister, int mastery) {
    unsigned bit = mastery ? SZ_MASTERY : SZ_ORDERS;
    if (!(flags & SZ_FLAG(bit)) || !r[8] || !r[containerRegister]) return;
    uint64_t metadata = 0;
    memcpy(&metadata, (void *)(uintptr_t)(r[containerRegister] + 8), 8);
    if (!metadata) return;
    int32_t cap = 0;
    memcpy(&cap, (void *)(uintptr_t)(metadata + 0xb8), 4);
    if (cap <= 0) return;
    /* The supplied mastery cheat writes four at a shared task dispatcher.
       Restrict it to four-step records; never change unrelated tasks. */
    uint8_t missionType=0;
    memcpy(&missionType,(void *)(uintptr_t)(metadata+0xb4),1);
    if (mastery && (cap != 4 || missionType != 0x45)) return;
    int32_t current = 0;
    memcpy(&current, (void *)(uintptr_t)(r[8] + 4), 4);
    if (current <= cap && (int32_t)r[9] <= cap) r[9] = (uint32_t)cap;
}

/* CharacterDataList is the TMap at save+0x260, NOT the similarly shaped
   item/map/music lists. 20-byte TSet elements: FName, three state bytes,
   padding, hash-next, hash-index. Validate the entire active sparse array
   before writing; deleted slots and the DLC route flag are untouched.
   Return -1 to keep a queued action pending until initialized data exists. */
static inline int sz_unlock_characters(uint64_t save) {
    if (!save) return -1;
    const uint8_t *map=(const uint8_t *)(uintptr_t)(save+0x260);
    uint64_t data=0, bitPointer=0;
    int32_t slots=0, capacity=0, bits=0, bitCapacity=0, freeSlots=0;
    memcpy(&data,map,8); memcpy(&slots,map+8,4); memcpy(&capacity,map+12,4);
    memcpy(&bitPointer,map+0x20,8); memcpy(&bits,map+0x28,4);
    memcpy(&bitCapacity,map+0x2c,4); memcpy(&freeSlots,map+0x34,4);
    if (!data || slots<=0 || slots>8192 || capacity<slots || capacity>65536 ||
        bits!=slots || bitCapacity<bits || freeSlots<0 || freeSlots>=slots ||
        (data&3) || (bitPointer&3) || (!bitPointer && bits>128)) return -1;
    const uint8_t *flags=bitPointer ? (const uint8_t *)(uintptr_t)bitPointer : map+0x10;
    uint8_t *entries=(uint8_t *)(uintptr_t)data;
    int active=0;
    for (int i=0;i<slots;i++) {
        uint32_t word=0; memcpy(&word,flags+(i/32)*4,4);
        if (!(word&(1u<<(i%32)))) continue;
        const uint8_t *entry=entries+i*20;
        if (entry[8]>3 || entry[9]>1 || entry[10]>1) return -1;
        ++active;
    }
    if (active!=slots-freeSlots) return -1;
    int changed=0;
    for (int i=0;i<slots;i++) {
        uint32_t word=0; memcpy(&word,flags+(i/32)*4,4);
        if (!(word&(1u<<(i%32)))) continue;
        uint8_t *entry=entries+i*20;
        uint64_t name=0; memcpy(&name,entry,8);
        if (!name || (entry[8]!=0 && entry[8]!=3)) continue;
        entry[8]=1; /* EKoratUnLockMode::New */
        entry[9]=1; /* gameplay route; DLC route at +10 is preserved */
        ++changed;
    }
    return changed;
}
