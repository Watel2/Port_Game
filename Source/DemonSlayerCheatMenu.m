#import <UIKit/UIKit.h>
#import "DemonSlayerCheatMenu.h"
#include "dm.h"
#include "dm_input.h"
#include "DemonSlayerCheatCore.h"
#include <stdatomic.h>

static _Atomic unsigned dsFlags,dsMultiplier=1,dsRefill;
static _Atomic uint32_t dsPlayer=UINT32_MAX;
static DSCharacterUnlockState dsUnlock;
static _Thread_local DSCharacterInventory dsInventoryView;
static void identifyPlayer(uint64_t *r,int p) {if(r[24])atomic_store(&dsPlayer,ds_u32(r[24]+0x20));}
static void health(uint64_t *r,int p) {ds_health(r,atomic_load(&dsFlags),atomic_load(&dsPlayer));}
static void damage(uint64_t *r,int p) {ds_damage(r,atomic_load(&dsFlags),atomic_load(&dsPlayer));}
static void skill(uint64_t *r,int p) {ds_skill(r,atomic_load(&dsFlags),atomic_load(&dsPlayer));}
static int ultimateRequest(void) {return !!(dm_cheats_keys()&DM_BTN_RS)||atomic_load(&dsRefill);}
static void ultimate(uint64_t *r,int p) {if(ds_ultimate(r,atomic_load(&dsFlags),ultimateRequest(),1))atomic_store(&dsRefill,0);}
static void support(uint64_t *r,int p) {
    unsigned flags=atomic_load(&dsFlags);ds_support(r,flags);
    if(ds_ultimate(r,flags,ultimateRequest(),0))atomic_store(&dsRefill,0);
}
static void pointsMenu(uint64_t *r,int p) {ds_points_menu(r[0],atomic_load(&dsFlags));}
static void scale(uint64_t *r,int p) {ds_points_scale(r,atomic_load(&dsMultiplier));}
static void gain(uint64_t *r,int p) {ds_points_gain(r,atomic_load(&dsFlags));}
static void timer(uint64_t *r,int p) {ds_timer(r,atomic_load(&dsFlags));}
static void unlockCharacter(uint64_t *r,int p) {ds_character_quantity(r,atomic_load(&dsFlags),&dsUnlock,&dsInventoryView);}
static void rememberCharacters(uint64_t *r,int p) {ds_character_rows(&dsUnlock,r[0]);}
__attribute__((constructor)) static void attachDemonCheats(void) {
    gate_obs_set(27,identifyPlayer);gate_obs_set(28,health);gate_obs_set(29,damage);gate_obs_set(30,skill);
    gate_obs_set(31,ultimate);gate_obs_set(32,ultimate);gate_obs_set(33,support);gate_obs_set(34,pointsMenu);
    gate_obs_set(35,scale);gate_obs_set(36,gain);gate_obs_set(37,timer);
    gate_obs_set(38,unlockCharacter);
    for(int i=39;i<=42;i++)gate_obs_set(i,rememberCharacters);
}
static UIViewController *dsPresenter(void) {
    for(UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if(scene.activationState!=UISceneActivationStateForegroundActive||![scene isKindOfClass:UIWindowScene.class])continue;
        for(UIWindow *window in ((UIWindowScene *)scene).windows) {
            if(!window.isKeyWindow)continue;UIViewController *top=window.rootViewController;
            while(top.presentedViewController&&!top.presentedViewController.isBeingDismissed)top=top.presentedViewController;
            return top;
        }
    }return nil;
}
static void reopen(void) {dispatch_after(dispatch_time(DISPATCH_TIME_NOW,350*NSEC_PER_MSEC),dispatch_get_main_queue(),^{DemonSlayerShowCheatMenu();});}
void DemonSlayerShowCheatMenu(void) {
    UIViewController *controller=dsPresenter();if(!controller)return;
    BOOL ready=YES;for(int i=27;i<=42;i++)ready&=gate_obs_present(i);
    NSString *message=ready?@"1.81 • สูตรเริ่มต้นปิดทุกครั้ง\nสำรองเซฟและใช้กับการเล่นออฟไลน์\nผ่านบทสอนก่อนใช้สูตรต่อสู้/ท่าไม้ตาย เพื่อให้สคริปต์เนื้อเรื่องทำงานตามปกติ\nเกจท่าไม้ตาย: เปิดสูตรแล้วกด R3 หรือปุ่มเติมเกจด้านล่าง":@"กด Play เข้าเกมก่อน เพื่อโหลดจุดเชื่อมสูตร";
    message=[message stringByAppendingFormat:@"\nUnlock Fix 1 • รหัสตัวละคร %u • ตรวจ %u • ใช้สูตร %u",atomic_load(&dsUnlock.keyCount),atomic_load(&dsUnlock.queries),atomic_load(&dsUnlock.hits)];
    UIAlertController *alert=[UIAlertController alertControllerWithTitle:@"สูตร Demon Slayer 2" message:message preferredStyle:UIAlertControllerStyleAlert];
    NSArray<NSString *> *names=@[@"HP ผู้เล่นเต็ม",@"เกจสกิลไม่ลด",@"ท่าไม้ตายเต็มเมื่อกด R3",@"เกจคู่หูเต็ม",@"โจมตีศัตรูตายทันที",@"แต้มเมนู 777,777",@"แต้มหลังได้รับ 888,888",@"เวลาไม่หมด",@"ปลดล็อกตัวละครทั้งหมด (เข้าหน้าเลือกใหม่)"];
    unsigned flags=atomic_load(&dsFlags);
    for(int i=0;i<DS_FLAGS;i++) {
        unsigned bit=DS_FLAG(i);
        UIAlertAction *action=[UIAlertAction actionWithTitle:[NSString stringWithFormat:@"%@  %@",(flags&bit)?@"ON":@"OFF",names[i]] style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *a){atomic_fetch_xor(&dsFlags,bit);reopen();}];
        action.enabled=ready;[alert addAction:action];
    }
    UIAlertAction *multiply=[UIAlertAction actionWithTitle:[NSString stringWithFormat:@"แต้มที่ได้รับ ×%u",atomic_load(&dsMultiplier)] style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *a){unsigned n=atomic_load(&dsMultiplier);atomic_store(&dsMultiplier,n>=32?1:n*2);reopen();}];
    multiply.enabled=ready;[alert addAction:multiply];
    UIAlertAction *fill=[UIAlertAction actionWithTitle:@"เติมเกจท่าไม้ตายครั้งถัดไป" style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *a){atomic_fetch_or(&dsFlags,DS_FLAG(DS_ULTIMATE));atomic_store(&dsRefill,1);}];
    fill.enabled=ready;[alert addAction:fill];
    [alert addAction:[UIAlertAction actionWithTitle:@"ปิดสูตรทั้งหมด" style:UIAlertActionStyleDestructive handler:^(__unused UIAlertAction *a){atomic_store(&dsFlags,0);atomic_store(&dsMultiplier,1);atomic_store(&dsRefill,0);}]];
    [alert addAction:[UIAlertAction actionWithTitle:@"ปิดหน้าต่าง" style:UIAlertActionStyleCancel handler:nil]];
    [controller presentViewController:alert animated:YES completion:nil];
}
