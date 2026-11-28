#import <UIKit/UIKit.h>
#import "OnePieceMoneyMenu.h"
#include "dm.h"
#include <stdbool.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>

enum { BerryLimit = 999999999, MultiplierLimit = 20 };
static _Atomic uint32_t pendingBerries = UINT32_MAX;
static _Atomic uint32_t rewardMultiplier = 1;
static _Atomic bool keepBerries = false;
static _Atomic bool keepCoins = false;

// PW4 1.8.7, main build 033ac7a47cbe4097. Observers run before the
// original instruction, which then commits the adjusted register value.
static void scaleReward(uint64_t *r, int param) {
    uint32_t n = atomic_load(&rewardMultiplier);
    if (n <= 1 || !r[0]) return;
    uint64_t amount = (uint32_t)r[0] * (uint64_t)n;
    r[0] = amount > BerryLimit ? BerryLimit : amount;
}
static void setAfterReward(uint64_t *r, int param) {
    uint32_t n = atomic_exchange(&pendingBerries, UINT32_MAX);
    if (n == UINT32_MAX) return;
    r[9] = n;
    fprintf(stderr, "[pw4-cheats] set Berry balance to %u after reward\n", n);
}
static void setAfterPurchase(uint64_t *r, int param) {
    uint32_t n = atomic_exchange(&pendingBerries, UINT32_MAX);
    if (n != UINT32_MAX) {
        r[10] = n;
        fprintf(stderr, "[pw4-cheats] set Berry balance to %u after purchase\n", n);
    } else if (atomic_load(&keepBerries) && r[9]) {
        r[10] = *(const uint32_t *)(uintptr_t)(r[9] + 0x14);
    }
}
static void preserveCoins(uint64_t *r, int param) {
    if (atomic_load(&keepCoins) && r[8])
        r[10] = *(const uint32_t *)(uintptr_t)(r[8] + 0x18);
}
__attribute__((constructor)) static void attachCheats(void) {
    gate_obs_set(27, scaleReward);
    gate_obs_set(28, setAfterReward);
    gate_obs_set(29, setAfterPurchase);
    gate_obs_set(30, preserveCoins);
}

static UIViewController *presenter(void) {
    for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if (scene.activationState != UISceneActivationStateForegroundActive ||
            ![scene isKindOfClass:UIWindowScene.class]) continue;
        for (UIWindow *window in ((UIWindowScene *)scene).windows) {
            if (!window.isKeyWindow) continue;
            UIViewController *top = window.rootViewController;
            while (top.presentedViewController && !top.presentedViewController.isBeingDismissed)
                top = top.presentedViewController;
            return top;
        }
    }
    return nil;
}
static BOOL parseNumber(NSString *raw, long long max, long long *out) {
    NSString *text = [raw stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    NSScanner *scan = [NSScanner scannerWithString:text ?: @""];
    long long n = -1;
    if (![scan scanLongLong:&n] || !scan.isAtEnd || n < 0 || n > max) return NO;
    *out = n;
    return YES;
}
static void showError(BOOL berries) {
    UIViewController *controller = presenter();
    if (!controller) return;
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"ค่าไม่ถูกต้อง"
        message:berries ? @"ใส่เงิน 0–999,999,999" : @"ใส่ตัวคูณ 1–20"
        preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"ตกลง" style:UIAlertActionStyleDefault handler:nil]];
    [controller presentViewController:alert animated:YES completion:nil];
}
static void showNumberPrompt(BOOL berries) {
    UIViewController *controller = presenter();
    if (!controller) return;
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:
        berries ? @"ตั้งเงิน Berry" : @"ตัวคูณรางวัล Berry"
        message:berries ? @"ยอดใหม่มีผลเมื่อรับหรือใช้เงินครั้งถัดไป" : @"×1 คือปิดตัวคูณ"
        preferredStyle:UIAlertControllerStyleAlert];
    [alert addTextFieldWithConfigurationHandler:^(UITextField *field) {
        field.text = berries ? @"99999999" :
            [NSString stringWithFormat:@"%u", atomic_load(&rewardMultiplier)];
        field.keyboardType = UIKeyboardTypeNumberPad;
        field.accessibilityLabel = berries ? @"จำนวน Berry" : @"ตัวคูณรางวัล";
    }];
    [alert addAction:[UIAlertAction actionWithTitle:@"ยกเลิก" style:UIAlertActionStyleCancel handler:nil]];
    __weak UIAlertController *weakAlert = alert;
    [alert addAction:[UIAlertAction actionWithTitle:@"ใช้งาน" style:UIAlertActionStyleDefault
        handler:^(__unused UIAlertAction *action) {
        long long n;
        if (!parseNumber(weakAlert.textFields.firstObject.text,
                         berries ? BerryLimit : MultiplierLimit, &n) || (!berries && n == 0)) {
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 250 * NSEC_PER_MSEC),
                dispatch_get_main_queue(), ^{ showError(berries); });
            return;
        }
        if (berries) {
            atomic_store(&pendingBerries, (uint32_t)n);
            fprintf(stderr, "[pw4-cheats] queued Berry balance %lld\n", n);
        } else {
            atomic_store(&rewardMultiplier, (uint32_t)n);
            fprintf(stderr, "[pw4-cheats] Berry reward x%lld\n", n);
        }
    }]];
    [controller presentViewController:alert animated:YES completion:nil];
}

void OnePieceShowMoneyMenu(void) {
    for (int n = 27; n <= 30; ++n) if (!gate_obs_present(n)) return;
    UIViewController *controller = presenter();
    if (!controller) return;
    BOOL berries = atomic_load(&keepBerries), coins = atomic_load(&keepCoins);
    uint32_t reward = atomic_load(&rewardMultiplier);
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"สูตร One Piece"
        message:@"เลือกสูตรที่ต้องการ" preferredStyle:UIAlertControllerStyleAlert];
    [alert addAction:[UIAlertAction actionWithTitle:@"ตั้งเงิน Berry..."
        style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *action) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 250 * NSEC_PER_MSEC),
            dispatch_get_main_queue(), ^{ showNumberPrompt(YES); });
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:
        [NSString stringWithFormat:@"เงินไม่ลด: %@", berries ? @"เปิด" : @"ปิด"]
        style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *action) {
        atomic_store(&keepBerries, !berries);
        fprintf(stderr, "[pw4-cheats] Berry spending %s\n", berries ? "normal" : "preserved");
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:
        [NSString stringWithFormat:@"เหรียญไม่ลด: %@", coins ? @"เปิด" : @"ปิด"]
        style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *action) {
        atomic_store(&keepCoins, !coins);
        fprintf(stderr, "[pw4-cheats] upgrade coins %s\n", coins ? "normal" : "preserved");
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:
        [NSString stringWithFormat:@"รางวัล Berry: ×%u...", reward]
        style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *action) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 250 * NSEC_PER_MSEC),
            dispatch_get_main_queue(), ^{ showNumberPrompt(NO); });
    }]];
    [alert addAction:[UIAlertAction actionWithTitle:@"ปิดเมนู" style:UIAlertActionStyleCancel handler:nil]];
    [controller presentViewController:alert animated:YES completion:nil];
}
