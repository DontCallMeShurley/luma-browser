#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "luma.h"

#include <fcntl.h>
#include <glib/gstdio.h>
#include <gtk/gtk.h>
#include <jsc/jsc.h>
#include <webkit2/webkit2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/socket.h>

typedef struct {
    uint64_t id;
    WebKitWebView *view;
    gboolean committed, failed;
    char *direct;
    gboolean sent, skip_finish;
    guint64 retry;
    WebKitFindController *find; // Borrowed from view on first use.
    char *queued_query;
    gboolean find_active, find_busy, queued_backwards;
} Page;

typedef struct {
    guint64 id;
    WebKitDownload *source;
    GtkFileChooserNative *chooser;
    char *name, *path, *stage, *test_dir;
    gint64 last_update;
    gboolean cancelled, failed;
} Transfer;

typedef struct {
    guint64 id;
    char *path;
} SavedFile;

static struct {
    GtkWidget *window, *overlay, *clip, *content;
    GtkNativeDialog *bookmarks;
    WebKitWebView *shell;
    WebKitWebContext *sites;
    JSCContext *json;
    GHashTable *pages;
    Page *selected;
    GQueue transfers, completed;
    guint64 transfer_id, retry_id;
    GMainLoop *draining;
    char *test_url;
    int bar, height, status;
    cairo_rectangle_int_t panel;
    gboolean running, testing, fullscreen, shell_committed, printing;
    guint timeout;
} app;

static void finish(int status)
{
    if (!app.running)
        return;
    app.running = FALSE;
    app.status = status;
    if (app.bookmarks)
        gtk_native_dialog_hide(app.bookmarks);
    if (gtk_main_level())
        gtk_main_quit();
}

static gboolean timed_out(gpointer data)
{
    app.timeout = 0;
    g_printerr("Luma interface test timed out.\n");
    finish(1);
    return G_SOURCE_REMOVE;
}

static gboolean close_window(GtkWidget *widget, GdkEvent *event, gpointer data)
{
    finish(app.testing ? 1 : 0);
    return TRUE;
}

static gboolean website(const char *uri)
{
    if (!uri || (g_ascii_strncasecmp(uri, "https://", 8) &&
                 g_ascii_strncasecmp(uri, "http://", 7)))
        return FALSE;
    g_autoptr(GUri) parsed = g_uri_parse(uri, G_URI_FLAGS_ENCODED, NULL);
    const char *host = parsed ? g_uri_get_host(parsed) : NULL;
    return host && *host && !g_uri_get_userinfo(parsed);
}

// A server suggestion is only a display name. Never join it to a directory.
static char *suggested_name(const char *input)
{
    g_autofree char *valid = g_utf8_make_valid(input ? input : "", -1);
    g_strdelimit(valid, "\\", '/');
    char *leaf = strrchr(valid, '/');
    leaf = leaf ? leaf + 1 : valid;
    while (*leaf == '.' || g_ascii_isspace(*leaf))
        ++leaf;
    GString *name = g_string_new(NULL);
    for (const char *p = leaf; *p; p = g_utf8_next_char(p)) {
        gunichar ch = g_utf8_get_char(p);
        if (g_unichar_iscntrl(ch) || g_unichar_type(ch) == G_UNICODE_FORMAT)
            ch = '_';
        if (name->len + g_unichar_to_utf8(ch, NULL) > 200)
            break;
        g_string_append_unichar(name, ch);
    }
    if (!name->len)
        g_string_append(name, "download");
    return g_string_free(name, FALSE);
}

static void download_event(Transfer *t, const char *state)
{
    if (!app.running)
        return;
    WebKitURIResponse *response = webkit_download_get_response(t->source);
    guint64 total = response ? webkit_uri_response_get_content_length(response) : 0;
    guint64 received = webkit_download_get_received_data_length(t->source);
    if (!app.json)
        app.json = jsc_context_new();
    g_autoptr(JSCValue) value = jsc_value_new_string(app.json, t->name ? t->name : "download");
    g_autofree char *name = jsc_value_to_json(value, 0);
    if (!name)
        return;
    g_autofree char *json = g_strdup_printf(
        "{\"cmd\":\"downloadEvent\",\"id\":%" G_GUINT64_FORMAT ",\"name\":%s,"
        "\"state\":\"%s\",\"received\":%" G_GUINT64_FORMAT ",\"total\":%" G_GUINT64_FORMAT "}",
        t->id, name, state, received, total == G_MAXUINT64 ? (guint64)0 : total);
    t->last_update = g_get_monotonic_time();
    luma_command(json);
}

static void close_chooser(Transfer *t)
{
    if (t->chooser) {
        g_signal_handlers_disconnect_by_data(t->chooser, t);
        gtk_native_dialog_destroy(GTK_NATIVE_DIALOG(t->chooser));
        g_clear_object(&t->chooser);
    }
}

static void cleanup_stage(Transfer *t)
{
    if (!t->stage)
        return;
    g_autofree char *partial = g_strconcat(t->stage, ".wkdownload", NULL);
    g_autofree char *directory = g_path_get_dirname(t->stage);
    g_unlink(partial);
    g_unlink(t->stage);
    g_rmdir(directory);
    g_clear_pointer(&t->stage, g_free);
}

static void free_transfer(gpointer data)
{
    Transfer *t = data;
    close_chooser(t);
    if (t->source) {
        g_signal_handlers_disconnect_by_data(t->source, t);
        if (!t->cancelled && !t->failed)
            webkit_download_cancel(t->source);
        g_object_unref(t->source);
    }
    cleanup_stage(t);
    if (t->test_dir) {
        g_rmdir(t->test_dir);
        g_free(t->test_dir);
    }
    g_free(t->name);
    g_free(t->path);
    g_free(t);
}

static void forget_file(gpointer data)
{
    SavedFile *file = data;
    g_free(file->path);
    g_free(file);
}

static void cancel_transfer(Transfer *t)
{
    if (t->cancelled || t->failed)
        return;
    t->cancelled = TRUE;
    close_chooser(t);
    webkit_download_cancel(t->source);
}

static gboolean stop_draining(gpointer loop)
{
    g_main_loop_quit(loop);
    return G_SOURCE_CONTINUE;
}

static void shutdown_downloads(void)
{
    // Cancellation goes to WebKit's network process. Let it close its files
    // before cleaning up, but never wait indefinitely for a stalled process.
    for (GList *node = app.transfers.head; node;) {
        Transfer *t = node->data;
        node = node->next;
        cancel_transfer(t);
    }
    if (app.transfers.length) {
        app.draining = g_main_loop_new(NULL, FALSE);
        guint timeout = g_timeout_add(1500, stop_draining, app.draining);
        g_main_loop_run(app.draining);
        g_source_remove(timeout);
        g_clear_pointer(&app.draining, g_main_loop_unref);
    }
    g_queue_clear_full(&app.transfers, free_transfer);
    g_queue_clear_full(&app.completed, forget_file);
    g_clear_pointer(&app.test_url, g_free);
}

static void destination_created(WebKitDownload *source, const char *destination, Transfer *t)
{
    if (!t->cancelled && !t->failed)
        download_event(t, "active");
}

static void download_progress(WebKitDownload *source, guint64 bytes, Transfer *t)
{
    if (!t->failed && !t->cancelled && g_get_monotonic_time() - t->last_update >= 200000)
        download_event(t, "active");
}

