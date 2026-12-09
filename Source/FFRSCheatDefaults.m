#import <Foundation/Foundation.h>
// Seed once per installed container. Never replace the user's toggle state.
__attribute__((constructor)) static void FFRSSeedCheats(void) {
    @autoreleasepool {
        NSURL *docs = [[[NSFileManager defaultManager] URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask] firstObject];
        NSURL *dest = [docs URLByAppendingPathComponent:@"cheats" isDirectory:YES];
        NSFileManager *fm = [NSFileManager defaultManager];
        [fm createDirectoryAtURL:dest withIntermediateDirectories:YES attributes:nil error:nil];
        NSURL *src = [[[NSBundle mainBundle] bundleURL] URLByAppendingPathComponent:@"DefaultCheats" isDirectory:YES];
        for (NSString *name in @[@"84E182F72EE1DA4F.txt", @"84E182F72EE1DA4F.enabled"]) {
            NSURL *to = [dest URLByAppendingPathComponent:name];
            if (![fm fileExistsAtPath:to.path]) [fm copyItemAtURL:[src URLByAppendingPathComponent:name] toURL:to error:nil];
        }
    }
}
