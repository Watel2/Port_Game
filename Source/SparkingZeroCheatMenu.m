#import <UIKit/UIKit.h>
#import "SparkingZeroCheatMenu.h"
#include "dm.h"
#include "SparkingZeroCheatCore.h"
#include <stdatomic.h>

static _Atomic unsigned szFlags;
static void battle(uint64_t *r, int p) { sz_battle(r, atomic_load(&szFlags)); }
static void wallet(uint64_t *r, int p) { sz_wallet(r, atomic_load(&szFlags)); }
static void orders(uint64_t *r, int p) { sz_progress(r, atomic_load(&szFlags), p, 0); }
static void mastery(uint64_t *r, int p) { sz_progress(r, atomic_load(&szFlags), 22, 1); }
__attribute__((constructor)) static void attachSparkingZeroCheats(void) {
    gate_obs_set(27, battle);
    gate_obs_set(28, wallet);
    for (int i=29; i<=33; ++i) gate_obs_set(i, orders);
    gate_obs_set(34, mastery);
}
static UIViewController *szPresenter(void) {
    for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if (scene.activationState != UISceneActivationStateForegroundActive ||
            ![scene isKindOfClass:UIWindowScene.class]) continue;
        for (UIWindow *window in ((UIWindowScene *)scene).windows) {
            if (!window.isKeyWindow) continue;
            UIViewController *top=window.rootViewController;
            while (top.presentedViewController && !top.presentedViewController.isBeingDismissed)
                top=top.presentedViewController;
            return top;
        }
    }
    return nil;
}
void SparkingZeroShowCheatMenu(void) {
    UIViewController *controller=szPresenter(); if (!controller) return;
    BOOL ready=YES;
    for (int i=27;i<=34;i++) ready &= gate_obs_present(i);
    NSString *message=ready
      ? @"Build 2.0.76 • สูตรปิดทุกครั้งที่เปิดแอป\nใช้กับการเล่นออฟไลน์และสำรองเซฟก่อน\nสูตรต่อสู้ใช้เป้าหมายเดียวกับ Cheats.txt อาจมีผลกับคู่ต่อสู้\nOrders/Mastery ยังต้องยืนยันผลในเกม; ปิดสูตรไม่ย้อนเซฟ"
      : @"ยังไม่พบจุดเชื่อมสูตรครบ ให้กด Play เข้าเกมก่อน";
    UIAlertController *alert=[UIAlertController alertControllerWithTitle:@"สูตร Sparking! ZERO"
       message:message preferredStyle:UIAlertControllerStyleAlert];
    NSArray<NSString *> *names=@[@"HP 80,000", @"Ki 50,000", @"Transformation 50,000", @"Skill Count 4",
       @"Zen-Oh Orders: เติมถึงเพดาน", @"Zeni 99,999,999 หลังซื้อ", @"Mastery: งานที่มี 4 ขั้น (ทดลอง)"];
    unsigned flags=atomic_load(&szFlags);
    for (int i=0;i<SZ_COUNT;i++) {
        unsigned bit=SZ_FLAG(i);
        UIAlertAction *action=[UIAlertAction actionWithTitle:[NSString stringWithFormat:@"%@  %@", (flags&bit)?@"ON":@"OFF", names[i]]
          style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *a) {
            atomic_fetch_xor(&szFlags, bit);
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 300*NSEC_PER_MSEC), dispatch_get_main_queue(), ^{SparkingZeroShowCheatMenu();});
        }];
        action.enabled=ready; [alert addAction:action];
    }
    [alert addAction:[UIAlertAction actionWithTitle:@"ปิดสูตรทั้งหมด" style:UIAlertActionStyleDestructive
       handler:^(__unused UIAlertAction *a) {atomic_store(&szFlags,0);}]];
    [alert addAction:[UIAlertAction actionWithTitle:@"ปิดหน้าต่าง" style:UIAlertActionStyleCancel handler:nil]];
    [controller presentViewController:alert animated:YES completion:nil];
}