static void download_failed(WebKitDownload *source, GError *error, Transfer *t)
{
    // WebKit always follows failed with finished. Never forward its URL-bearing error.
    t->failed = TRUE;
    if (g_error_matches(error, WEBKIT_DOWNLOAD_ERROR, WEBKIT_DOWNLOAD_ERROR_CANCELLED_BY_USER))
        t->cancelled = TRUE;
}

static gboolean verify_test_download(Transfer *t, off_t size)
{
    static const char expected[] = "Luma download test\n";
    g_autofree char *contents = NULL;
    gsize length = 0;
    gboolean valid = size == sizeof(expected) - 1 &&
        g_file_get_contents(t->path, &contents, &length, NULL) &&
        length == sizeof(expected) - 1 && !memcmp(contents, expected, length);
    if (g_unlink(t->path) || g_rmdir(t->test_dir))
        return FALSE;
    g_clear_pointer(&t->test_dir, g_free);
    return valid;
}

static void download_finished(WebKitDownload *source, Transfer *t)
{
    g_queue_remove(&app.transfers, t);
    if (app.draining && !app.transfers.length)
        g_main_loop_quit(app.draining);
    g_signal_handlers_disconnect_by_data(source, t);
    close_chooser(t);
    // Publish exactly once, atomically. A new file, symlink or concurrent save
    // at the chosen path must win without having its contents replaced.
    struct stat st;
    gboolean saved = app.running && !t->cancelled && !t->failed && t->stage &&
        !lstat(t->stage, &st) && S_ISREG(st.st_mode) &&
        !renameat2(AT_FDCWD, t->stage, AT_FDCWD, t->path, RENAME_NOREPLACE);
    cleanup_stage(t);
    if (saved && app.testing) {
        saved = verify_test_download(t, st.st_size);
    } else if (saved) {
        // Keep only the ID and local path. A finished WebKitDownload retains
        // the request URL, which must not become part of the download list.
        SavedFile *file = g_new(SavedFile, 1);
        file->id = t->id;
        file->path = g_steal_pointer(&t->path);
        g_queue_push_head(&app.completed, file);
        if (app.completed.length > 100)
            forget_file(g_queue_pop_tail(&app.completed));
    }
    download_event(t, saved ? "done" : t->cancelled ? "cancelled" : "error");
    g_clear_object(&t->source);
    free_transfer(t);
}

static char *prepare_destination(Transfer *t, const char *path)
{
    if (!path || !g_path_is_absolute(path))
        return NULL;
    g_autofree char *parent = g_path_get_dirname(path);
    g_autofree char *directory = realpath(parent, NULL);
    g_autofree char *leaf = g_path_get_basename(path);
    if (!directory || !*leaf || !strcmp(leaf, ".") || !strcmp(leaf, "..") || strchr(leaf, '/'))
        return NULL;
    g_autofree char *target = g_build_filename(directory, leaf, NULL);
    if (g_file_test(target, G_FILE_TEST_EXISTS | G_FILE_TEST_IS_SYMLINK))
        return NULL;
    for (GList *node = app.transfers.head; node; node = node->next) {
        Transfer *other = node->data;
        if (!g_strcmp0(other->path, target))
            return NULL;
    }
    // WebKit can replace a neighboring .wkdownload file. Keep both of its
    // filenames in a private directory on the destination filesystem.
    g_autofree char *stage = g_build_filename(directory, ".luma-XXXXXX", NULL);
    if (!g_mkdtemp_full(stage, 0700))
        return NULL;
    t->stage = g_build_filename(stage, "payload", NULL);
    char *uri = g_filename_to_uri(t->stage, NULL, NULL);
    if (!uri) {
        cleanup_stage(t);
        return NULL;
    }
    t->path = g_steal_pointer(&target);
    g_free(t->name);
    t->name = g_filename_display_basename(t->path);
    return uri;
}

static gboolean start_transfer(Transfer *t, const char *path)
{
    g_autofree char *uri = prepare_destination(t, path);
    if (!uri)
        return FALSE;
    close_chooser(t);
    webkit_download_set_allow_overwrite(t->source, FALSE);
    webkit_download_set_destination(t->source, uri);
    return TRUE;
}

static void save_response(GtkNativeDialog *dialog, gint response, Transfer *t)
{
    if (response != GTK_RESPONSE_ACCEPT || !app.running || app.testing) {
        cancel_transfer(t);
        return;
    }
    g_autofree char *path = gtk_file_chooser_get_filename(GTK_FILE_CHOOSER(dialog));
    if (!start_transfer(t, path)) {
        gtk_native_dialog_set_title(dialog, "Choose an unused name in a writable folder");
        gtk_native_dialog_show(dialog);
    }
}

static gboolean choosing_download(void)
{
    for (GList *node = app.transfers.head; node; node = node->next) {
        Transfer *t = node->data;
        if (t->chooser)
            return TRUE;
    }
    return FALSE;
}

static gboolean choose_destination(WebKitDownload *source, const char *suggested, Transfer *t)
{
    WebKitURIResponse *response = webkit_download_get_response(source);
    if (t->cancelled || !app.running || !app.selected ||
        webkit_download_get_web_view(source) != app.selected->view ||
        !response || !website(webkit_uri_response_get_uri(response))) {
        cancel_transfer(t);
        return TRUE;
    }
    t->name = suggested_name(suggested);
    if (app.testing) {
        // Only the first test navigation's exact loopback fixture may bypass
        // the save dialog. Never use server-provided text to construct a path.
        if (t->id == 1 && app.test_url &&
            !g_strcmp0(webkit_uri_request_get_uri(webkit_download_get_request(source)), app.test_url) &&
            !g_strcmp0(webkit_uri_response_get_uri(response), app.test_url) &&
            webkit_uri_response_get_status_code(response) == 200 &&
            !strcmp(t->name, "luma-test.txt"))
            t->test_dir = g_dir_make_tmp("luma-test-XXXXXX", NULL);
        if (t->test_dir) {
            g_autofree char *path = g_build_filename(t->test_dir, "luma-test.txt", NULL);
            if (start_transfer(t, path))
                return TRUE;
        }
        g_printerr("Luma could not prepare the test download.\n");
        cancel_transfer(t);
        return TRUE;
    }
    if (app.bookmarks || choosing_download()) {
        cancel_transfer(t);
        return TRUE;
    }
    t->chooser = gtk_file_chooser_native_new("Save download", GTK_WINDOW(app.window),
        GTK_FILE_CHOOSER_ACTION_SAVE, "_Save", "_Cancel");
    GtkFileChooser *chooser = GTK_FILE_CHOOSER(t->chooser);
    gtk_file_chooser_set_local_only(chooser, TRUE);
    gtk_file_chooser_set_do_overwrite_confirmation(chooser, FALSE);
    const char *folder = g_get_user_special_dir(G_USER_DIRECTORY_DOWNLOAD);
    if (folder)
        gtk_file_chooser_set_current_folder(chooser, folder);
    gtk_file_chooser_set_current_name(chooser, t->name);
    g_signal_connect(t->chooser, "response", G_CALLBACK(save_response), t);
    gtk_native_dialog_set_modal(GTK_NATIVE_DIALOG(t->chooser), TRUE);
    gtk_native_dialog_show(GTK_NATIVE_DIALOG(t->chooser));
    return TRUE; // WebKitGTK 2.40+ waits for set_destination or cancel.
}

