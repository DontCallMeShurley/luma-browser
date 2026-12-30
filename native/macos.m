#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#import <WebKit/WebKit.h>
#include <dispatch/dispatch.h>
#include <stdio.h>
#include "luma.h"

// All callbacks run on AppKit's main thread. Only the bundled UI has a
// script message handler. Never reuse its configuration for a browsing tab.
static BOOL webURL(NSURL *url) {
    if (![url isKindOfClass:NSURL.class]) return NO;
    NSString *scheme = url.scheme.lowercaseString;
    return ([scheme isEqualToString:@"https"] || [scheme isEqualToString:@"http"]) &&
           url.host.length && !url.user && !url.password;
}

static void command(NSDictionary *message) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:message options:0 error:nil];
    NSString *json = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    if (json) luma_command(json.UTF8String);
}

// Keep a full viewport for CSS vh units, menu positioning and scroll limits.
// Only the toolbar and the popup should obscure the page or intercept clicks.
@interface LumaChrome : NSView
- (void)displayHeight:(CGFloat)height bar:(CGFloat)bar popup:(NSRect)popup;
- (BOOL)containsPoint:(NSPoint)point;
@end

@implementation LumaChrome {
    NSRect _toolbar, _menu;
}
- (void)displayHeight:(CGFloat)height bar:(CGFloat)bar popup:(NSRect)popup {
    NSRect bounds = self.bounds;
    CGFloat top = NSHeight(bounds);
    if (height <= 0) {
        _toolbar = bounds;
        _menu = NSZeroRect;
        self.layer.mask = nil;
        return;
    }
    _toolbar = NSMakeRect(0, top - bar, NSWidth(bounds), bar);
    _menu = NSZeroRect;
    if (!NSIsEmptyRect(popup)) {
        popup.origin.y = top - NSMaxY(popup);
        _menu = NSIntersectionRect(bounds, popup);
    } else if (height > bar) {
        _menu = NSMakeRect(0, top - height, NSWidth(bounds), height - bar);
    }
    CGMutablePathRef path = CGPathCreateMutable();
    CGPathAddRect(path, NULL, _toolbar);
    if (!NSIsEmptyRect(_menu)) CGPathAddRect(path, NULL, _menu);
    CAShapeLayer *mask = [CAShapeLayer layer];
    mask.frame = bounds;
    mask.path = path;
    CGPathRelease(path);
    self.layer.mask = mask;
}
- (BOOL)containsPoint:(NSPoint)point {
    return NSPointInRect(point, _toolbar) || NSPointInRect(point, _menu);
}
- (NSView *)hitTest:(NSPoint)point {
    if (![self containsPoint:[self convertPoint:point fromView:self.superview]]) return nil;
    return [super hitTest:point];
}
@end

// Each tab owns its navigation delegate and observations for exactly as long
// as it remains in the tab list, including while it is in the background.
@interface LumaPage : NSView <WKNavigationDelegate, WKUIDelegate>
@property(nonatomic, strong, readonly) WKWebView *web;
- (instancetype)initWithID:(uint64_t)tab store:(WKWebsiteDataStore *)store;
- (void)load:(NSURL *)url;
- (void)reload;
- (void)find:(NSString *)query backwards:(BOOL)backwards;
- (void)endFind;
- (void)close;
@end

@implementation LumaPage {
    uint64_t _tab;
    NSURL *_requested;
    WKNavigation *_navigation;
    NSTextField *_error;
    BOOL _queued;
    uint64_t _findGeneration;
    BOOL _findActive;
}

static NSArray<NSString *> *observations(void) {
    return @[@"URL", @"title", @"loading", @"canGoBack", @"canGoForward"];
}

