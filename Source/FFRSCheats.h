#pragma once
#ifdef __cplusplus
extern "C" {
#endif
int dm_cheats_found(void);
int dm_cheats_ncheats(void);
const char *dm_cheats_build(void);
int dm_cheats_master(void);
void dm_cheats_master_set(int on);
void dm_cheats_reload(void);
int dm_cheats_safe(void);
void dm_cheats_safe_restore(void);
const char *dm_cheat_name_at(int i);
const char *dm_cheat_why_at(int i);
int dm_cheat_kind_at(int i);
int dm_cheat_on_at(int i);
void dm_cheat_toggle(int i);
#ifdef __cplusplus
}
#endif