static void download_started(WebKitWebContext *context, WebKitDownload *source, gpointer data)
{
    if (!app.running || context != app.sites || !app.selected ||
        app.transfer_id >= G_GUINT64_CONSTANT(9007199254740991) ||
        webkit_download_get_web_view(source) != app.selected->view) {
        webkit_download_cancel(source);
        return;
    }
    Transfer *t = g_new0(Transfer, 1);
    t->id = ++app.transfer_id;
    t->source = g_object_ref(source);
    g_queue_push_head(&app.transfers, t);
    g_signal_connect(source, "decide-destination", G_CALLBACK(choose_destination), t);
    g_signal_connect(source, "created-destination", G_CALLBACK(destination_created), t);
    g_signal_connect(source, "received-data", G_CALLBACK(download_progress), t);
    g_signal_connect(source, "failed", G_CALLBACK(download_failed), t);
    g_signal_connect(source, "finished", G_CALLBACK(download_finished), t);
}

static void show_directory(const char *path)
{
    if (!app.running || app.testing)
        return;
    g_autofree char *directory = g_path_get_dirname(path);
    g_autofree char *uri = g_filename_to_uri(directory, NULL, NULL);
    if (uri && g_file_test(directory, G_FILE_TEST_IS_DIR))
        gtk_show_uri_on_window(GTK_WINDOW(app.window), uri, GDK_CURRENT_TIME, NULL);
}

static void reveal_finished(GObject *object, GAsyncResult *result, gpointer data)
{
    g_autofree char *path = data;
    g_autoptr(GVariant) reply = g_dbus_connection_call_finish(G_DBUS_CONNECTION(object), result, NULL);
    if (!reply)
        show_directory(path);
}

static void reveal_ready(GObject *object, GAsyncResult *result, gpointer data)
{
    g_autofree char *path = data;
    g_autoptr(GDBusConnection) bus = g_bus_get_finish(result, NULL);
    if (!app.running || app.testing)
        return;
    g_autofree char *uri = g_filename_to_uri(path, NULL, NULL);
    if (!uri || !bus) {
        show_directory(path);
        return;
    }
    const char *items[] = {uri, NULL};
    g_dbus_connection_call(bus, "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
        "org.freedesktop.FileManager1", "ShowItems", g_variant_new("(^ass)", items, ""),
        NULL, G_DBUS_CALL_FLAGS_NONE, 5000, NULL, reveal_finished, g_steal_pointer(&path));
}

// Keep the URL as data, including when a page supplies a target=_blank link.
static void open_link(const char *uri)
{
    g_autoptr(JSCContext) context = jsc_context_new();
    g_autoptr(JSCValue) message = jsc_value_new_object(context, NULL, NULL);
    g_autoptr(JSCValue) cmd = jsc_value_new_string(context, "open");
    g_autoptr(JSCValue) url = jsc_value_new_string(context, uri);
    jsc_value_object_set_property(message, "cmd", cmd);
    jsc_value_object_set_property(message, "url", url);
    g_autofree char *json = jsc_value_to_json(message, 0);
    if (json)
        luma_command(json);
}

static void forget_direct(Page *page)
{
    g_clear_pointer(&page->direct, g_free);
    page->sent = FALSE;
    page->retry = 0;
}

static void load_direct(Page *page, const char *uri)
{
    // A retry passes the previous direct URI back in. Keep it alive until
    // WebKit has copied it, even if a callback invalidates the next request.
    g_autofree char *previous = page->direct;
    page->sent = FALSE;
    page->retry = 0;
    page->direct = strlen(uri) <= 8192 ? g_strdup(uri) : NULL;
    webkit_web_view_load_uri(page->view, uri);
}

static void direct_policy(Page *page, const char *uri, const char *method, gboolean redirect)
{
    // A previous page's policy decision can arrive before WebKit accepts
    // the new load_uri. Only the first matching, direct GET can arm it.
    if (!page->sent && g_strcmp0(page->direct, uri))
        return;
    if (page->sent || g_strcmp0(method, "GET") || redirect)
        forget_direct(page);
    else
        page->sent = TRUE;
}

static gboolean decide_policy(WebKitWebView *view, WebKitPolicyDecision *decision,
                              WebKitPolicyDecisionType type, gpointer data)
{
    WebKitNavigationAction *action = NULL;
    const char *uri = NULL;
    if (type == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION ||
        type == WEBKIT_POLICY_DECISION_TYPE_NEW_WINDOW_ACTION) {
        action = webkit_navigation_policy_decision_get_navigation_action(
            WEBKIT_NAVIGATION_POLICY_DECISION(decision));
        WebKitURIRequest *request = webkit_navigation_action_get_request(action);
        uri = webkit_uri_request_get_uri(request);
        Page *page = data;
        if (page && page->direct && type == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION)
            direct_policy(page, uri, webkit_uri_request_get_http_method(request),
                          webkit_navigation_action_is_redirect(action));
    } else if (type == WEBKIT_POLICY_DECISION_TYPE_RESPONSE) {
        WebKitResponsePolicyDecision *response = WEBKIT_RESPONSE_POLICY_DECISION(decision);
        uri = webkit_uri_response_get_uri(webkit_response_policy_decision_get_response(response));
    }

    if (view == app.shell) {
        // load_html with a NULL base uses about:blank. Seal it at first commit.
        if (!app.shell_committed && type != WEBKIT_POLICY_DECISION_TYPE_NEW_WINDOW_ACTION &&
            !g_strcmp0(uri, "about:blank"))
            return FALSE;
    } else if (website(uri)) {
        if (type == WEBKIT_POLICY_DECISION_TYPE_RESPONSE) {
            WebKitResponsePolicyDecision *response = WEBKIT_RESPONSE_POLICY_DECISION(decision);
            guint status = webkit_uri_response_get_status_code(
                webkit_response_policy_decision_get_response(response));
            if (status >= 200 && status < 300 && status != 204 && status != 205 &&
                webkit_response_policy_decision_is_main_frame_main_resource(response) &&
                !webkit_response_policy_decision_is_mime_type_supported(response)) {
                webkit_policy_decision_download(decision);
                return TRUE;
            }
            return FALSE; // WebKit also handles Content-Disposition: attachment.
        }
        if (type != WEBKIT_POLICY_DECISION_TYPE_NEW_WINDOW_ACTION)
            return FALSE;
        if (app.running && webkit_navigation_action_is_user_gesture(action))
            open_link(uri);
    }
    webkit_policy_decision_ignore(decision);
    return TRUE;
}

static void shell_message(WebKitUserContentManager *manager, WebKitJavascriptResult *result,
                          gpointer data)
{
    if (!app.running || !app.shell_committed ||
        g_strcmp0(webkit_web_view_get_uri(app.shell), "about:blank"))
        return;
    JSCValue *value = webkit_javascript_result_get_js_value(result);
    if (jsc_value_is_string(value)) {
        g_autofree char *json = jsc_value_to_string(value);
        if (json)
            luma_command(json);
    }
}

static void shell_load(WebKitWebView *view, WebKitLoadEvent event, gpointer data)
{
    if (event == WEBKIT_LOAD_COMMITTED) {
        if (app.shell_committed || g_strcmp0(webkit_web_view_get_uri(view), "about:blank"))
            finish(1);
        app.shell_committed = TRUE;
    }
}