- (instancetype)initWithID:(uint64_t)tab store:(WKWebsiteDataStore *)store {
    if (!(self = [super initWithFrame:NSZeroRect])) return nil;
    _tab = tab;
    WKWebViewConfiguration *config = [WKWebViewConfiguration new];
    config.websiteDataStore = store;
    config.preferences.javaScriptCanOpenWindowsAutomatically = NO;
    if (@available(macOS 14.0, *)) {
        if (!store.persistent) config.preferences.inactiveSchedulingPolicy = WKInactiveSchedulingPolicyNone;
    }
    _web = [[WKWebView alloc] initWithFrame:self.bounds configuration:config];
    _web.navigationDelegate = self;
    _web.UIDelegate = self;
    _web.allowsBackForwardNavigationGestures = YES;
    _web.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    [self addSubview:_web];
    for (NSString *key in observations())
        [_web addObserver:self forKeyPath:key options:0 context:NULL];
    return self;
}

- (void)close {
    if (!_tab) return;
    _tab = 0;
    _web.navigationDelegate = nil;
    _web.UIDelegate = nil;
    for (NSString *key in observations()) [_web removeObserver:self forKeyPath:key];
    [_web stopLoading];
    [self removeFromSuperview];
}

- (void)report:(BOOL)visited {
    NSURL *url = _requested ?: _web.URL;
    if (!_tab || !webURL(url)) return;
    NSString *title = _error ? _error.stringValue : (_requested ? @"" : _web.title);
    BOOL busy = !visited && !_error && (_navigation || _web.loading);
    luma_page(_tab, url.absoluteString.UTF8String, title.UTF8String ?: "",
              busy, _web.canGoBack, _web.canGoForward, visited);
}

- (void)observeValueForKeyPath:(NSString *)key ofObject:(id)object
                        change:(NSDictionary *)change context:(void *)context {
    if (object != _web) {
        [super observeValueForKeyPath:key ofObject:object change:change context:context];
        return;
    }
    // A single change in WebKit can affect the URL, title and both arrows.
    if (_queued) return;
    _queued = YES;
    dispatch_async(dispatch_get_main_queue(), ^{
        self->_queued = NO;
        [self report:NO];
    });
}

- (void)invalidateFind {
    ++_findGeneration;
    _findActive = NO;
}

- (void)find:(NSString *)query backwards:(BOOL)backwards {
    if (!query.length) {
        [self endFind];
        return;
    }
    if (!_tab || self.hidden || _web.hidden || !webURL(_web.URL)) return;
    WKFindConfiguration *options = [WKFindConfiguration new];
    options.caseSensitive = NO;
    options.wraps = YES;
    options.backwards = backwards;
    uint64_t generation = ++_findGeneration;
    _findActive = YES;
    __weak LumaPage *weakPage = self;
    [_web findString:query withConfiguration:options completionHandler:^(WKFindResult *result) {
        LumaPage *page = weakPage;
        if (!page || !page->_tab || generation != page->_findGeneration ||
            page.hidden || page.web.hidden) return;
        page->_findActive = result.matchFound;
        command(@{@"cmd": @"findResult", @"id": @(page->_tab),
                  @"query": query, @"found": @(result.matchFound)});
    }];
}

- (void)endFind {
    if (!_findActive) return;
    [self invalidateFind];
    // WebKit ignores an empty search. A miss clears the selection on current
    // versions. Keep this best-effort reset separate from user search results.
    [_web findString:NSUUID.UUID.UUIDString withConfiguration:nil
        completionHandler:^(WKFindResult *unused) {}];
}

- (void)load:(NSURL *)url {
    if (!webURL(url)) return;
    [self invalidateFind];
    _requested = url;
    _navigation = [_web loadRequest:[NSURLRequest requestWithURL:url]];
}

- (void)reload {
    if (_error && _requested) [self load:_requested];
    else [_web reload];
}

- (void)openLink:(WKNavigationAction *)action {
    NSURL *url = action.request.URL;
    if (!self.hidden && _tab && action.navigationType == WKNavigationTypeLinkActivated &&
        webURL(url) && [action.request.HTTPMethod isEqualToString:@"GET"]) {
        command(@{@"cmd": @"open", @"url": url.absoluteString});
    }
}

