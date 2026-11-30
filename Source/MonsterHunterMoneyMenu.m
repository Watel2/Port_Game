#import <UIKit/UIKit.h>
#import "MonsterHunterMoneyMenu.h"
#include "dm.h"
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>

enum { ZennyMax = 99999999 };
static _Atomic uint32_t pendingZenny = UINT32_MAX;

// MHR 16.0.2 c9a3dd7702075ecd: both readers follow UserDataManager +0x58
// to the wallet, whose +0x18 int is Zenny. The load executes after the observer.
static void applyWallet(uint64_t *r, int pointerRegister) {
    if (!r[pointerRegister]) return;
    uint32_t value = atomic_exchange(&pendingZenny, UINT32_MAX);
    if (value == UINT32_MAX) return;
    *(uint32_t *)(uintptr_t)(r[pointerRegister] + 0x18) = value;
    fprintf(stderr, "[mhr-money] wallet set to %u Zenny\n", value);
}
static void readMenuWallet(uint64_t *r, int param) { applyWallet(r, 8); }
static void readShopWallet(uint64_t *r, int param) { applyWallet(r, 9); }
__attribute__((constructor)) static void attachMoneyMenu(void) {
    gate_obs_set(27, readMenuWallet);
    gate_obs_set(28, readShopWallet);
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
void MonsterHunterShowMoneyMenu(void) {
    if (!gate_obs_present(27) || !gate_obs_present(28)) return;
    UIViewController *controller = presenter();
    if (!controller) return;
    UIAlertController *alert = [UIAlertController alertControllerWithTitle:@"เงิน Zenny"
        message:@"ใส่ยอดเงิน 0–99,999,999 แล้วเปิดหน้าที่แสดงเงิน เช่น เมนูหรือร้านค้า เพื่อใช้งานครั้งเดียว"
        preferredStyle:UIAlertControllerStyleAlert];
    [alert addTextFieldWithConfigurationHandler:^(UITextField *field) {
        field.keyboardType = UIKeyboardTypeNumberPad;
        field.text = @"99999999";
        field.accessibilityLabel = @"ยอดเงิน Zenny";
    }];
    [alert addAction:[UIAlertAction actionWithTitle:@"ยกเลิก" style:UIAlertActionStyleCancel handler:nil]];
    [alert addAction:[UIAlertAction actionWithTitle:@"ยกเลิกยอดที่รอใช้" style:UIAlertActionStyleDefault
        handler:^(__unused UIAlertAction *action) { atomic_store(&pendingZenny, UINT32_MAX); }]];
    __weak UIAlertController *weakAlert = alert;
    [alert addAction:[UIAlertAction actionWithTitle:@"ตั้งยอดเงิน" style:UIAlertActionStyleDefault
        handler:^(__unused UIAlertAction *action) {
        NSString *text = [weakAlert.textFields.firstObject.text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        NSScanner *scan = [NSScanner scannerWithString:text ?: @""];
        long long value;
        if (![scan scanLongLong:&value] || !scan.isAtEnd || value < 0 || value > ZennyMax) {
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 400 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{ MonsterHunterShowMoneyMenu(); });
            return;
        }
        atomic_store(&pendingZenny, (uint32_t)value);
    }]];
    [controller presentViewController:alert animated:YES completion:nil];
}