static gboolean suppress_menu(WebKitWebView *view, WebKitContextMenu *menu, GdkEvent *event,
                              WebKitHitTestResult *target, gpointer data)
{
    return TRUE;
}

// The shell always measures menus against the full window. Two nested overlays
// let GTK clip it to the toolbar without resizing the document or the website.
static gboolean position_shell(GtkOverlay *overlay, GtkWidget *child, GdkRectangle *rect,
                               gpointer data)
{
    *rect = (GdkRectangle){0, 0, gtk_widget_get_allocated_width(app.overlay),
                           gtk_widget_get_allocated_height(app.overlay)};
    if (child == app.clip && app.height)
        rect->height = MIN(rect->height, app.height);
    return TRUE;
}

static void input_region(void)
{
    if (!gtk_widget_get_realized(app.clip))
        return;
    GdkWindow *window = gtk_widget_get_parent_window(app.clip);
    cairo_region_t *region = NULL;
    if (app.height > app.bar && app.panel.width && app.panel.height) {
        cairo_rectangle_int_t bar = {0, 0, gtk_widget_get_allocated_width(app.overlay), app.bar};
        region = cairo_region_create_rectangle(&bar);
        cairo_region_union_rectangle(region, &app.panel);
    }
    gdk_window_input_shape_combine_region(window, region, 0, 0);
    if (region)
        cairo_region_destroy(region);
}

static void resized(GtkWidget *overlay, GtkAllocation *allocation, gpointer data)
{
    // A vertical resize may leave the outer clip at exactly the same height.
    if (!app.fullscreen &&
        gtk_widget_get_allocated_height(GTK_WIDGET(app.shell)) != allocation->height)
        gtk_widget_queue_allocate(app.clip);
    input_region();
}

static void layout(void)
{
    gtk_widget_set_margin_top(app.content, app.fullscreen ? 0 : app.bar);
    gtk_widget_set_visible(app.clip, !app.fullscreen);
    gtk_widget_queue_resize(app.overlay);
    input_region();
}

static void fullscreen(gboolean enable)
{
    if (enable == app.fullscreen || (enable && !app.selected))
        return;
    app.fullscreen = enable;
    if (enable) {
        gtk_window_fullscreen(GTK_WINDOW(app.window));
        gtk_widget_grab_focus(GTK_WIDGET(app.selected->view));
    } else {
        gtk_window_unfullscreen(GTK_WINDOW(app.window));
    }
    layout();
}

static void report(Page *page, gboolean loading, gboolean visited)
{
    if (!app.running)
        return;
    WebKitWebView *view = page->view;
    const char *uri = webkit_web_view_get_uri(view);
    const char *title = webkit_web_view_get_title(view);
    if (website(uri))
        luma_page(page->id, uri, title ? title : "", loading,
                  webkit_web_view_can_go_back(view), webkit_web_view_can_go_forward(view),
                  visited, !loading && !visited && page->retry &&
                  !g_strcmp0(uri, page->direct) ? page->retry : 0);
}

static void page_changed(WebKitWebView *view, GParamSpec *property, Page *page)
{
    report(page, webkit_web_view_is_loading(view), FALSE);
}

static void end_find(Page *page)
{
    g_clear_pointer(&page->queued_query, g_free);
    if (page->find_active) {
        page->find_active = FALSE;
        // search_finish clears highlights. A running search may still reply.
        webkit_find_controller_search_finish(page->find);
    }
}

static void find_text(Page *page, const char *query, gboolean backwards);

static void find_result(Page *page, gboolean found)
{
    if (!page->find_busy)
        return;
    page->find_busy = FALSE;
    if (!app.running || page != app.selected)
        return;
    if (page->queued_query) {
        g_autofree char *next = g_steal_pointer(&page->queued_query);
        find_text(page, next, page->queued_backwards);
        return;
    }
    if (!page->find_active)
        return;
    // Quote arbitrary UTF-8 as JSON outside either WebView. Keep the full 64-bit tab ID.
    if (!app.json)
        app.json = jsc_context_new();
    const char *text = webkit_find_controller_get_search_text(page->find);
    g_autoptr(JSCValue) value = jsc_value_new_string(app.json, text);
    g_autofree char *query = jsc_value_to_json(value, 0);
    if (!query)
        return;
    g_autofree char *json = g_strdup_printf(
        "{\"cmd\":\"findResult\",\"id\":%" G_GUINT64_FORMAT ",\"query\":%s,\"found\":%s}",
        (guint64)page->id, query, found ? "true" : "false");
    luma_command(json);
}

static void found_text(WebKitFindController *controller, guint count, Page *page)
{
    find_result(page, TRUE);
}

static void not_found(WebKitFindController *controller, Page *page)
{
    find_result(page, FALSE);
}

static void find_text(Page *page, const char *query, gboolean backwards)
{
    if (!*query) {
        end_find(page);
        return;
    }
    if (!page->find) {
        page->find = webkit_web_view_get_find_controller(page->view);
        g_signal_connect(page->find, "found-text", G_CALLBACK(found_text), page);
        g_signal_connect(page->find, "failed-to-find-text", G_CALLBACK(not_found), page);
    }
    // WebKit's result signals omit the query. Serialize searches and coalesce
    // edits so an old reply cannot be attributed to newly typed text.
    if (page->find_busy) {
        g_free(page->queued_query);
        page->queued_query = g_strdup(query);
        page->queued_backwards = backwards;
        return;
    }
    page->find_busy = TRUE;
    if (!page->find_active || g_strcmp0(query, webkit_find_controller_get_search_text(page->find))) {
        guint options = WEBKIT_FIND_OPTIONS_CASE_INSENSITIVE | WEBKIT_FIND_OPTIONS_WRAP_AROUND;
        if (backwards)
            options |= WEBKIT_FIND_OPTIONS_BACKWARDS;
        page->find_active = TRUE;
        webkit_find_controller_search(page->find, query, options, 1000);
    } else if (backwards) {
        webkit_find_controller_search_previous(page->find);
    } else {
        webkit_find_controller_search_next(page->find);
    }
}

static gboolean block_print(WebKitWebView *view, WebKitPrintOperation *operation, Page *page)
{
    return app.testing || !app.running || app.printing || app.bookmarks || !page || app.selected != page;
}

static void print_page(Page *page)
{
    if (app.testing || app.printing || app.bookmarks || app.selected != page)
        return;
    // The native dialog runs a nested event loop. Keep the view alive and
    // do not dereference Page after entering that loop.
    g_autoptr(WebKitWebView) view = g_object_ref(page->view);
    g_autoptr(WebKitPrintOperation) operation = webkit_print_operation_new(view);
    app.printing = TRUE;
    webkit_print_operation_run_dialog(operation, GTK_WINDOW(app.window));
    app.printing = FALSE;
}

