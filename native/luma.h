#pragma once
#include <stdint.h>

// Test-only socket owned by the loopback fixture. No UI or page access.
int luma_smoke_reset(int fd);

// Rust and the platform adapter communicate only on the application UI thread.
// Input strings are UTF-8 and borrowed for the duration of the call.
int luma_run(const char *html, const char *locale, int test);
void luma_native(const char *action, uint64_t id, const char *value);
// Release an idle background page only if its live URL still matches.
int luma_unload(uint64_t id, const char *expected_url);
// Only the originating view holds the request. Return 1 when resubmitted.
int luma_retry(uint64_t id, uint64_t ticket);

// Read a signed offset in the active page's native history. The callback is
// synchronous and receives borrowed URL and title strings, in that order.
int luma_history_item(uint64_t id, int offset, void *ctx,
                      void (*push)(void *, const char *, const char *));
int luma_history_go(uint64_t id, int offset, const char *current, const char *target);

// Choose a local bookmarks HTML file to open (0) or save (1). Returns 1
// with an owned UTF-8 path, 0 on cancel, -1 on failure. Rust owns file I/O
// and must create new files exclusively. Release a returned path once.
int luma_choose_bookmarks(int saving, char **path);
void luma_free_path(char *path);

// Only the trusted local shell may call this function via the luma message handler.
void luma_command(const char *json);
void luma_page(uint64_t id, const char *url, const char *title,
               int loading, int back, int forward, int visited, uint64_t retry);

// luma_native actions:
// "eval" runs JS in the local shell only.
// "load" creates the independent page view if needed, then navigates to value.
// "select" shows page id (0 for home), "close" removes a page, "focus" focuses a page.
// "height" sets shell height in logical pixels (0 for full home).
// "title" sets the window title, "zoom" takes a decimal factor.
// "findNext" and "findPrevious" take a query. "endFind" clears highlights.
// "print" opens the native print dialog for the selected page.
// "cancelDownload", "revealDownload" and "forgetDownload" take a transfer id.
// Adapters send downloadEvent with id, name (basename only), received, total
// (bytes, zero for unknown) and state (active, done, cancelled or error).
// Local paths and download handles stay in the native adapter.
// "back", "forward", "reload", "stop", "fullscreen", "quit".
// "finish" exits a test with status 0 if value is "ok", 1 otherwise.
// The shell posts a JSON string to window.webkit.messageHandlers.luma.
// Page views have no message handler. Never allow navigation away from the shell.
// UI callbacks can reenter synchronously. Rust defers nested events.