- (void)webView:(WKWebView *)web decidePolicyForNavigationAction:(WKNavigationAction *)action
 decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    if (!action.targetFrame || (action.navigationType == WKNavigationTypeLinkActivated &&
        ((action.modifierFlags & NSEventModifierFlagCommand) || action.buttonNumber == 2))) {
        decide(WKNavigationActionPolicyCancel);
        [self openLink:action];
        return;
    }
    decide(webURL(action.request.URL) ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}

- (WKWebView *)webView:(WKWebView *)web createWebViewWithConfiguration:(WKWebViewConfiguration *)config
   forNavigationAction:(WKNavigationAction *)action windowFeatures:(WKWindowFeatures *)features {
    [self openLink:action];
    return nil;
}

- (void)webView:(WKWebView *)web decidePolicyForNavigationResponse:(WKNavigationResponse *)response
 decisionHandler:(void (^)(WKNavigationResponsePolicy))decide {
    decide(webURL(response.response.URL) && response.canShowMIMEType ?
           WKNavigationResponsePolicyAllow : WKNavigationResponsePolicyCancel);
}

- (void)webView:(WKWebView *)web didStartProvisionalNavigation:(WKNavigation *)navigation {
    [self invalidateFind];
    _navigation = navigation;
    if (webURL(web.URL)) _requested = web.URL;
    [self report:NO];
}

- (void)webView:(WKWebView *)web didCommitNavigation:(WKNavigation *)navigation {
    [self invalidateFind];
    [_error removeFromSuperview];
    _error = nil;
    _web.hidden = NO;
    _requested = nil;
    [self report:NO];
}

- (void)webView:(WKWebView *)web didFinishNavigation:(WKNavigation *)navigation {
    if (_navigation && _navigation != navigation) return;
    _navigation = nil;
    _requested = nil;
    [self report:YES];
}

- (void)failed:(WKNavigation *)navigation error:(NSError *)error {
    if (_navigation && navigation && _navigation != navigation) return;
    [self invalidateFind];
    _navigation = nil;
    if ([error.domain isEqualToString:NSURLErrorDomain] && error.code == NSURLErrorCancelled) {
        if (webURL(_web.URL) && !_error) _requested = nil;
    } else {
        // Never leave the previous document visible under a failed address.
        NSURL *url = error.userInfo[NSURLErrorFailingURLErrorKey];
        if (webURL(url)) _requested = url;
        if (!_requested) _requested = _web.URL;
        _web.hidden = YES;
        if (!_error) {
            _error = [NSTextField labelWithString:@"Could not load this page. Try reloading."];
            _error.alignment = NSTextAlignmentCenter;
            _error.autoresizingMask = NSViewWidthSizable | NSViewMinYMargin | NSViewMaxYMargin;
            _error.frame = NSMakeRect(0, NSMidY(self.bounds) - 12, NSWidth(self.bounds), 24);
            [self addSubview:_error];
        }
    }
    [self report:NO];
}

- (void)webView:(WKWebView *)web didFailNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    [self failed:navigation error:error];
}
- (void)webView:(WKWebView *)web didFailProvisionalNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    [self failed:navigation error:error];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)web {
    [self failed:nil error:nil];
}
@end

@interface LumaApp : NSObject <NSApplicationDelegate, NSWindowDelegate,
                                WKScriptMessageHandler, WKNavigationDelegate>
- (int)run:(NSString *)html testing:(BOOL)testing;
- (void)perform:(NSString *)action tab:(uint64_t)tab value:(NSString *)value;
@end

static NSMenu *submenu(NSString *title) {
    NSMenuItem *entry = [NSApp.mainMenu addItemWithTitle:title action:NULL keyEquivalent:@""];
    entry.submenu = [[NSMenu alloc] initWithTitle:title];
    return entry.submenu;
}

static NSMenuItem *item(NSMenu *menu, NSString *title, NSString *key, NSString *action) {
    BOOL native = [action hasSuffix:@":"];
    SEL selector = NSSelectorFromString(native ? action : @"lumaMenu:");
    NSMenuItem *entry = [menu addItemWithTitle:title action:selector keyEquivalent:key];
    if (!native) {
        entry.representedObject = action;
        entry.target = NSApp.delegate;
    }
    return entry;
}