static void page_load(WebKitWebView *view, WebKitLoadEvent event, Page *page)
{
    // WebKit follows load-failed with LOAD_FINISHED on the same view.
    // Never publish a superseded failure as completion of the next page.
    if (page->skip_finish) {
        page->skip_finish = FALSE;
        if (event == WEBKIT_LOAD_FINISHED)
            return;
    }
    gboolean visited = FALSE;
    if (event == WEBKIT_LOAD_STARTED) {
        end_find(page);
        page->committed = FALSE;
        page->failed = FALSE;
    } else if (event == WEBKIT_LOAD_REDIRECTED) {
        if (page->sent)
            forget_direct(page);
    } else if (event == WEBKIT_LOAD_COMMITTED) {
        // WebKit may commit its own error page after load-failed.
        if (page->sent && !page->retry)
            forget_direct(page);
        page->find_busy = FALSE;
        page->committed = TRUE;
    } else if (event == WEBKIT_LOAD_FINISHED && page->committed && !page->failed) {
        WebKitWebResource *resource = webkit_web_view_get_main_resource(view);
        WebKitURIResponse *response = resource ? webkit_web_resource_get_response(resource) : NULL;
        guint status = response ? webkit_uri_response_get_status_code(response) : 0;
        if (status && page->sent)
            forget_direct(page);
        visited = status >= 200 && status < 400;
    }
    report(page, event != WEBKIT_LOAD_FINISHED, visited);
}

static gboolean retryable_failure(const Page *page, WebKitLoadEvent event, const char *uri,
                                  const GError *error)
{
    if (event != WEBKIT_LOAD_STARTED || !page->sent || page->retry || !page->direct ||
        g_strcmp0(page->direct, uri))
        return FALSE;
    return g_error_matches(error, WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_TRANSPORT) ||
           g_error_matches(error, G_RESOLVER_ERROR, G_RESOLVER_ERROR_NOT_FOUND) ||
           g_error_matches(error, G_RESOLVER_ERROR, G_RESOLVER_ERROR_TEMPORARY_FAILURE) ||
           g_error_matches(error, G_IO_ERROR, G_IO_ERROR_HOST_NOT_FOUND) ||
           g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CONNECTION_CLOSED) ||
           g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CONNECTION_REFUSED) ||
           g_error_matches(error, G_IO_ERROR, G_IO_ERROR_HOST_UNREACHABLE) ||
           g_error_matches(error, G_IO_ERROR, G_IO_ERROR_NETWORK_UNREACHABLE) ||
           g_error_matches(error, G_IO_ERROR, G_IO_ERROR_TIMED_OUT);
}

static gboolean superseded(const Page *page, const char *uri, const GError *error)
{
    if (!page->direct)
        return FALSE;
    if (uri && *uri && g_strcmp0(page->direct, uri))
        return TRUE;
    // Same-address replacements are indistinguishable by URI. Cancellation
    // before the new GET policy decision belongs to the outgoing load.
    return !page->sent && error &&
           (g_error_matches(error, WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_CANCELLED) ||
            g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CANCELLED));
}

static gboolean tls_failed(WebKitWebView *view, const char *uri, GTlsCertificate *certificate,
                           GTlsCertificateFlags flags, Page *page)
{
    if (!superseded(page, uri, NULL))
        forget_direct(page);
    return FALSE;
}

static gboolean load_failed(WebKitWebView *view, WebKitLoadEvent event, const char *uri,
                            GError *error, Page *page)
{
    if (!page) {
        if (!app.shell_committed) {
            g_printerr("Luma could not load the local interface.\n");
            finish(1);
        }
        return TRUE;
    }
    if (app.testing && view)
        g_printerr("Test load failed (%s, %d), stage %d, sent %d, matching request %d, matching view %d, retryable %d\n",
                   g_quark_to_string(error->domain), error->code, event, page->sent,
                   !g_strcmp0(page->direct, uri), !g_strcmp0(webkit_web_view_get_uri(view), uri),
                   retryable_failure(page, event, uri, error));
    if (superseded(page, uri, error)) {
        page->skip_finish = TRUE;
        return TRUE;
    }
    page->skip_finish = FALSE;
    page->failed = TRUE;
    if (retryable_failure(page, event, uri, error))
        page->retry = ++app.retry_id;
    else
        forget_direct(page);
    return FALSE; // WebKit's error page has no successful HTTP response.
}

static gboolean check_retry(void)
{
    const char *old = "https://example.invalid/old", *url = "https://example.invalid/new";
    Page page = { .direct = g_strdup(url) };
    GError refused = { G_IO_ERROR, G_IO_ERROR_CONNECTION_REFUSED, NULL };
    GError reset = { G_IO_ERROR, G_IO_ERROR_CONNECTION_CLOSED, NULL };
    GError tls = { G_TLS_ERROR, G_TLS_ERROR_BAD_CERTIFICATE, NULL };
    GError cancelled = { WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_CANCELLED, NULL };
    GError stopped = { G_IO_ERROR, G_IO_ERROR_CANCELLED, NULL };
    gboolean ok = FALSE;

    // The old page may send a policy decision, cancellation and finish
    // between load_uri and the next GET. The two URLs can even be equal.
    direct_policy(&page, old, "GET", FALSE);
    if (!load_failed(NULL, WEBKIT_LOAD_STARTED, old, &cancelled, &page) || !page.skip_finish)
        goto done;
    page_load(NULL, WEBKIT_LOAD_FINISHED, &page);
    if (page.skip_finish || page.sent || page.retry || page.failed || g_strcmp0(page.direct, url) ||
        !load_failed(NULL, WEBKIT_LOAD_STARTED, url, &stopped, &page) || !page.skip_finish)
        goto done;
    page_load(NULL, WEBKIT_LOAD_FINISHED, &page);
    if (page.skip_finish || page.sent || page.retry || g_strcmp0(page.direct, url) ||
        retryable_failure(&page, WEBKIT_LOAD_STARTED, url, &refused))
        goto done;

    direct_policy(&page, url, "GET", FALSE);
    if (tls_failed(NULL, old, NULL, 0, &page) ||
        !load_failed(NULL, WEBKIT_LOAD_STARTED, old, &tls, &page) || !page.skip_finish)
        goto done;
    page_load(NULL, WEBKIT_LOAD_FINISHED, &page);
    if (!page.sent || page.retry || page.failed || g_strcmp0(page.direct, url) ||
        !retryable_failure(&page, WEBKIT_LOAD_STARTED, url, &reset) ||
        retryable_failure(&page, WEBKIT_LOAD_COMMITTED, url, &reset) ||
        retryable_failure(&page, WEBKIT_LOAD_COMMITTED, url, &refused) ||
        load_failed(NULL, WEBKIT_LOAD_STARTED, url, &refused, &page) || !page.retry)
        goto done;
    forget_direct(&page);

    // Once accepted, a cancellation or TLS error on the matching URI
    // invalidates the request. No later transport error can revive it.
    page.direct = g_strdup(url);
    direct_policy(&page, url, "GET", FALSE);
    if (load_failed(NULL, WEBKIT_LOAD_STARTED, url, &cancelled, &page) || page.direct || page.retry)
        goto done;
    page.direct = g_strdup(url);
    direct_policy(&page, url, "GET", FALSE);
    if (tls_failed(NULL, url, NULL, 0, &page) || page.direct || page.retry ||
        retryable_failure(&page, WEBKIT_LOAD_STARTED, url, &refused))
        goto done;
    page.direct = g_strdup(url);
    direct_policy(&page, url, "POST", FALSE);
    if (page.direct || page.retry)
        goto done;
    page.direct = g_strdup(url);
    direct_policy(&page, url, "GET", TRUE);
    ok = !page.direct && !page.retry;
done:
    forget_direct(&page);
    return ok;
}

