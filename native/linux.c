#include "luma.h"

#include <gtk/gtk.h>
#include <jsc/jsc.h>
#include <webkit2/webkit2.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint64_t id;
    WebKitWebView *view;
    gboolean committed, failed;
    WebKitFindController *find; // Borrowed from view on first use.
    char *queued_query;
    gboolean find_active, find_busy, queued_backwards;
} Page;

static struct {
    GtkWidget *window, *overlay, *clip, *content;
    WebKitWebView *shell;
    WebKitWebContext *sites;
    JSCContext *json;
    GHashTable *pages;
    Page *selected;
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

static gboolean decide_policy(WebKitWebView *view, WebKitPolicyDecision *decision,
                              WebKitPolicyDecisionType type, gpointer data)
{
    WebKitNavigationAction *action = NULL;
    const char *uri = NULL;
    if (type == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION ||
        type == WEBKIT_POLICY_DECISION_TYPE_NEW_WINDOW_ACTION) {
        action = webkit_navigation_policy_decision_get_navigation_action(
            WEBKIT_NAVIGATION_POLICY_DECISION(decision));
        uri = webkit_uri_request_get_uri(webkit_navigation_action_get_request(action));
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
                  visited);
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
    return app.testing || !app.running || app.printing || !page || app.selected != page;
}

static void print_page(Page *page)
{
    if (app.testing || app.printing || app.selected != page)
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
    gboolean visited = FALSE;
    if (event == WEBKIT_LOAD_STARTED) {
        end_find(page);
        page->committed = FALSE;
        page->failed = FALSE;
    } else if (event == WEBKIT_LOAD_COMMITTED) {
        page->find_busy = FALSE;
        page->committed = TRUE;
    } else if (event == WEBKIT_LOAD_FINISHED && page->committed && !page->failed) {
        WebKitWebResource *resource = webkit_web_view_get_main_resource(view);
        WebKitURIResponse *response = resource ? webkit_web_resource_get_response(resource) : NULL;
        guint status = response ? webkit_uri_response_get_status_code(response) : 0;
        visited = status >= 200 && status < 400;
    }
    report(page, event != WEBKIT_LOAD_FINISHED, visited);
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
    page->failed = TRUE;
    return FALSE; // WebKit's error page has no successful HTTP response.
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
        report(page, FALSE, FALSE);
    }
}

static gboolean page_focus(GtkWidget *widget, GdkEventFocus *event, Page *page)
{
    if (app.running && app.selected == page && !app.testing)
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
    g_signal_handlers_disconnect_by_data(page->view, page);
    gtk_widget_destroy(GTK_WIDGET(page->view));
    g_free(page);
}

static gboolean shortcut(GtkWidget *widget, GdkEventKey *event, gpointer data)
{
    guint key = gdk_keyval_to_lower(event->keyval);
    guint mods = event->state & gtk_accelerator_get_default_mod_mask();
    gboolean shift = (mods & GDK_SHIFT_MASK) != 0;
    mods &= ~GDK_SHIFT_MASK;
    const char *cmd = NULL;
    if (mods == GDK_CONTROL_MASK) {
        switch (key) {
        case GDK_KEY_t: cmd = shift ? "reopen" : "new"; break;
        case GDK_KEY_w: case GDK_KEY_F4: cmd = "close"; break;
        case GDK_KEY_l: case GDK_KEY_k: case GDK_KEY_e: cmd = "address"; break;
        case GDK_KEY_r: cmd = "reload"; break;
        case GDK_KEY_f: if (!shift) cmd = "find"; break;
        case GDK_KEY_p: if (!shift) cmd = "print"; break;
        case GDK_KEY_h: cmd = "history"; break;
        case GDK_KEY_d: cmd = "star"; break;
        case GDK_KEY_b: if (shift) cmd = "toggleBar"; break;
        case GDK_KEY_o: if (shift) cmd = "stars"; break;
        case GDK_KEY_Tab: case GDK_KEY_ISO_Left_Tab: cmd = shift ? "prev" : "next"; break;
        case GDK_KEY_Page_Up: cmd = "prev"; break;
        case GDK_KEY_Page_Down: cmd = "next"; break;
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
        case GDK_KEY_Home: cmd = "new"; break;
        }
    } else if (!mods) {
        switch (key) {
        case GDK_KEY_F5: cmd = "reload"; break;
        case GDK_KEY_F6: cmd = "address"; break;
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

void luma_native(const char *action, uint64_t id, const char *value)
{
    if (!app.running)
        return;
    Page *page = g_hash_table_lookup(app.pages, &id);
    if (!strcmp(action, "eval")) {
        webkit_web_view_evaluate_javascript(app.shell, value, -1, NULL, NULL, NULL, NULL, NULL);
    } else if (!strcmp(action, "load") && id && website(value)) {
        if (!page)
            page = create_page(id);
        webkit_web_view_load_uri(page->view, value);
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
    g_hash_table_destroy(app.pages);
    gtk_widget_destroy(app.window);
    g_clear_object(&app.json);
    g_object_unref(app.sites);
    return app.status;
}