@implementation LumaApp {
    NSWindow *_window;
    LumaChrome *_chrome;
    WKWebView *_shell;
    WKWebsiteDataStore *_store;
    NSMutableDictionary<NSNumber *, LumaPage *> *_pages;
    uint64_t _selected;
    CGFloat _height, _bar;
    NSRect _popup;
    NSString *_html;
    NSTimer *_timer;
    id _monitor;
    BOOL _testing, _booting, _stopped;
    int _result;
}

- (void)installMenu {
    NSApp.mainMenu = [NSMenu new];
    NSMenu *app = submenu(@"Luma");
    item(app, @"About Luma", @"", @"orderFrontStandardAboutPanel:");
    item(app, @"Settings…", @",", @"settings");
    [app addItem:NSMenuItem.separatorItem];
    item(app, @"Hide Luma", @"h", @"hide:");
    item(app, @"Hide Others", @"h", @"hideOtherApplications:").keyEquivalentModifierMask =
        NSEventModifierFlagOption | NSEventModifierFlagCommand;
    item(app, @"Show All", @"", @"unhideAllApplications:");
    [app addItem:NSMenuItem.separatorItem];
    item(app, @"Quit Luma", @"q", @"terminate:");

    NSMenu *file = submenu(@"File");
    item(file, @"New Tab", @"t", @"new");
    item(file, @"Reopen Closed Tab", @"T", @"reopen");
    item(file, @"Duplicate Tab", @"", @"duplicate");
    item(file, @"Close Tab", @"w", @"close");
    [file addItem:NSMenuItem.separatorItem];
    item(file, @"Print…", @"p", @"print");
    NSMenu *edit = submenu(@"Edit");
    item(edit, @"Undo", @"z", @"undo:");
    item(edit, @"Redo", @"Z", @"redo:");
    [edit addItem:NSMenuItem.separatorItem];
    item(edit, @"Cut", @"x", @"cut:");
    item(edit, @"Copy", @"c", @"copy:");
    item(edit, @"Paste", @"v", @"paste:");
    item(edit, @"Select All", @"a", @"selectAll:");
    [edit addItem:NSMenuItem.separatorItem];
    item(edit, @"Find in Page…", @"f", @"find");

    NSMenu *view = submenu(@"View");
    item(view, @"Reload Page", @"r", @"reload");
    item(view, @"Stop Loading", @".", @"stop");
    item(view, @"Show Bookmarks Bar", @"B", @"toggleBar");
    [view addItem:NSMenuItem.separatorItem];
    item(view, @"Actual Size", @"0", @"reset");
    item(view, @"Zoom In", @"+", @"in");
    item(view, @"Zoom Out", @"-", @"out");
    [view addItem:NSMenuItem.separatorItem];
    item(view, @"Toggle Full Screen", @"f", @"toggleFullScreen:").keyEquivalentModifierMask =
        NSEventModifierFlagControl | NSEventModifierFlagCommand;

    NSMenu *go = submenu(@"Go");
    item(go, @"Open Location…", @"l", @"address");
    item(go, @"Back", @"[", @"back");
    item(go, @"Forward", @"]", @"forward");
    [go addItem:NSMenuItem.separatorItem];
    item(go, @"Show History", @"y", @"history");
    item(go, @"Toggle Bookmark", @"d", @"star");
    item(go, @"Show Bookmarks", @"O", @"stars");

    NSMenu *window = submenu(@"Window");
    item(window, @"Minimize", @"m", @"performMiniaturize:");
    item(window, @"Zoom", @"", @"performZoom:");
    [window addItem:NSMenuItem.separatorItem];
    item(window, @"Previous Tab", @"{", @"prev");
    item(window, @"Next Tab", @"}", @"next");
    item(window, @"Search Tabs", @"A", @"tabs");
    NSApp.windowsMenu = window;
}

