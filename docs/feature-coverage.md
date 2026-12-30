# Desktop feature coverage

Use this checklist alongside the [448-row Chromium command index](chromium-commands.md).
The index includes internal markers and aliases. This page covers user workflows, including features that have no single command. Neither list proves full Chrome compatibility.

The reference is desktop Chrome 159. Compare the [Chrome Help topics](https://support.google.com/chrome/?hl=en), [keyboard shortcuts](https://support.google.com/chrome/answer/157179?hl=en) and [pinned command definitions](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h).
Google account integration has separate [access requirements](https://www.chromium.org/developers/how-tos/api-keys/#signing-in-to-chromium-is-restricted).

**Route** means there is an implementation to exercise. **Partial** means a known limitation remains. **Gap** means Luma does not implement this workflow. **Review** needs an engine or manual check. **Service** requires an external service or product decision. A route does not guarantee the same behavior as Chrome.

## Daily browsing

| Workflow | Windows | macOS | Linux | Check or missing behavior |
| --- | --- | --- | --- | --- |
| Open a URL or search from the address bar | Route | Route | Route | Check domains, ports and encoded queries in [address handling](../src/library.rs). |
| Search engine choice | Route | Route | Route | Choose a preset or [use a saved HTTPS shortcut by default](../bench/default_search.py). |
| Local address suggestions | Partial | Partial | Partial | [Six distinct matches](../bench/omnibox.py). No synced suggestions. |
| Address-bar actions | Partial | Partial | Partial | [Search tabs, bookmarks, history and reading list](../bench/scoped_search.py) with `@`. [Open local panels](../bench/local_addresses.py) with `luma://`. |
| Back, forward, reload and stop | Route | Route | Route | [Tab history](../bench/page_history.py), [forced reload and retry after a connection reset](../src/smoke.rs). Retry only repeats eligible direct GETs. |
| Open local files | Gap | Gap | Gap | Define isolated file handling before accepting local URLs. |
| Find on page | Route | Route | Route | Test mixed case, next, previous, no results, clear and Escape. |
| Print and save to PDF | Partial | Partial | Partial | Dialog entry points exist. Check cancellation, page ranges, printers and PDF output manually. |
| Zoom for a site | Route | Route | Route | Change zoom and revisit a host. Check default zoom separately. |
| Full screen | Route | Route | Route | Check browser controls and embedded video exit independently. |
| Save complete web page | Gap | Gap | Gap | Check offline resources and links after closing the tab. |
| Share a page, selected text or a QR code | Partial | Partial | Partial | [Copy a cleaned address or show a QR code](../bench/share_page.py). No selection sharing. |
| Page translation | Gap | Gap | Gap | Interface language and page translation are distinct. |
| PDF viewing and annotations | Review | Review | Review | Check built-in viewer controls and saving across the three engines. |
| Reader mode and read aloud | Gap | Gap | Gap | Test documents, text size and keyboard access. |
| Offline reading list | Partial | Partial | Partial | [Save separate reading links](../bench/reading_list.py) and mark them read or unread. No offline page copies. |
| Page source and developer tools | Partial | Gap | Gap | [Windows](../src/browser.rs) exposes WebView2 developer tools. |

## Tabs, windows and profiles

| Workflow | Windows | macOS | Linux | Check or missing behavior |
| --- | --- | --- | --- | --- |
| Create, select, duplicate and close a tab | Route | Route | Route | [Windows](../src/browser.rs) and [WebKit](../src/desktop.rs) have independent tab models. |
| Reopen closed tabs | Partial | Partial | Partial | [Search recent tabs](../bench/recent_tabs.py) or reopen the last address with its pin and position. Session history and form state are separate work. |
| Reorder and search tabs | Route | Route | Route | [Move tabs](../bench/tabs.py), [scroll](../bench/tab_scrolling.py) and [search 5,000 tabs by keyboard](../bench/tab_search.py). |
| Pin tabs in the strip | Route | Route | Route | [Tab order](../src/tab_order.rs) preserves the pinned prefix. Recovery applies the same URL filters to both groups. |
| Multi-select tabs | Route | Route | Route | [Mark a range or individual tabs](../bench/marked_tabs.py) to move, pin, unpin, bookmark, close or unload. |
| Tab groups | Partial | Partial | Partial | [Name, color and filter groups](../bench/tab_groups.py) or [collapse them](../bench/group_collapse.py). [Bookmark a group](../bench/tab_groups.py) or [reopen a folder as a group](../bench/folder_append.py). Groups last for this window. |
| Close other tabs and tabs to the right | Route | Route | Route | [Group close](../src/tab_order.rs) checks the confirmed targets and skips pins. Reopen eligible URLs one at a time. |
| Side-by-side tabs | Gap | Gap | Gap | Verify independent focus, navigation and split resizing. |
| Move tabs between windows | Gap | Gap | Gap | Requires multiple windows in the same profile. |
| New window | Gap | Gap | Gap | The current profile has a single writer. |
| Restore after exit or crash | Partial | Partial | Partial | [Recovery](../src/session.rs) filters URLs and loads background tabs on demand. |
| Sleep or discard inactive tabs | Partial | Partial | Partial | [Unload background tabs](../bench/tabs.py) after confirmation. Windows also offers [optional idle pausing](../bench/idle_settings.py). |
| Per-tab mute | Route | Gap | Route | Check reload and reactivation. Site-wide mute rules are separate. |
| Global media controls and picture-in-picture | Review | Review | Review | Check playback controls and media keys on physical desktops. |
| Guest browsing | Gap | Gap | Gap | Needs distinct temporary state and cleanup after crashes. |
| Private windows | Gap | Gap | Gap | Verify storage isolation, history, downloads and recovery before offering this mode. |
| Profile chooser and management | Gap | Gap | Gap | Test profile separation and blocked concurrent writes. |
| Browser account and Google sync | Service | Service | Service | Website sign-in does not grant Chrome Sync access. |
| Send tabs and browse other devices | Gap | Gap | Gap | Requires an explicit paired-device design. |

## Personal data and settings

| Workflow | Windows | macOS | Linux | Check or missing behavior |
| --- | --- | --- | --- | --- |
| Add, show and remove bookmarks | Route | Route | Route | [Tests](../bench/bookmark_edit.py) cover duplicate URLs, editing, nested folders and stale tab lists. The [list benchmark](../bench/bookmark_list.py) checks filtering across batches. |
| Manage bookmark folders | Partial | Partial | Partial | [Open](../bench/bookmark_folder.py), [rename](../bench/folder_rename.py) or [reorder](../bench/folder_order.py) sibling folders. Empty folders are unsupported. |
| Import and export bookmarks | Route | Route | Route | [HTML file transfer](../bench/bookmark_transfer.py) with preview and confirmation. [Parser tests](../src/bookmark_html.rs) cover limits, duplicate names and nested folders. |
| History list, search and remove | Route | Route | Route | Local history has a 400-entry cap. |
| Filter history by date, site or visit group | Partial | Partial | Partial | [Sort sites by page count](../bench/history_groups.py) or [filter by date and site](../bench/history_filters.py). No topic groups. |
| Clear history and recovery | Route | Route | Route | [Tests](../bench/history_filters.py) cover filtered deletion, cancellation and new visits during confirmation. |
| Clear cookies, site storage and cached files | Gap | Gap | Gap | Require clear scope, time range and confirmation. |
| Save and manage downloads | Partial | Partial | Partial | Windows opens WebView2. Mac and Linux support save, progress, cancel and reveal. [Tests](../bench/downloads.py) cover the panel. Check dialogs and file managers manually. Resume and retry are missing on WebKit. |
| Password prompts and local import | Partial | Gap | Gap | [Windows vault](../src/vault.rs) supports explicit CSV import. Imported records are separate from engine autofill. |
| Passkeys and password health | Review | Review | Review | Platform support needs verification. No Luma health dashboard. |
| Address autofill | Gap | Gap | Gap | Require consent and per-profile management. |
| Payment methods and virtual cards | Service | Service | Service | Provider and availability constraints require separate review. |
| Default browser registration | Gap | Gap | Gap | Only register through a deliberate user action. |
| Custom home and startup URLs | Route | Route | Route | [Choose a Home address](../bench/home_control.py) independently of [startup pages](../bench/startup_pages.py). Both accept simple HTTPS addresses. |
| New-tab shortcuts and themes | Route | Route | Route | Check add, edit, remove, system theme and custom colors. |
| Toolbar customization | Partial | Partial | Partial | [Search Settings](../bench/settings_search.py) to toggle Home and the bookmarks bar. No toolbar editor. |
| Language preferences | Partial | Partial | Partial | English default, optional Spanish and Russian UI. Check page-language negotiation separately. |
| Accessibility | Review | Review | Review | [Move focus](../bench/toolbar_focus.py) between controls and content. Test physical keyboards, screen readers, high contrast and 200% scaling. |
| Reset and portable export | Gap | Gap | Gap | Confirm each affected category and preserve a recovery path. |

## Permissions, services and platform integration

| Workflow | Windows | macOS | Linux | Check or missing behavior |
| --- | --- | --- | --- | --- |
| Site identity and certificate viewer | Partial | Partial | Partial | The page address is visible. A full connection panel is missing. |
| Site permission dashboard | Gap | Gap | Gap | Show and revoke grants by origin. |
| Camera, microphone and screen sharing | Review | Review | Review | Test prompts, denial, active indicators and revocation. |
| Location, clipboard and notifications | Review | Review | Review | Test each origin and OS permission independently. |
| USB, serial, Bluetooth and HID | Review | Review | Review | Check compatibility and consent before claiming support. |
| Tracking protections and cookie controls | Review | Review | Review | Distinguish engine defaults from controls exposed in Luma. |
| Unsafe site and download warnings | Review | Review | Review | Review engine handling and visible warnings with benign fixtures. |
| Proxy, DNS and network preferences | Review | Review | Review | Document OS inheritance and missing controls. |
| Energy and memory controls | Partial | Partial | Partial | Manual unloading on all platforms. Windows adds an [optional lower memory target](../bench/memory_settings.py) for hidden tabs. |
| Install and manage extensions | Gap | Gap | Gap | Define permission prompts, isolation, updates and removal. |
| Chrome Web Store integration | Service | Service | Service | Do not promise store compatibility based on engine choice. |
| Install web apps and shortcuts | Gap | Gap | Gap | Check manifest processing, launch mode, app identity and removal. |
| Cast and remote playback | Gap | Gap | Gap | Require user-selected devices and explicit sharing. |
| Side panel and visual search | Gap | Gap | Gap | Keep local UI and external image processing distinct. |
| Shopping, AI and account-linked tools | Service | Service | Service | Availability depends on provider, account and region. |
| Enterprise policies and parental controls | Review | Review | Review | Separate OS restrictions from browser management features. |
| Crash reports, component updates and browser updates | Partial | Partial | Partial | [Release CI](../.github/workflows/desktop.yml) publishes packages. Luma has no automatic application updater. |

## Keeping the comparison honest

When a workflow changes, update this file and its command rows together. Link the implementation, add a repeatable test and record manual gaps. Use synthetic profiles and local fixtures for automated runs. Do not use a working browser profile as test data.

Run `python scripts/check-commands.py` to verify row identity, order and evidence links. Pass `--header path/to/chrome_command_ids.h` to compare with the pinned public source file. See [benchmarks](benchmarks.md) for measured performance and methodology.