static void process_terminated(WebKitWebView *view, WebKitWebProcessTerminationReason reason,
                               Page *page)
{
    if (!page) {
        g_printerr("Luma interface process terminated.\n");
        finish(1);
    } else {
        page->find_active = FALSE;
        page->find_busy = FALSE;
        g_clear_pointer(&page->queued_query, g_free);
        page->failed = TRUE;
        forget_direct(page);
        report(page, FALSE, FALSE);
    }
}

static gboolean page_focus(GtkWidget *widget, GdkEventFocus *event, Page *page)
{
    if (app.running && app.selected == page && !app.testing && !app.bookmarks)
        luma_command("{\"cmd\":\"dismiss\"}");
    return FALSE;
}

static void observe(WebKitWebView *view, Page *page)
{
    g_signal_connect(view, "print", G_CALLBACK(block_print), page);
    g_signal_connect(view, "decide-policy", G_CALLBACK(decide_policy), page);
    g_signal_connect(view, "load-failed", G_CALLBACK(load_failed), page);
    g_signal_connect(view, "web-process-terminated", G_CALLBACK(process_terminated), page);
}

static Page *create_page(uint64_t id)
{
    Page *page = g_new0(Page, 1);
    page->id = id;
    page->view = WEBKIT_WEB_VIEW(webkit_web_view_new_with_context(app.sites));
    observe(page->view, page);
    g_signal_connect(page->view, "load-failed-with-tls-errors", G_CALLBACK(tls_failed), page);
    g_signal_connect(page->view, "load-changed", G_CALLBACK(page_load), page);
    g_signal_connect(page->view, "notify::title", G_CALLBACK(page_changed), page);
    g_signal_connect(page->view, "notify::uri", G_CALLBACK(page_changed), page);
    g_signal_connect(page->view, "focus-in-event", G_CALLBACK(page_focus), page);
    gtk_box_pack_start(GTK_BOX(app.content), GTK_WIDGET(page->view), TRUE, TRUE, 0);
    g_hash_table_insert(app.pages, &page->id, page);
    return page;
}

static void destroy_page(gpointer data)
{
    Page *page = data;
    if (app.selected == page)
        app.selected = NULL;
    if (page->find)
        g_signal_handlers_disconnect_by_data(page->find, page);
    g_free(page->queued_query);
    forget_direct(page);
    g_signal_handlers_disconnect_by_data(page->view, page);
    gtk_widget_destroy(GTK_WIDGET(page->view));
    g_free(page);
}

static gboolean shortcut(GtkWidget *widget, GdkEventKey *event, gpointer data)
{
    if (!app.running || app.bookmarks)
        return FALSE;
    guint key = gdk_keyval_to_lower(event->keyval);
    guint mods = event->state & gtk_accelerator_get_default_mod_mask();
    gboolean shift = (mods & GDK_SHIFT_MASK) != 0;
    // GTK's default accelerator mask can omit the physical Super and AltGr bits.
    gboolean super_or_altgr = (event->state & (GDK_MOD4_MASK | GDK_MOD5_MASK | GDK_SUPER_MASK)) != 0;
    mods &= ~GDK_SHIFT_MASK;
    if ((event->state & GDK_MOD5_MASK) && (key == GDK_KEY_r || key == GDK_KEY_F5))
        return FALSE; // Leave AltGr combinations to the input method.
    const char *cmd = NULL;
    if (mods == GDK_CONTROL_MASK) {
        switch (key) {
        case GDK_KEY_t: cmd = shift ? "reopen" : "new"; break;
        case GDK_KEY_a: if (shift) cmd = "tabs"; break;
        case GDK_KEY_w: case GDK_KEY_F4: cmd = "close"; break;
        case GDK_KEY_l: case GDK_KEY_k: case GDK_KEY_e: cmd = "address"; break;
        case GDK_KEY_r: cmd = shift ? "reloadBypass" : "reload"; break;
        case GDK_KEY_F5: cmd = "reloadBypass"; break;
        case GDK_KEY_F6: if (!shift && !super_or_altgr) cmd = "focusContent"; break;
        case GDK_KEY_f: if (!shift) cmd = "find"; break;
        case GDK_KEY_p: if (!shift) cmd = "print"; break;
        case GDK_KEY_h: cmd = "history"; break;
        case GDK_KEY_j: if (!shift) cmd = "downloads"; break;
        case GDK_KEY_d: cmd = shift ? "bookmarkAll" : "star"; break;
        case GDK_KEY_b: if (shift) cmd = "toggleBar"; break;
        case GDK_KEY_o: if (shift) cmd = "stars"; break;
        case GDK_KEY_Tab: case GDK_KEY_ISO_Left_Tab: cmd = shift ? "prev" : "next"; break;
        case GDK_KEY_Page_Up: cmd = shift ? "moveLeft" : "prev"; break;
        case GDK_KEY_Page_Down: cmd = shift ? "moveRight" : "next"; break;
        case GDK_KEY_plus: case GDK_KEY_equal: case GDK_KEY_KP_Add:
        case GDK_KEY_minus: case GDK_KEY_KP_Subtract:
        case GDK_KEY_0: case GDK_KEY_KP_0:
            if (app.selected) {
                double zoom = webkit_web_view_get_zoom_level(app.selected->view);
                if (key == GDK_KEY_0 || key == GDK_KEY_KP_0)
                    zoom = 1.0;
                else
                    zoom += (key == GDK_KEY_minus || key == GDK_KEY_KP_Subtract) ? -0.1 : 0.1;
                char number[G_ASCII_DTOSTR_BUF_SIZE], json[64];
                g_ascii_formatd(number, sizeof(number), "%.2f", CLAMP(zoom, 0.25, 5.0));
                g_snprintf(json, sizeof(json), "{\"cmd\":\"zoom\",\"value\":%s}", number);
                luma_command(json);
                return TRUE;
            }
            break;
        }
        if (key >= GDK_KEY_1 && key <= GDK_KEY_9) {
            char json[48];
            g_snprintf(json, sizeof(json), "{\"cmd\":\"number\",\"id\":%u}", key - GDK_KEY_1);
            luma_command(json);
            return TRUE;
        }
    } else if (mods == GDK_MOD1_MASK) {
        switch (key) {
        case GDK_KEY_Left: cmd = "back"; break;
        case GDK_KEY_Right: cmd = "forward"; break;
        case GDK_KEY_d: cmd = "address"; break;
        case GDK_KEY_t: if (shift && !super_or_altgr) cmd = "focusToolbar"; break;
        case GDK_KEY_Home:
            if (!shift && !(event->state & (GDK_MOD4_MASK | GDK_MOD5_MASK)))
                cmd = "goHome";
            break;
        }
    } else if (!mods) {
        switch (key) {
        case GDK_KEY_F5: cmd = shift ? "reloadBypass" : "reload"; break;
        case GDK_KEY_F6: cmd = "address"; break;
        case GDK_KEY_F10: if (!shift && !super_or_altgr) cmd = "focusMenu"; break;
        case GDK_KEY_F11: cmd = "fullscreen"; break;
        case GDK_KEY_Escape: if (app.fullscreen) cmd = "fullscreen"; break;
        }
    }
    if (!cmd)
        return FALSE;
    char json[48];
    g_snprintf(json, sizeof(json), "{\"cmd\":\"%s\"}", cmd);
    luma_command(json);
    return TRUE;
}