- (void)send:(NSString *)name {
    if ([name isEqualToString:@"in"] || [name isEqualToString:@"out"] ||
        [name isEqualToString:@"reset"]) {
        if (!_selected) return;
        // Match the steps used by the shell's zoom buttons.
        static const int steps[] = {25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500};
        int current = (int)(_pages[@(_selected)].web.pageZoom * 100 + 0.5);
        int last = sizeof(steps) / sizeof(steps[0]) - 1;
        int target = 100;
        if ([name isEqualToString:@"in"]) {
            int i = 0;
            while (i < last && steps[i] <= current) i++;
            target = steps[i];
        } else if ([name isEqualToString:@"out"]) {
            int i = last;
            while (i > 0 && steps[i] >= current) i--;
            target = steps[i];
        }
        command(@{@"cmd": @"zoom", @"value": @(target / 100.0)});
    } else {
        command(@{@"cmd": name});
    }
}

- (void)lumaMenu:(NSMenuItem *)sender {
    [self send:sender.representedObject];
}

- (NSEvent *)filter:(NSEvent *)event {
    if (event.window != _window) return event;
    if (event.type != NSEventTypeKeyDown) {
        if (!NSIsEmptyRect(_popup) && ![_chrome containsPoint:
            [_chrome convertPoint:event.locationInWindow fromView:nil]]) [self send:@"dismiss"];
        return event;
    }
    NSEventModifierFlags modifiers = event.modifierFlags &
        (NSEventModifierFlagCommand | NSEventModifierFlagControl |
         NSEventModifierFlagOption | NSEventModifierFlagShift);
    if ((modifiers & ~NSEventModifierFlagShift) == NSEventModifierFlagControl && event.keyCode == 48) {
        [self send:(modifiers & NSEventModifierFlagShift) ? @"prev" : @"next"];
        return nil;
    }
    if (modifiers == NSEventModifierFlagCommand) {
        NSString *key = event.charactersIgnoringModifiers;
        if (key.length == 1 && [key characterAtIndex:0] >= '1' && [key characterAtIndex:0] <= '9') {
            command(@{@"cmd": @"number", @"id": @(key.integerValue - 1)});
            return nil;
        }
        if ([key isEqualToString:@"="]) {
            [self send:@"in"];
            return nil;
        }
    }
    return event;
}

- (void)layout {
    NSRect bounds = _window.contentView.bounds;
    _chrome.frame = bounds;
    _shell.frame = _chrome.bounds;
    [_chrome displayHeight:_height bar:_bar popup:_popup];
    _pages[@(_selected)].frame = NSMakeRect(0, 0, NSWidth(bounds), MAX(0, NSHeight(bounds) - _bar));
}

- (void)windowDidResize:(NSNotification *)notification {
    [self layout];
}

- (void)stop:(int)status {
    if (_stopped) return;
    _stopped = YES;
    _result = status;
    [NSApp stop:nil];
    // A timer or WebKit callback can stop the loop while AppKit is waiting
    // for an input event. Wake it explicitly so Rust can save and exit.
    [NSApp postEvent:[NSEvent otherEventWithType:NSEventTypeApplicationDefined
        location:NSZeroPoint modifierFlags:0 timestamp:0 windowNumber:0 context:nil
        subtype:0 data1:0 data2:0] atStart:YES];
}

- (void)windowWillClose:(NSNotification *)notification {
    [self stop:_testing ? 1 : 0];
}

- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    [self stop:_testing ? 1 : 0];
    return NSTerminateCancel;
}

- (void)webView:(WKWebView *)web decidePolicyForNavigationAction:(WKNavigationAction *)action
 decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    // loadHTMLString:baseURL:nil produces one main-frame about:blank load.
    BOOL allow = web == _shell && _booting && action.targetFrame.mainFrame &&
                 [action.request.URL.absoluteString isEqualToString:@"about:blank"];
    if (allow) _booting = NO;
    decide(allow ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}

- (void)userContentController:(WKUserContentController *)controller
      didReceiveScriptMessage:(WKScriptMessage *)message {
    if (!_stopped && message.webView == _shell && message.frameInfo.mainFrame &&
        [message.name isEqualToString:@"luma"] && [message.body isKindOfClass:NSString.class])
        luma_command([(NSString *)message.body UTF8String]);
}

