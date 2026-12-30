#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <WebKit/WebKit.h>
#import <WebKit/WKDownload.h>
#import <WebKit/WKDownloadDelegate.h>
#include <dispatch/dispatch.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/stdio.h>
#include <unistd.h>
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

// A suggestion is a display name, never a path. Show the full extension and
// reject invisible direction overrides, path separators and hidden names.
static BOOL validDownloadName(NSString *name) {
    if (!name.length || [name hasPrefix:@"."] || [name lengthOfBytesUsingEncoding:NSUTF8StringEncoding] > 255)
        return NO;
    NSString *trimmed = [name stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    if (![trimmed isEqualToString:name]) return NO;
    NSCharacterSet *unsafe = [NSCharacterSet characterSetWithCharactersInString:
        @"/\\:\u061c\u200e\u200f\u2028\u2029\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"];
    return [name rangeOfCharacterFromSet:unsafe].location == NSNotFound &&
           [name rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location == NSNotFound;
}

// Keep a descriptor for the selected directory and a private staging directory
// on that volume. WebKit requires a destination that does not already exist.
@interface LumaTransfer : NSObject
@property(nonatomic) uint64_t number;
@property(nonatomic, strong) WKDownload *download;
@property(nonatomic, copy) NSString *name;
@property(nonatomic, strong) NSURL *destination;
@property(nonatomic) int64_t received;
@property(nonatomic) int64_t total;
- (NSURL *)stage:(NSURL *)url;
- (BOOL)publish;
- (void)cleanup;
- (void)emit:(NSString *)state;
@end

@implementation LumaTransfer {
    int _directory, _stage;
    NSString *_folder;
}
- (instancetype)init {
    if (!(self = [super init])) return nil;
    _directory = _stage = -1;
    _name = @"Download";
    return self;
}
- (NSURL *)stage:(NSURL *)url {
    if (_directory >= 0 || !url.isFileURL || !validDownloadName(url.lastPathComponent)) return nil;
    NSURL *parent = url.URLByDeletingLastPathComponent;
    _directory = open(parent.fileSystemRepresentation, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (_directory < 0) return nil;
    NSString *folder = [@".luma-" stringByAppendingString:NSUUID.UUID.UUIDString];
    if (mkdirat(_directory, folder.fileSystemRepresentation, 0700) != 0) return nil;
    _folder = folder;
    _stage = openat(_directory, folder.fileSystemRepresentation,
                    O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (_stage < 0) return nil;
    _destination = url;
    _name = url.lastPathComponent;
    return [[parent URLByAppendingPathComponent:folder isDirectory:YES]
            URLByAppendingPathComponent:@"payload" isDirectory:NO];
}
- (BOOL)publish {
    if (_stage < 0 || !_destination) return NO;
    int file = openat(_stage, "payload", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (file < 0) return NO;
    struct stat info, entry;
    BOOL valid = fstat(file, &info) == 0 && S_ISREG(info.st_mode) &&
                 info.st_nlink == 1 && fchmod(file, 0600) == 0 &&
                 fstatat(_stage, "payload", &entry, AT_SYMLINK_NOFOLLOW) == 0 &&
                 entry.st_dev == info.st_dev && entry.st_ino == info.st_ino;
    // A second process could have created the chosen file since the sheet
    // closed. Never replace it. Renaming also preserves quarantine metadata.
    BOOL moved = valid && renameatx_np(_stage, "payload", _directory,
                                      _name.fileSystemRepresentation, RENAME_EXCL) == 0;
    close(file);
    if (!moved) return NO;
    _received = _total = info.st_size;
    return YES;
}
- (void)cleanup {
    if (_stage >= 0) {
        unlinkat(_stage, "payload", 0);
        close(_stage);
        _stage = -1;
    }
    if (_directory >= 0) {
        if (_folder) unlinkat(_directory, _folder.fileSystemRepresentation, AT_REMOVEDIR);
        close(_directory);
        _directory = -1;
    }
}
- (void)emit:(NSString *)state {
    command(@{@"cmd": @"downloadEvent", @"id": @(_number), @"name": _name,
              @"state": state, @"received": @(_received), @"total": @(_total)});
}
@end

// Exercise the race between choosing a new filename and completing a download.
// The caller supplies an empty, private directory created for --self-test.
static BOOL checkDownloadCollision(NSURL *directory) {
    if (validDownloadName(@"../escape") || validDownloadName(@"a\\b") ||
        validDownloadName(@"report\u202egpj.exe")) return NO;
    LumaTransfer *job = [LumaTransfer new];
    NSURL *target = [directory URLByAppendingPathComponent:@"existing.txt"];
    NSURL *partial = [job stage:target];
    NSData *original = [@"original" dataUsingEncoding:NSUTF8StringEncoding];
    NSData *incoming = [@"incoming" dataUsingEncoding:NSUTF8StringEncoding];
    BOOL created = partial && [incoming writeToURL:partial options:NSDataWritingWithoutOverwriting error:nil] &&
                   [original writeToURL:target options:NSDataWritingWithoutOverwriting error:nil];
    BOOL safe = created && ![job publish] && [[NSData dataWithContentsOfURL:target] isEqualToData:original];
    [job cleanup];
    if (created) unlink(target.fileSystemRepresentation);
    return safe;
}

// Downloads belong to the window, so closing the source tab after choosing
// a file does not discard the transfer. Only this object keeps local URLs.
@interface LumaDownloads : NSObject <WKDownloadDelegate, NSOpenSavePanelDelegate>
@property(nonatomic, readonly) BOOL testPassed;
- (instancetype)initWithWindow:(NSWindow *)window testing:(BOOL)testing;
- (void)useTestOrigin:(NSURL *)url;
- (BOOL)allows:(NSURL *)url;
- (void)start:(WKDownload *)download fromURL:(NSURL *)url;
- (void)cancel:(uint64_t)number;
- (void)reveal:(uint64_t)number;
- (void)forget:(uint64_t)number;
- (void)shutdown;
@end

@implementation LumaDownloads {
    __weak NSWindow *_window;
    NSMutableDictionary<NSNumber *, LumaTransfer *> *_active;
    NSMutableSet<LumaTransfer *> *_cancelling;
    NSMutableDictionary<NSNumber *, NSURL *> *_saved;
    NSMutableArray<NSNumber *> *_completed;
    uint64_t _next;
    NSTimer *_timer;
    NSSavePanel *_panel;
    LumaTransfer *_choosing;
    void (^_decision)(NSURL *);
    BOOL _stopped, _testing;
    NSURL *_testURL, *_testDirectory;
}
- (instancetype)initWithWindow:(NSWindow *)window testing:(BOOL)testing {
    if (!(self = [super init])) return nil;
    _window = window;
    _testing = testing;
    _active = [NSMutableDictionary dictionary];
    _cancelling = [NSMutableSet set];
    _saved = [NSMutableDictionary dictionary];
    _completed = [NSMutableArray array];
    return self;
}
- (void)useTestOrigin:(NSURL *)url {
    if (_testing && !_testURL && [url.scheme isEqualToString:@"http"] &&
        [url.host isEqualToString:@"127.0.0.1"] && url.port.intValue > 0 &&
        [url.path isEqualToString:@"/"] && !url.query && !url.fragment)
        _testURL = [url URLByAppendingPathComponent:@"download" isDirectory:NO];
}
- (BOOL)allows:(NSURL *)url {
    if (_stopped || !_window || _window.attachedSheet || _choosing || !webURL(url)) return NO;
    if (_testing) return !_testPassed && [url isEqual:_testURL];
    return _window.isKeyWindow && !NSApp.modalWindow;
}
- (BOOL)removeTestDirectory {
    if (!_testDirectory) return YES;
    NSURL *output = [_testDirectory URLByAppendingPathComponent:@"luma-test.txt"];
    if (unlink(output.fileSystemRepresentation) != 0 && errno != ENOENT) return NO;
    if (rmdir(_testDirectory.fileSystemRepresentation) != 0) return NO;
    _testDirectory = nil;
    return YES;
}
- (LumaTransfer *)transfer:(WKDownload *)download {
    for (LumaTransfer *job in _active.allValues)
        if (job.download == download) return job;
    return nil;
}
- (void)start:(WKDownload *)download fromURL:(NSURL *)url {
    if (_next >= 9007199254740991ULL || ![self allows:url] ||
        (download.originalRequest && ![self allows:download.originalRequest.URL])) {
        [download cancel:nil];
        return;
    }
    LumaTransfer *job = [LumaTransfer new];
    job.number = ++_next;
    job.download = download;
    _active[@(job.number)] = job;
    download.delegate = self;
}
- (void)progress {
    for (LumaTransfer *job in _active.allValues) {
        if (!job.destination || !_active[@(job.number)]) continue;
        NSProgress *progress = job.download.progress;
        int64_t received = MAX(job.received, progress.completedUnitCount);
        int64_t total = progress.totalUnitCount > 0 ? progress.totalUnitCount : job.total;
        if (received == job.received && total == job.total) continue;
        job.received = received;
        job.total = total;
        [job emit:@"active"];
    }
}
- (void)finish:(LumaTransfer *)job state:(NSString *)state cancel:(BOOL)cancel {
    if (!job || !_active[@(job.number)]) return;
    [_active removeObjectForKey:@(job.number)];
    if (!_active.count) {
        [_timer invalidate];
        _timer = nil;
    }
    if (job == _choosing) {
        void (^decide)(NSURL *) = _decision;
        _decision = nil;
        _choosing = nil;
        _panel.delegate = nil;
        [_panel cancel:nil];
        _panel = nil;
        decide(nil);
    } else if (cancel && job.destination && !_stopped) {
        // Wait until WebKit has stopped writing. On quit, shutdown also
        // cleans pending cancellations before the application loop exits.
        [_cancelling addObject:job];
        __weak LumaDownloads *owner = self;
        __weak LumaTransfer *pending = job;
        [job.download cancel:^(NSData *unused) {
            LumaTransfer *transfer = pending;
            if (!transfer) return;
            [transfer cleanup];
            LumaDownloads *manager = owner;
            if (manager) [manager->_cancelling removeObject:transfer];
        }];
    } else if (cancel) {
        [job.download cancel:nil];
    }
    if (![_cancelling containsObject:job]) [job cleanup];
    if (!_stopped) [job emit:state];
}
- (void)cancel:(uint64_t)number {
    [self finish:_active[@(number)] state:@"cancelled" cancel:YES];
}
- (void)reveal:(uint64_t)number {
    if (_testing || _stopped) return;
    NSURL *url = _saved[@(number)].filePathURL;
    struct stat info;
    if (url && lstat(url.fileSystemRepresentation, &info) == 0 && S_ISREG(info.st_mode))
        [NSWorkspace.sharedWorkspace activateFileViewerSelectingURLs:@[url]];
}
- (void)forget:(uint64_t)number {
    [_saved removeObjectForKey:@(number)];
    [_completed removeObject:@(number)];
}
- (void)shutdown {
    _stopped = YES;
    for (NSNumber *number in _active.allKeys) [self cancel:number.unsignedLongLongValue];
    for (LumaTransfer *job in _cancelling) [job cleanup];
    [_cancelling removeAllObjects];
    [_saved removeAllObjects];
    [_completed removeAllObjects];
    [self removeTestDirectory];
}
- (BOOL)available:(NSURL *)url {
    if (!url.isFileURL || !url.path.isAbsolutePath || !validDownloadName(url.lastPathComponent)) return NO;
    struct stat info;
    if (lstat(url.fileSystemRepresentation, &info) == 0 || errno != ENOENT) return NO;
    NSString *path = url.URLByStandardizingPath.path;
    for (LumaTransfer *job in _active.allValues) {
        if (job.destination &&
            [job.destination.URLByStandardizingPath.path caseInsensitiveCompare:path] == NSOrderedSame)
            return NO;
    }
    return YES;
}
- (BOOL)panel:(id)sender validateURL:(NSURL *)url error:(NSError **)error {
    if ([self available:url]) return YES;
    if (error) *error = [NSError errorWithDomain:@"LumaDownloads" code:1 userInfo:@{
        NSLocalizedDescriptionKey: @"Choose a new filename. Luma cannot replace an existing file or another download."
    }];
    return NO;
}
- (void)download:(WKDownload *)download willPerformHTTPRedirection:(NSHTTPURLResponse *)response
      newRequest:(NSURLRequest *)request decisionHandler:(void (^)(WKDownloadRedirectPolicy))decide {
    BOOL allowed = !_testing && [self transfer:download] && webURL(request.URL);
    if (!allowed) [self finish:[self transfer:download] state:@"error" cancel:NO];
    decide(allowed ? WKDownloadRedirectPolicyAllow : WKDownloadRedirectPolicyCancel);
}
- (void)choose:(NSURL *)url forTransfer:(LumaTransfer *)job reply:(void (^)(NSURL *))reply {
    NSURL *partial = [self available:url] ? [job stage:url] : nil;
    if (!partial) {
        [self finish:job state:url ? @"error" : @"cancelled" cancel:NO];
        reply(nil);
        return;
    }
    if (!_timer) {
        __weak LumaDownloads *owner = self;
        _timer = [NSTimer scheduledTimerWithTimeInterval:0.25 repeats:YES
            block:^(NSTimer *timer) { [owner progress]; }];
    }
    reply(partial);
    if (_active[@(job.number)]) [job emit:@"active"];
}
- (void)download:(WKDownload *)download decideDestinationUsingResponse:(NSURLResponse *)response
 suggestedFilename:(NSString *)suggestion completionHandler:(void (^)(NSURL *))decide {
    LumaTransfer *job = [self transfer:download];
    NSHTTPURLResponse *http = [response isKindOfClass:NSHTTPURLResponse.class] ?
                              (NSHTTPURLResponse *)response : nil;
    if (!job || ![self allows:response.URL] || http.statusCode < 200 || http.statusCode >= 300) {
        [self finish:job state:@"error" cancel:NO];
        decide(nil);
        return;
    }
    if (validDownloadName(suggestion)) job.name = suggestion;
    job.total = MAX(0, response.expectedContentLength);
    if (_testing) {
        // Only the exact loopback fixture can reach this branch. The URL
        // and suggested name never supply any part of the output path.
        NSURL *root = [NSURL fileURLWithPath:NSTemporaryDirectory() isDirectory:YES];
        NSString *folder = [@"luma-test-" stringByAppendingString:NSUUID.UUID.UUIDString];
        NSURL *directory = [root URLByAppendingPathComponent:folder isDirectory:YES];
        if (!_testDirectory && mkdir(directory.fileSystemRepresentation, 0700) == 0) {
            _testDirectory = directory;
            if (checkDownloadCollision(directory)) {
                [self choose:[directory URLByAppendingPathComponent:@"luma-test.txt"]
                 forTransfer:job reply:decide];
                return;
            }
        }
        [self finish:job state:@"error" cancel:NO];
        decide(nil);
        return;
    }
    _choosing = job;
    _decision = [decide copy];
    _panel = NSSavePanel.savePanel;
    _panel.delegate = self;
    _panel.canCreateDirectories = YES;
    _panel.extensionHidden = NO;
    _panel.canSelectHiddenExtension = NO;
    _panel.showsTagField = NO;
    _panel.nameFieldStringValue = job.name;
    _panel.message = @"Choose a new file for this download.";
    [_panel beginSheetModalForWindow:_window completionHandler:^(NSModalResponse result) {
        if (self->_choosing != job) return;
        NSURL *url = result == NSModalResponseOK ? self->_panel.URL : nil;
        void (^reply)(NSURL *) = self->_decision;
        self->_decision = nil;
        self->_choosing = nil;
        self->_panel.delegate = nil;
        self->_panel = nil;
        [self choose:url forTransfer:job reply:reply];
    }];
}
- (void)downloadDidFinish:(WKDownload *)download {
    LumaTransfer *job = [self transfer:download];
    if (!job) return;
    BOOL saved = [job publish];
    if (_testing) {
        NSData *expected = [@"Luma download test\n" dataUsingEncoding:NSUTF8StringEncoding];
        BOOL matches = saved && job.received == (int64_t)expected.length &&
                       [[NSData dataWithContentsOfURL:job.destination] isEqualToData:expected];
        [job cleanup];
        _testPassed = [self removeTestDirectory] && matches;
        saved = _testPassed;
    } else if (saved) {
        _saved[@(job.number)] = job.destination.fileReferenceURL;
        [_completed addObject:@(job.number)];
        if (_completed.count > 100) [self forget:_completed.firstObject.unsignedLongLongValue];
    }
    [self finish:job state:saved ? @"done" : @"error" cancel:NO];
}
- (void)download:(WKDownload *)download didFailWithError:(NSError *)error resumeData:(NSData *)data {
    BOOL cancelled = [error.domain isEqualToString:NSURLErrorDomain] && error.code == NSURLErrorCancelled;
    [self finish:[self transfer:download] state:cancelled ? @"cancelled" : @"error" cancel:NO];
}
@end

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

// Only a direct request created by Luma can be repeated after failure. Error
// metadata can veto a mismatch but must never provide the destination.
static BOOL canReloadFailedRequest(NSURLRequest *request, NSError *error) {
    if (![request.HTTPMethod isEqualToString:@"GET"] || !webURL(request.URL) ||
        ![error.domain isEqualToString:NSURLErrorDomain]) return NO;
    NSURL *failed = error.userInfo[NSURLErrorFailingURLErrorKey];
    if (failed && (!webURL(failed) ||
        ![failed.absoluteString isEqualToString:request.URL.absoluteString])) return NO;
    switch (error.code) {
        case NSURLErrorTimedOut:
        case NSURLErrorCannotFindHost:
        case NSURLErrorCannotConnectToHost:
        case NSURLErrorNetworkConnectionLost:
        case NSURLErrorDNSLookupFailed:
        case NSURLErrorNotConnectedToInternet:
            return YES;
        default:
            return NO;
    }
}

static BOOL checkFailedReload(void) {
    NSURL *url = [NSURL URLWithString:@"https://example.invalid/"];
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url];
    NSDictionary *info = @{NSURLErrorFailingURLErrorKey: url};
    NSError *timeout = [NSError errorWithDomain:NSURLErrorDomain code:NSURLErrorTimedOut userInfo:info];
    NSError *tls = [NSError errorWithDomain:NSURLErrorDomain code:NSURLErrorSecureConnectionFailed userInfo:info];
    if (!canReloadFailedRequest(request, timeout) || canReloadFailedRequest(nil, timeout) ||
        canReloadFailedRequest(request, tls)) return NO;
    request.HTTPMethod = @"POST";
    if (canReloadFailedRequest(request, timeout)) return NO;
    request.HTTPMethod = @"GET";
    request.URL = [url URLByAppendingPathComponent:@"another"];
    return !canReloadFailedRequest(request, timeout);
}

// Each tab owns its navigation delegate and observations for exactly as long
// as it remains in the tab list, including while it is in the background.
@interface LumaPage : NSView <WKNavigationDelegate, WKUIDelegate>
@property(nonatomic, strong, readonly) WKWebView *web;
@property(nonatomic, weak) LumaDownloads *downloads;
- (instancetype)initWithID:(uint64_t)tab store:(WKWebsiteDataStore *)store;
- (void)load:(NSURL *)url;
- (BOOL)retry:(uint64_t)ticket;
- (void)reload;
- (void)reloadBypassingCache;
- (void)find:(NSString *)query backwards:(BOOL)backwards;
- (void)endFind;
- (BOOL)canUnload:(NSString *)expectedURL;
- (BOOL)canTraverseHistory;
- (void)close;
@end

@implementation LumaPage {
    uint64_t _tab;
    uint64_t _retry;
    NSURL *_requested;
    NSURLRequest *_directRequest;
    WKNavigation *_navigation;
    WKNavigation *_downloadNavigation;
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

- (BOOL)canUnload:(NSString *)expectedURL {
    return _tab && self.hidden && !_navigation && !_requested && !_error && !_web.loading &&
           webURL(_web.URL) && [_web.URL.absoluteString isEqualToString:expectedURL];
}

- (BOOL)canTraverseHistory {
    // A failed provisional load may leave the previous document in WebKit.
    return _tab && !self.hidden && !_web.hidden && !_navigation && !_requested &&
           !_downloadNavigation && !_error && !_web.loading && webURL(_web.URL) &&
           [_web.URL.absoluteString isEqualToString:_web.backForwardList.currentItem.URL.absoluteString];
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
    NSString *title = _error && !_navigation ? _error.stringValue : (_requested ? @"" : _web.title);
    BOOL busy = !visited && (_navigation || (!_error && _web.loading));
    luma_page(_tab, url.absoluteString.UTF8String, title.UTF8String ?: "",
              busy, _web.canGoBack, _web.canGoForward, visited,
              _error && _directRequest && !busy && !visited ? _retry : 0);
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

- (void)load:(NSURL *)url bypassingCache:(BOOL)bypass {
    if (!webURL(url)) return;
    _retry = 0;
    [self invalidateFind];
    _requested = url;
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url];
    if (bypass) request.cachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
    _directRequest = nil;
    _navigation = [_web loadRequest:request];
    if (_navigation) _directRequest = [request copy];
    else [self failed:nil error:nil];
}

- (void)load:(NSURL *)url {
    [self load:url bypassingCache:NO];
}

- (BOOL)retry:(uint64_t)ticket {
    if (!_tab || self.hidden || !_error || !_web.hidden || _web.loading || _navigation ||
        !_retry || ticket != _retry ||
        ![_directRequest.HTTPMethod isEqualToString:@"GET"] ||
        ![_directRequest.URL.absoluteString isEqualToString:_requested.absoluteString]) return NO;
    [self load:_directRequest.URL];
    return _navigation != nil;
}

- (void)reload {
    if (_error) {
        if (!_navigation && _directRequest) [self load:_directRequest.URL];
    } else [_web reload];
}

- (void)reloadBypassingCache {
    if (_error) {
        // A failed provisional load can leave an older document in the web view.
        if (!_navigation && _directRequest) [self load:_directRequest.URL bypassingCache:YES];
    } else if (webURL(_web.URL)) {
        [_web reloadFromOrigin];
    }
}

- (void)openLink:(WKNavigationAction *)action {
    NSURL *url = action.request.URL;
    if (!self.hidden && _tab && action.navigationType == WKNavigationTypeLinkActivated &&
        webURL(url) && [action.request.HTTPMethod isEqualToString:@"GET"]) {
        command(@{@"cmd": @"open", @"url": url.absoluteString});
    }
}

- (BOOL)canDownload:(NSURL *)url {
    return _tab && !self.hidden && [_downloads allows:url];
}

- (void)acceptDownload:(WKDownload *)download fromURL:(NSURL *)url {
    if ([self canDownload:url]) [_downloads start:download fromURL:url];
    else [download cancel:nil];
}

- (void)webView:(WKWebView *)web decidePolicyForNavigationAction:(WKNavigationAction *)action
 decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    if (_directRequest && action.targetFrame.mainFrame && (action.shouldPerformDownload ||
        ![action.request.HTTPMethod isEqualToString:@"GET"] ||
        ![action.request.URL.absoluteString isEqualToString:_directRequest.URL.absoluteString]))
        _directRequest = nil;
    if (action.shouldPerformDownload) {
        BOOL allow = [self canDownload:action.request.URL] && action.sourceFrame.mainFrame &&
                     action.navigationType == WKNavigationTypeLinkActivated;
        decide(allow ? WKNavigationActionPolicyDownload : WKNavigationActionPolicyCancel);
        return;
    }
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
    if (!webURL(response.response.URL)) {
        decide(WKNavigationResponsePolicyCancel);
        return;
    }
    NSHTTPURLResponse *http = [response.response isKindOfClass:NSHTTPURLResponse.class] ?
                              (NSHTTPURLResponse *)response.response : nil;
    NSString *header = [http valueForHTTPHeaderField:@"Content-Disposition"];
    NSString *mode = [[header componentsSeparatedByString:@";"].firstObject
                       stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceCharacterSet];
    if (response.canShowMIMEType && ![mode.lowercaseString isEqualToString:@"attachment"]) {
        decide(WKNavigationResponsePolicyAllow);
        return;
    }
    BOOL allow = response.forMainFrame && [self canDownload:response.response.URL] &&
                 http.statusCode >= 200 && http.statusCode < 300;
    if (allow) _downloadNavigation = _navigation;
    decide(allow ? WKNavigationResponsePolicyDownload : WKNavigationResponsePolicyCancel);
}

- (void)webView:(WKWebView *)web navigationAction:(WKNavigationAction *)action
 didBecomeDownload:(WKDownload *)download {
    [self acceptDownload:download fromURL:action.request.URL];
}

// Handing a response to WKDownload interrupts the provisional navigation.
// Keep the previous document and never mark the attachment as a visit.
- (void)restoreAfterDownload {
    _downloadNavigation = nil;
    _directRequest = nil;
    _navigation = nil;
    _requested = nil;
    if (webURL(_web.URL)) [self report:NO];
    else if (_tab) luma_page(_tab, "", "", 0, _web.canGoBack, _web.canGoForward, 0, 0);
}

- (void)webView:(WKWebView *)web navigationResponse:(WKNavigationResponse *)response
 didBecomeDownload:(WKDownload *)download {
    if (_downloadNavigation && _downloadNavigation == _navigation) [self restoreAfterDownload];
    [self acceptDownload:download fromURL:response.response.URL];
}

- (void)webView:(WKWebView *)web didStartProvisionalNavigation:(WKNavigation *)navigation {
    [self invalidateFind];
    _retry = 0;
    _downloadNavigation = nil;
    if (!navigation || navigation != _navigation) _directRequest = nil;
    _navigation = navigation;
    if (!_directRequest && webURL(web.URL)) _requested = web.URL;
    [self report:NO];
}

- (void)webView:(WKWebView *)web didReceiveServerRedirectForProvisionalNavigation:(WKNavigation *)navigation {
    if (navigation && navigation != _navigation) return;
    _directRequest = nil;
    if (webURL(web.URL)) _requested = web.URL;
}

- (void)webView:(WKWebView *)web didCommitNavigation:(WKNavigation *)navigation {
    if (navigation != _navigation) return;
    [self invalidateFind];
    [_error removeFromSuperview];
    _error = nil;
    _web.hidden = NO;
    _requested = nil;
    [self report:NO];
}

- (void)webView:(WKWebView *)web didFinishNavigation:(WKNavigation *)navigation {
    if (navigation != _navigation) return;
    if (_downloadNavigation && navigation == _downloadNavigation) {
        [self restoreAfterDownload];
        return;
    }
    _directRequest = nil;
    _navigation = nil;
    _requested = nil;
    [self report:YES];
}

- (void)failed:(WKNavigation *)navigation error:(NSError *)error {
    if (navigation && navigation != _navigation) return;
    if (_downloadNavigation && navigation == _downloadNavigation) {
        [self restoreAfterDownload];
        return;
    }
    [self invalidateFind];
    if (!navigation || !canReloadFailedRequest(_directRequest, error)) _directRequest = nil;
    static uint64_t nextTicket;
    _retry = _directRequest ? ++nextTicket : 0;
    _navigation = nil;
    if ([error.domain isEqualToString:NSURLErrorDomain] && error.code == NSURLErrorCancelled) {
        if (webURL(_web.URL) && !_error) _requested = nil;
        if (_error) _error.stringValue = @"Could not load this page.";
    } else {
        // Never leave the previous document visible under a failed address.
        if (_directRequest) _requested = _directRequest.URL;
        if (!_requested) _requested = _web.URL;
        _web.hidden = YES;
        if (!_error) {
            _error = [NSTextField labelWithString:@""];
            _error.alignment = NSTextAlignmentCenter;
            _error.autoresizingMask = NSViewWidthSizable | NSViewMinYMargin | NSViewMaxYMargin;
            _error.frame = NSMakeRect(0, NSMidY(self.bounds) - 12, NSWidth(self.bounds), 24);
            [self addSubview:_error];
        }
        _error.stringValue = _directRequest ? @"Could not load this page. Try reloading."
                                            : @"Could not load this page.";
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
- (int)chooseBookmarks:(BOOL)saving path:(char **)path;
- (BOOL)unload:(uint64_t)tab expectedURL:(NSString *)expectedURL;
- (BOOL)retryTab:(uint64_t)tab ticket:(uint64_t)ticket;
- (WKWebView *)historyViewForTab:(uint64_t)tab offset:(int)offset;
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
    NSSavePanel *_bookmarkPanel;
    LumaChrome *_chrome;
    WKWebView *_shell;
    WKWebsiteDataStore *_store;
    NSMutableDictionary<NSNumber *, LumaPage *> *_pages;
    LumaDownloads *_downloads;
    uint64_t _selected;
    CGFloat _height, _bar;
    NSRect _popup;
    NSString *_html;
    NSTimer *_timer;
    NSString *_testStep;
    NSTimeInterval _lastProgress;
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
    item(view, @"Reload Without Cache", @"R", @"reloadBypass");
    item(view, @"Stop Loading", @".", @"stop");
    item(view, @"Show Bookmarks Bar", @"B", @"toggleBar");
    [view addItem:NSMenuItem.separatorItem];
    item(view, @"Focus Toolbar", @"", @"focusToolbar");
    item(view, @"Focus Menu Button", @"", @"focusMenu");
    item(view, @"Focus Page", @"", @"focusContent");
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
    item(go, @"Home", @"h", @"goHome").keyEquivalentModifierMask =
        NSEventModifierFlagCommand | NSEventModifierFlagShift;
    [go addItem:NSMenuItem.separatorItem];
    item(go, @"Show History", @"y", @"history");
    item(go, @"Downloads", @"j", @"downloads").keyEquivalentModifierMask =
        NSEventModifierFlagCommand | NSEventModifierFlagShift;
    item(go, @"Toggle Bookmark", @"d", @"star");
    item(go, @"Bookmark All Tabs…", @"d", @"bookmarkAll").keyEquivalentModifierMask =
        NSEventModifierFlagCommand | NSEventModifierFlagShift;
    item(go, @"Show Bookmarks", @"O", @"stars");

    NSMenu *window = submenu(@"Window");
    item(window, @"Minimize", @"m", @"performMiniaturize:");
    item(window, @"Zoom", @"", @"performZoom:");
    [window addItem:NSMenuItem.separatorItem];
    item(window, @"Previous Tab", @"{", @"prev");
    item(window, @"Next Tab", @"}", @"next");
    item(window, @"Move Tab Left", @"", @"moveLeft");
    item(window, @"Move Tab Right", @"", @"moveRight");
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
    if (!_bookmarkPanel) [self send:sender.representedObject];
}

- (NSEvent *)filter:(NSEvent *)event {
    if (_bookmarkPanel || event.window != _window) return event;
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
    [_bookmarkPanel cancel:nil];
    [_downloads shutdown];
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
        [message.name isEqualToString:@"luma"] && [message.body isKindOfClass:NSString.class]) {
        NSString *body = message.body;
        if (_testing && [body hasPrefix:@"{\"cmd\":\"testStep\""]) {
            id step = [NSJSONSerialization JSONObjectWithData:[body dataUsingEncoding:NSUTF8StringEncoding]
                                                      options:0 error:NULL];
            if ([step isKindOfClass:NSDictionary.class] && [step[@"cmd"] isEqual:@"testStep"] &&
                [step[@"label"] isKindOfClass:NSString.class] && [step[@"label"] length] <= 120) {
                _testStep = [step[@"label"] copy];
                _lastProgress = NSProcessInfo.processInfo.systemUptime;
                return;
            }
        }
        luma_command(body.UTF8String);
    }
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
    _downloads = [[LumaDownloads alloc] initWithWindow:_window testing:_testing];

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
        // Keep the stall limit independent of the number of checks in a run.
        NSTimeInterval started = NSProcessInfo.processInfo.systemUptime;
        _lastProgress = started;
        _testStep = @"loading interface";
        _timer = [NSTimer scheduledTimerWithTimeInterval:1 repeats:YES block:^(NSTimer *timer) {
            NSTimeInterval now = NSProcessInfo.processInfo.systemUptime;
            if (now - self->_lastProgress < 45 && now - started < 120) return;
            NSLog(@"Luma interface self-test timed out at %@ after %.1f s", self->_testStep, now - started);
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
    [_downloads shutdown];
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

- (int)chooseBookmarks:(BOOL)saving path:(char **)path {
    if (_testing || _stopped || !_window.isVisible || _window.attachedSheet ||
        _bookmarkPanel || NSApp.modalWindow) return -1;
    NSSavePanel *panel;
    if (saving) {
        panel = NSSavePanel.savePanel;
        panel.message = @"Export bookmarks to a new HTML file.";
        panel.nameFieldStringValue = @"Luma Bookmarks.html";
        panel.canCreateDirectories = YES;
        panel.extensionHidden = NO;
        panel.canSelectHiddenExtension = NO;
        panel.showsTagField = NO;
    } else {
        NSOpenPanel *open = NSOpenPanel.openPanel;
        open.message = @"Import bookmarks from an HTML file.";
        open.canChooseFiles = YES;
        open.canChooseDirectories = NO;
        open.allowsMultipleSelection = NO;
        open.canDownloadUbiquitousContents = NO;
        panel = open;
    }
    panel.allowedContentTypes = @[UTTypeHTML];
    panel.allowsOtherFileTypes = NO;
    // AppKit can process shutdown and WebKit callbacks during the modal loop.
    _bookmarkPanel = panel;
    NSModalResponse result = [panel runModal];
    _bookmarkPanel = nil;
    if (result == NSModalResponseCancel) return 0;
    if (_stopped || result != NSModalResponseOK) return -1;
    NSURL *url = panel.URL;
    if (!url.isFileURL || !url.path.isAbsolutePath || url.hasDirectoryPath ||
        (url.host.length && ![url.host.lowercaseString isEqualToString:@"localhost"])) return -1;
    NSString *ext = url.pathExtension.lowercaseString;
    if (![ext isEqualToString:@"html"] && ![ext isEqualToString:@"htm"]) return -1;
    const char *file = url.fileSystemRepresentation;
    *path = file ? strdup(file) : NULL;
    return *path ? 1 : -1;
}

- (BOOL)unload:(uint64_t)tab expectedURL:(NSString *)expectedURL {
    LumaPage *page = _pages[@(tab)];
    if (_stopped || tab == _selected || ![page canUnload:expectedURL]) return NO;
    [page close];
    [_pages removeObjectForKey:@(tab)];
    return YES;
}

- (BOOL)retryTab:(uint64_t)tab ticket:(uint64_t)ticket {
    if (_stopped || !tab || tab != _selected) return NO;
    LumaPage *page = _pages[@(tab)];
    return [page retry:ticket];
}

- (WKWebView *)historyViewForTab:(uint64_t)tab offset:(int)offset {
    if (_stopped || !tab || tab != _selected || offset < -12 || offset > 12) return nil;
    LumaPage *page = _pages[@(tab)];
    return [page canTraverseHistory] ? page.web : nil;
}

- (void)perform:(NSString *)action tab:(uint64_t)tab value:(NSString *)value {
    if (_stopped) return;
    LumaPage *page = _pages[@(tab)];
    if ([action isEqualToString:@"eval"]) {
        [_shell evaluateJavaScript:value completionHandler:nil];
    } else if ([action isEqualToString:@"load"]) {
        NSURL *url = [NSURL URLWithString:value];
        if (!tab || !webURL(url)) return;
        if (_testing) [_downloads useTestOrigin:url];
        if (!page) {
            page = [[LumaPage alloc] initWithID:tab store:_store];
            page.downloads = _downloads;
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
    } else if ([action isEqualToString:@"cancelDownload"]) {
        [_downloads cancel:tab];
    } else if ([action isEqualToString:@"revealDownload"]) {
        [_downloads reveal:tab];
    } else if ([action isEqualToString:@"forgetDownload"]) {
        [_downloads forget:tab];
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
    } else if ([action isEqualToString:@"reloadBypass"] && tab == _selected) {
        [page reloadBypassingCache];
    } else if ([action isEqualToString:@"stop"]) {
        [page.web stopLoading];
    } else if ([action isEqualToString:@"zoom"]) {
        page.web.pageZoom = MAX(0.25, MIN(value.doubleValue, 5));
    } else if ([action isEqualToString:@"fullscreen"] && !_testing) {
        [_window toggleFullScreen:nil];
    } else if ([action isEqualToString:@"quit"]) {
        [self stop:_testing ? 1 : 0];
    } else if ([action isEqualToString:@"finish"] && _testing) {
        if (!_downloads.testPassed) NSLog(@"Luma download self-test did not complete");
        [self stop:([value isEqualToString:@"ok"] && _downloads.testPassed) ? 0 : 1];
    }
}
@end

static LumaApp *application;

int luma_run(const char *html, const char *locale, int test) {
    @autoreleasepool {
        (void)locale; // The Rust shell supplies its own translations.
        if (test && !checkFailedReload()) {
            NSLog(@"Luma failed-navigation reload policy check failed");
            return 1;
        }
        application = [LumaApp new];
        int status = [application run:[NSString stringWithUTF8String:html] testing:test != 0];
        application = nil;
        return status;
    }
}

int luma_choose_bookmarks(int saving, char **path) {
    if (!path) return -1;
    *path = NULL;
    if (!application || (saving != 0 && saving != 1)) return -1;
    @autoreleasepool {
        return [application chooseBookmarks:saving != 0 path:path];
    }
}

void luma_free_path(char *path) {
    free(path);
}

int luma_smoke_reset(int fd) {
    struct linger mode = {1, 0};
    return setsockopt(fd, SOL_SOCKET, SO_LINGER, &mode, sizeof(mode));
}

int luma_retry(uint64_t tab, uint64_t ticket) {
    return [application retryTab:tab ticket:ticket];
}

int luma_unload(uint64_t tab, const char *expected_url) {
    return tab && expected_url && [application unload:tab expectedURL:[NSString stringWithUTF8String:expected_url]];
}

// Reject failed conversion and embedded NULs before passing borrowed strings
// across the ABI or comparing a live item to the popup's saved URL.
static BOOL wholeUTF8(NSString *text, const char *bytes) {
    return bytes && strlen(bytes) == [text lengthOfBytesUsingEncoding:NSUTF8StringEncoding];
}

int luma_history_item(uint64_t tab, int offset, void *ctx,
                      void (*push)(void *, const char *, const char *)) {
    if (!push || ![NSThread isMainThread]) return 0;
    @autoreleasepool {
        WKWebView *web = [application historyViewForTab:tab offset:offset];
        WKBackForwardListItem *item = [web.backForwardList itemAtIndex:offset];
        if (!webURL(item.URL)) return 0;
        NSString *url = item.URL.absoluteString;
        NSString *title = item.title ?: @"";
        const char *address = url.UTF8String, *label = title.UTF8String;
        if (!wholeUTF8(url, address) || !wholeUTF8(title, label)) return 0;
        push(ctx, address, label);
        return 1;
    }
}

int luma_history_go(uint64_t tab, int offset, const char *current, const char *target) {
    if (!offset || !current || !target || ![NSThread isMainThread]) return 0;
    @autoreleasepool {
        WKWebView *web = [application historyViewForTab:tab offset:offset];
        WKBackForwardList *list = web.backForwardList;
        WKBackForwardListItem *item = [list itemAtIndex:offset];
        if (!webURL(item.URL)) return 0;
        NSString *from = list.currentItem.URL.absoluteString, *to = item.URL.absoluteString;
        const char *source = from.UTF8String, *destination = to.UTF8String;
        if (!wholeUTF8(from, source) || !wholeUTF8(to, destination) ||
            strcmp(source, current) || strcmp(destination, target)) return 0;
        return [web goToBackForwardListItem:item] != nil;
    }
}

void luma_native(const char *action, uint64_t tab, const char *value) {
    [application perform:[NSString stringWithUTF8String:action] tab:tab
                   value:[NSString stringWithUTF8String:value ?: ""]];
}