int luma_choose_bookmarks(int saving, char **path)
{
    if (!path)
        return -1;
    *path = NULL;
    if ((saving != 0 && saving != 1) || !app.running || app.testing || !app.window ||
        app.bookmarks || app.printing || choosing_download())
        return -1;

    GtkFileChooserNative *picker = gtk_file_chooser_native_new(
        saving ? "Export bookmarks to a new HTML file" : "Import bookmarks from HTML",
        GTK_WINDOW(app.window), saving ? GTK_FILE_CHOOSER_ACTION_SAVE : GTK_FILE_CHOOSER_ACTION_OPEN,
        saving ? "_Save" : "_Open", "_Cancel");
    if (!picker)
        return -1;
    GtkFileChooser *chooser = GTK_FILE_CHOOSER(picker);
    gtk_file_chooser_set_local_only(chooser, TRUE);
    gtk_file_chooser_set_select_multiple(chooser, FALSE);
    GtkFileFilter *filter = gtk_file_filter_new();
    gtk_file_filter_set_name(filter, "HTML files (*.html, *.htm)");
    gtk_file_filter_add_pattern(filter, "*.html");
    gtk_file_filter_add_pattern(filter, "*.htm");
    gtk_file_filter_add_pattern(filter, "*.HTML");
    gtk_file_filter_add_pattern(filter, "*.HTM");
    gtk_file_chooser_add_filter(chooser, filter);
    if (saving) {
        gtk_file_chooser_set_do_overwrite_confirmation(chooser, FALSE);
        gtk_file_chooser_set_current_name(chooser, "Luma Bookmarks.html");
    }

    // The modal loop may dispatch WebKit callbacks or a shutdown request.
    // Keep the dialog alive until it unwinds and never borrow a page here.
    app.bookmarks = GTK_NATIVE_DIALOG(picker);
    gtk_native_dialog_set_modal(app.bookmarks, TRUE);
    gint response = gtk_native_dialog_run(app.bookmarks);
    g_autofree char *file = response == GTK_RESPONSE_ACCEPT && app.running
        ? gtk_file_chooser_get_filename(chooser) : NULL;
    gtk_native_dialog_destroy(app.bookmarks);
    app.bookmarks = NULL;
    g_object_unref(picker);
    if (response == GTK_RESPONSE_CANCEL || response == GTK_RESPONSE_DELETE_EVENT)
        return 0;
    // Rust must receive the exact selected filesystem bytes, never a lossy conversion.
    if (!app.running || !file || !g_path_is_absolute(file) || !g_utf8_validate(file, -1, NULL))
        return -1;
    const char *ext = strrchr(file, '.');
    if (!ext || (g_ascii_strcasecmp(ext, ".html") && g_ascii_strcasecmp(ext, ".htm")))
        return -1;
    *path = g_steal_pointer(&file);
    return 1;
}

void luma_free_path(char *path)
{
    g_free(path);
}

int luma_unload(uint64_t id, const char *expected_url)
{
    if (!app.running || !id || !expected_url || !website(expected_url))
        return 0;
    Page *page = g_hash_table_lookup(app.pages, &id);
    if (!page || page == app.selected || !page->committed || page->failed || page->retry ||
        webkit_web_view_is_loading(page->view) ||
        g_strcmp0(webkit_web_view_get_uri(page->view), expected_url))
        return 0;
    return g_hash_table_remove(app.pages, &id);
}

// WebKit owns the list and its entries. Resolve the signed offset afresh on
// each call, including when the user chooses a previously displayed entry.
static WebKitBackForwardListItem *history_entry(uint64_t id, int offset, const char *expected)
{
    Page *page = app.selected;
    if (!app.running || !id || !page || page->id != id || page->view == app.shell ||
        offset < -12 || offset > 12 || !page->committed || page->failed || page->retry ||
        webkit_web_view_is_loading(page->view))
        return NULL;

    WebKitBackForwardList *list = webkit_web_view_get_back_forward_list(page->view);
    WebKitBackForwardListItem *current = list ? webkit_back_forward_list_get_current_item(list) : NULL;
    const char *uri = current ? webkit_back_forward_list_item_get_uri(current) : NULL;
    if (!uri || g_strcmp0(uri, webkit_web_view_get_uri(page->view)) ||
        (expected && strcmp(uri, expected)) || !g_utf8_validate(uri, -1, NULL) || !website(uri))
        return NULL;
    if (!offset)
        return current;

    WebKitBackForwardListItem *item = webkit_back_forward_list_get_nth_item(list, offset);
    const char *url = item ? webkit_back_forward_list_item_get_uri(item) : NULL;
    return url && g_utf8_validate(url, -1, NULL) && website(url) ? item : NULL;
}

int luma_history_item(uint64_t id, int offset, void *ctx,
                      void (*push)(void *, const char *, const char *))
{
    WebKitBackForwardListItem *item = history_entry(id, offset, NULL);
    if (!item || !push)
        return 0;
    const char *title = webkit_back_forward_list_item_get_title(item);
    if (title && !g_utf8_validate(title, -1, NULL))
        return 0;
    push(ctx, webkit_back_forward_list_item_get_uri(item), title ? title : "");
    return 1;
}

int luma_history_go(uint64_t id, int offset, const char *current, const char *target)
{
    if (!offset || !current || !target)
        return 0;
    WebKitBackForwardListItem *item = history_entry(id, offset, current);
    if (!item || strcmp(webkit_back_forward_list_item_get_uri(item), target))
        return 0;
    webkit_web_view_go_to_back_forward_list_item(app.selected->view, item);
    return 1;
}

int luma_smoke_reset(int fd)
{
    struct linger mode = {1, 0};
    return setsockopt(fd, SOL_SOCKET, SO_LINGER, &mode, sizeof(mode));
}

int luma_retry(uint64_t id, uint64_t ticket)
{
    Page *page = app.selected;
    if (!app.running || !page || !id || page->id != id || !ticket || ticket != page->retry ||
        webkit_web_view_is_loading(page->view) || !website(page->direct) ||
        g_strcmp0(page->direct, webkit_web_view_get_uri(page->view)))
        return 0;
    load_direct(page, page->direct);
    return 1;
}