- (void)webView:(WKWebView *)web didFailNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    NSLog(@"Luma interface failed to load: %@", error.localizedDescription);
    [self stop:1];
}
- (void)webView:(WKWebView *)web didFailProvisionalNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    [self webView:web didFailNavigation:navigation withError:error];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)web {
    NSLog(@"Luma interface process stopped");
    [self stop:1];
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    _pages = [NSMutableDictionary dictionary];
    _bar = 88;
    _store = _testing ? WKWebsiteDataStore.nonPersistentDataStore : WKWebsiteDataStore.defaultDataStore;
    NSWindowStyleMask style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                              NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable;
    _window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 1160, 740)
        styleMask:style backing:NSBackingStoreBuffered defer:NO];
    _window.releasedWhenClosed = NO;
    _window.tabbingMode = NSWindowTabbingModeDisallowed;
    _window.contentMinSize = NSMakeSize(640, 400);
    _window.collectionBehavior = NSWindowCollectionBehaviorFullScreenPrimary;
    _window.title = @"Luma";
    _window.delegate = self;

    WKWebViewConfiguration *config = [WKWebViewConfiguration new];
    config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
    config.preferences.javaScriptCanOpenWindowsAutomatically = NO;
    if (@available(macOS 14.0, *)) {
        if (_testing) config.preferences.inactiveSchedulingPolicy = WKInactiveSchedulingPolicyNone;
    }
    [config.userContentController addScriptMessageHandler:self name:@"luma"];
    _chrome = [[LumaChrome alloc] initWithFrame:_window.contentView.bounds];
    _chrome.wantsLayer = YES;
    _shell = [[WKWebView alloc] initWithFrame:_chrome.bounds configuration:config];
    _shell.navigationDelegate = self;
    if (@available(macOS 12.0, *)) _shell.underPageBackgroundColor = NSColor.clearColor;
    [_chrome addSubview:_shell];
    [_window.contentView addSubview:_chrome];
    [self layout];
    _booting = YES;
    [_shell loadHTMLString:_html baseURL:nil];
    _html = nil;
    if (_testing) {
        // The view has real geometry, but the window is never ordered on screen.
        _timer = [NSTimer scheduledTimerWithTimeInterval:45 repeats:NO block:^(NSTimer *timer) {
            NSLog(@"Luma interface self-test timed out");
            [self stop:1];
        }];
        return;
    }
    [self installMenu];
    _monitor = [NSEvent addLocalMonitorForEventsMatchingMask:
        NSEventMaskKeyDown | NSEventMaskLeftMouseDown | NSEventMaskRightMouseDown
        handler:^NSEvent *(NSEvent *event) { return [self filter:event]; }];
    [_window center];
    [_window makeKeyAndOrderFront:nil];
    if (@available(macOS 14.0, *)) [NSApp activate];
    else [NSApp activateIgnoringOtherApps:YES];
}

- (int)run:(NSString *)html testing:(BOOL)testing {
    _testing = testing;
    _html = html;
    _result = 1;
    [NSApplication sharedApplication];
    [NSApp setActivationPolicy:testing ? NSApplicationActivationPolicyAccessory :
                                        NSApplicationActivationPolicyRegular];
    NSApp.delegate = self;
    [NSApp run];
    [_timer invalidate];
    _timer = nil;
    if (_monitor) [NSEvent removeMonitor:_monitor];
    _monitor = nil;
    _window.delegate = nil;
    _shell.navigationDelegate = nil;
    [_shell.configuration.userContentController removeScriptMessageHandlerForName:@"luma"];
    [_shell stopLoading];
    for (LumaPage *page in _pages.allValues) [page close];
    [_window orderOut:nil];
    NSApp.delegate = nil;
    return _result;
}

