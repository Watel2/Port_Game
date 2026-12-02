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
    if (mastery && cap != 4) return;
    int32_t current = 0;
    memcpy(&current, (void *)(uintptr_t)(r[8] + 4), 4);
    if (current <= cap && (int32_t)r[9] <= cap) r[9] = (uint32_t)cap;
}
