#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#include <signal.h>

@interface Studio : NSObject <NSApplicationDelegate,WKNavigationDelegate>
@property(strong) NSWindow *window;
@property(strong) WKWebView *view;
@property(strong) NSTask *service;
@property(strong) NSURL *origin;
@property BOOL closing;
@end
@implementation Studio
- (void)fail:(NSString *)message {
    if(self.closing)return;
    self.closing=YES;
    NSAlert *a=[NSAlert new]; a.messageText=@"无法启动本地视频工具"; a.informativeText=message;
    [a runModal]; [NSApp terminate:nil];
}
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    NSMenu *bar=[NSMenu new];
    NSMenu *appMenu=[NSMenu new]; NSMenuItem *top=[bar addItemWithTitle:@"接片剪片" action:nil keyEquivalent:@""];
    top.submenu=appMenu;
    [appMenu addItemWithTitle:@"退出接片剪片" action:@selector(terminate:) keyEquivalent:@"q"];
    NSMenu *edit=[NSMenu new]; [bar addItemWithTitle:@"编辑" action:nil keyEquivalent:@""].submenu=edit;
    NSArray *labels=@[@"撤销",@"剪切",@"复制",@"粘贴",@"全选"];
    NSArray *selectors=@[@"undo:",@"cut:",@"copy:",@"paste:",@"selectAll:"];
    NSArray *keys=@[@"z",@"x",@"c",@"v",@"a"];
    for(NSUInteger i=0;i<labels.count;i++) [edit addItemWithTitle:labels[i] action:NSSelectorFromString(selectors[i]) keyEquivalent:keys[i]];
    NSApp.mainMenu=bar;
    self.window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,1120,780) styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable|NSWindowStyleMaskMiniaturizable backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"接片 / 剪片"; self.window.releasedWhenClosed=NO;
    self.view=[[WKWebView alloc] initWithFrame:NSZeroRect configuration:[WKWebViewConfiguration new]];
    self.view.navigationDelegate=self; self.window.contentView=self.view;
    [self.window center]; [self.window makeKeyAndOrderFront:nil]; [NSApp activateIgnoringOtherApps:YES];
    self.service=[NSTask new];
    self.service.executableURL=[NSBundle.mainBundle.bundleURL URLByAppendingPathComponent:@"Contents/Resources/studio-service/studio-service"];
    NSPipe *pipe=[NSPipe pipe]; self.service.standardOutput=pipe; self.service.standardError=[NSFileHandle fileHandleWithNullDevice];
    __weak Studio *owner=self;
    self.service.terminationHandler=^(NSTask *task){dispatch_async(dispatch_get_main_queue(),^{[owner fail:@"处理服务已退出，请重新打开应用。"];});};
    NSError *error=nil; if(![self.service launchAndReturnError:&error]){[self fail:error.localizedDescription];return;}
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        NSData *data=pipe.fileHandleForReading.availableData;
        NSString *s=[[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        dispatch_async(dispatch_get_main_queue(),^{
            NSURL *url=[NSURL URLWithString:s?:@""];
            if(![url.host isEqual:@"127.0.0.1"] || !url.port){[self fail:@"未能连接本地处理服务。"];return;}
            self.origin=url; [self.view loadRequest:[NSURLRequest requestWithURL:url]];
        });
    });
}
- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)nav decisionHandler:(void(^)(WKNavigationActionPolicy))decide {
    NSURL *u=nav.request.URL;
    BOOL local=[u.scheme isEqual:self.origin.scheme] && [u.host isEqual:self.origin.host] && [u.port isEqual:self.origin.port];
    decide(local?WKNavigationActionPolicyAllow:WKNavigationActionPolicyCancel);
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app{return YES;}
- (void)applicationWillTerminate:(NSNotification *)note {self.closing=YES;if(self.service.running){pid_t pid=self.service.processIdentifier;kill(-pid,SIGTERM);[self.service terminate];}}
@end
int main(void){@autoreleasepool{NSApplication *app=[NSApplication sharedApplication];Studio *delegate=[Studio new];app.delegate=delegate;[app setActivationPolicy:NSApplicationActivationPolicyRegular];[app run];(void)delegate;}return 0;}