- (void)perform:(NSString *)action tab:(uint64_t)tab value:(NSString *)value {
    if (_stopped) return;
    LumaPage *page = _pages[@(tab)];
    if ([action isEqualToString:@"eval"]) {
        [_shell evaluateJavaScript:value completionHandler:nil];
    } else if ([action isEqualToString:@"load"]) {
        NSURL *url = [NSURL URLWithString:value];
        if (!tab || !webURL(url)) return;
        if (!page) {
            page = [[LumaPage alloc] initWithID:tab store:_store];
            page.hidden = tab != _selected;
            _pages[@(tab)] = page;
            [_window.contentView addSubview:page positioned:NSWindowBelow relativeTo:_chrome];
            [self layout];
        }
        [page load:url];
    } else if ([action isEqualToString:@"select"]) {
        if (_selected != tab) {
            [_pages[@(_selected)] endFind];
            _pages[@(_selected)].hidden = YES;
        }
        _selected = tab;
        page.hidden = NO;
        [self layout];
    } else if ([action isEqualToString:@"close"]) {
        [page close];
        [_pages removeObjectForKey:@(tab)];
    } else if ([action isEqualToString:@"height"]) {
        _bar = tab == 120 ? 120 : 88;
        _height = value.doubleValue;
        [self layout];
    } else if ([action isEqualToString:@"panel"]) {
        int x, y, right, bottom;
        _popup = NSZeroRect;
        if (sscanf(value.UTF8String, "%d,%d,%d,%d", &x, &y, &right, &bottom) == 4)
            _popup = NSMakeRect(x, y, (CGFloat)right - x, (CGFloat)bottom - y);
        [self layout];
    } else if ([action isEqualToString:@"title"]) {
        _window.title = value;
    } else if ([action isEqualToString:@"focus"]) {
        if (!_testing) [_window makeFirstResponder:tab ? page.web : _shell];
    } else if ([action isEqualToString:@"findNext"] || [action isEqualToString:@"findPrevious"]) {
        if (tab == _selected) [page find:value backwards:[action isEqualToString:@"findPrevious"]];
    } else if ([action isEqualToString:@"endFind"]) {
        [page endFind];
    } else if ([action isEqualToString:@"print"]) {
        if (_testing || !page || tab != _selected || page.hidden || page.web.hidden ||
            _window.attachedSheet || !webURL(page.web.URL)) return;
        NSPrintInfo *info = [NSPrintInfo.sharedPrintInfo copy];
        info.horizontalPagination = NSPrintingPaginationModeFit;
        info.verticallyCentered = NO;
        NSPrintOperation *job = [page.web printOperationWithPrintInfo:info];
        job.showsPrintPanel = YES;
        [job runOperationModalForWindow:_window delegate:nil didRunSelector:NULL contextInfo:NULL];
    } else if ([action isEqualToString:@"back"]) {
        [page.web goBack];
    } else if ([action isEqualToString:@"forward"]) {
        [page.web goForward];
    } else if ([action isEqualToString:@"reload"]) {
        [page reload];
    } else if ([action isEqualToString:@"stop"]) {
        [page.web stopLoading];
    } else if ([action isEqualToString:@"zoom"]) {
        page.web.pageZoom = MAX(0.25, MIN(value.doubleValue, 5));
    } else if ([action isEqualToString:@"fullscreen"] && !_testing) {
        [_window toggleFullScreen:nil];
    } else if ([action isEqualToString:@"quit"]) {
        [self stop:_testing ? 1 : 0];
    } else if ([action isEqualToString:@"finish"] && _testing) {
        [self stop:[value isEqualToString:@"ok"] ? 0 : 1];
    }
}
@end

static LumaApp *application;

int luma_run(const char *html, const char *locale, int test) {
    @autoreleasepool {
        (void)locale; // The Rust shell supplies its own translations.
        application = [LumaApp new];
        int status = [application run:[NSString stringWithUTF8String:html] testing:test != 0];
        application = nil;
        return status;
    }
}

void luma_native(const char *action, uint64_t tab, const char *value) {
    [application perform:[NSString stringWithUTF8String:action] tab:tab
                   value:[NSString stringWithUTF8String:value ?: ""]];
}