void luma_native(const char *action, uint64_t id, const char *value)
{
    if (!app.running)
        return;
    Page *page = g_hash_table_lookup(app.pages, &id);
    if (!strcmp(action, "eval")) {
        webkit_web_view_evaluate_javascript(app.shell, value, -1, NULL, NULL, NULL, NULL, NULL);
    } else if (!strcmp(action, "cancelDownload")) {
        for (GList *node = app.transfers.head; node; node = node->next) {
            Transfer *t = node->data;
            if (t->id == id) {
                cancel_transfer(t);
                break;
            }
        }
    } else if (!strcmp(action, "forgetDownload") || !strcmp(action, "revealDownload")) {
        for (GList *node = app.completed.head; node; node = node->next) {
            SavedFile *file = node->data;
            if (file->id != id)
                continue;
            if (!strcmp(action, "forgetDownload")) {
                g_queue_delete_link(&app.completed, node);
                forget_file(file);
            } else if (!app.testing) {
                g_bus_get(G_BUS_TYPE_SESSION, NULL, reveal_ready, g_strdup(file->path));
            }
            break;
        }
    } else if (!strcmp(action, "load") && id && website(value)) {
        if (app.testing && !app.test_url) {
            g_autoptr(GUri) origin = g_uri_parse(value, G_URI_FLAGS_ENCODED, NULL);
            if (!origin || !g_str_has_prefix(value, "http://127.0.0.1:") ||
                g_uri_get_port(origin) < 1 || g_strcmp0(g_uri_get_path(origin), "/") ||
                g_uri_get_query(origin) || g_uri_get_fragment(origin)) {
                g_printerr("Unexpected Luma test origin.\n");
                finish(1);
                return;
            }
            app.test_url = g_strconcat(value, "download", NULL);
        }
        if (!page)
            page = create_page(id);
        load_direct(page, value);
    } else if (!strcmp(action, "select") && page != app.selected) {
        fullscreen(FALSE);
        if (app.selected) {
            end_find(app.selected);
            gtk_widget_hide(GTK_WIDGET(app.selected->view));
        }
        app.selected = page;
        if (page)
            gtk_widget_show(GTK_WIDGET(page->view));
    } else if (!strcmp(action, "close")) {
        if (page == app.selected)
            fullscreen(FALSE);
        g_hash_table_remove(app.pages, &id);
    } else if (!strcmp(action, "focus") && (!id || page)) {
        if (!id)
            fullscreen(FALSE);
        gtk_widget_grab_focus(GTK_WIDGET(id ? page->view : app.shell));
    } else if (!strcmp(action, "title")) {
        gtk_window_set_title(GTK_WINDOW(app.window), value);
    } else if (!strcmp(action, "height")) {
        gint64 height = g_ascii_strtoll(value, NULL, 10);
        app.bar = id == 120 ? 120 : 88;
        app.height = CLAMP(height, 0, 32000);
        layout();
    } else if (!strcmp(action, "panel")) {
        int x, y, right, bottom;
        app.panel = (cairo_rectangle_int_t){0};
        if (sscanf(value, "%d,%d,%d,%d", &x, &y, &right, &bottom) == 4 &&
            x >= -100 && y >= -100 && right > x && bottom > y && right <= 32000 && bottom <= 32000)
            app.panel = (cairo_rectangle_int_t){x, y, right - x, bottom - y};
        input_region();
    } else if (!strcmp(action, "fullscreen")) {
        fullscreen(!app.fullscreen);
    } else if (!strcmp(action, "quit")) {
        finish(app.testing ? 1 : 0);
    } else if (!strcmp(action, "finish") && app.testing) {
        finish(strcmp(value, "ok") != 0);
    } else if (page) {
        if (!strcmp(action, "print"))
            print_page(page);
        else if (!strcmp(action, "endFind"))
            end_find(page);
        else if (page == app.selected && page->committed &&
                 (!strcmp(action, "findNext") || !strcmp(action, "findPrevious")))
            find_text(page, value, !strcmp(action, "findPrevious"));
        else if (!strcmp(action, "reload"))
            webkit_web_view_reload(page->view);
        else if (page == app.selected && !strcmp(action, "reloadBypass"))
            webkit_web_view_reload_bypass_cache(page->view);
        else if (!strcmp(action, "stop"))
            webkit_web_view_stop_loading(page->view);
        else if (!strcmp(action, "back"))
            webkit_web_view_go_back(page->view);
        else if (!strcmp(action, "forward"))
            webkit_web_view_go_forward(page->view);
        else if (!strcmp(action, "mute"))
            webkit_web_view_set_is_muted(page->view, !strcmp(value, "1"));
        else if (!strcmp(action, "zoom")) {
            double zoom = g_ascii_strtod(value, NULL);
            if (zoom >= 0.25 && zoom <= 5.0)
                webkit_web_view_set_zoom_level(page->view, zoom);
        }
    }
}

int luma_run(const char *html, const char *locale, int test)
{
    if (test && !check_retry()) {
        g_printerr("Luma failed-navigation retry policy check failed.\n");
        return 1;
    }
    g_set_prgname("luma");
    g_set_application_name("Luma");
    if (!gtk_init_check(NULL, NULL)) {
        g_printerr("Luma requires a graphical display.\n");
        return 1;
    }
    memset(&app, 0, sizeof(app));
    app.testing = test != 0;
    app.bar = 88;
    app.pages = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, destroy_page);
    app.sites = test ? webkit_web_context_new_ephemeral() : webkit_web_context_new();
    g_signal_connect(app.sites, "download-started", G_CALLBACK(download_started), NULL);
    const char *languages[] = {locale, NULL};
    if (locale && *locale)
        webkit_web_context_set_preferred_languages(app.sites, languages);

    app.window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_title(GTK_WINDOW(app.window), "Luma");
    gtk_window_set_default_size(GTK_WINDOW(app.window), 1200, 800);
    gtk_widget_set_size_request(app.window, 480, 360);
    g_signal_connect(app.window, "delete-event", G_CALLBACK(close_window), NULL);
    g_signal_connect(app.window, "key-press-event", G_CALLBACK(shortcut), NULL);
    app.overlay = gtk_overlay_new();
    app.content = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    app.clip = gtk_overlay_new();
    gtk_container_add(GTK_CONTAINER(app.window), app.overlay);
    gtk_container_add(GTK_CONTAINER(app.overlay), app.content);
    gtk_overlay_add_overlay(GTK_OVERLAY(app.overlay), app.clip);
    g_signal_connect(app.overlay, "get-child-position", G_CALLBACK(position_shell), NULL);
    g_signal_connect(app.clip, "get-child-position", G_CALLBACK(position_shell), NULL);
    g_signal_connect(app.overlay, "size-allocate", G_CALLBACK(resized), NULL);

    // Only the local interface receives a script handler, with its own ephemeral
    // WebKit context and content manager, both separate from all website views.
    g_autoptr(WebKitWebContext) local = webkit_web_context_new_ephemeral();
    g_signal_connect(local, "download-started", G_CALLBACK(download_started), NULL);
    g_autoptr(WebKitUserContentManager) manager = webkit_user_content_manager_new();
    app.shell = g_object_new(WEBKIT_TYPE_WEB_VIEW, "web-context", local,
                             "user-content-manager", manager, NULL);
    GdkRGBA transparent = {0};
    webkit_web_view_set_background_color(app.shell, &transparent);
    observe(app.shell, NULL);
    g_signal_connect(app.shell, "load-changed", G_CALLBACK(shell_load), NULL);
    g_signal_connect(app.shell, "context-menu", G_CALLBACK(suppress_menu), NULL);
    g_signal_connect(manager, "script-message-received::luma", G_CALLBACK(shell_message), NULL);
    gtk_overlay_add_overlay(GTK_OVERLAY(app.clip), GTK_WIDGET(app.shell));
    app.status = 1;
    if (webkit_user_content_manager_register_script_message_handler(manager, "luma")) {
        app.running = TRUE;
        gtk_widget_show_all(app.window);
        if (app.testing)
            app.timeout = g_timeout_add_seconds(45, timed_out, NULL);
        webkit_web_view_load_html(app.shell, html, NULL);
        if (app.running)
            gtk_main();
        app.running = FALSE;
        webkit_user_content_manager_unregister_script_message_handler(manager, "luma");
    } else {
        g_printerr("Luma could not connect to the local interface.\n");
    }
    if (app.timeout)
        g_source_remove(app.timeout);
    gtk_widget_hide(app.window);
    shutdown_downloads();
    g_hash_table_destroy(app.pages);
    gtk_widget_destroy(app.window);
    g_clear_object(&app.json);
    g_object_unref(app.sites);
    return app.status;
}
