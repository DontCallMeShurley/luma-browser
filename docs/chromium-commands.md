# Chromium desktop command inventory

This audit tracks **448 definitions** in [Chromium 159.0.8154.113’s command header](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h).
The baseline for the three platform columns is [Luma at 64728d8](https://github.com/DontCallMeShurley/luma-browser/tree/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e).
Selected rows include later changes through 0.35.0. See also [features outside this header](feature-coverage.md).
The count includes platform branches, aliases, reserved ranges and menu placeholders.
It measures how much of this one file is indexed. It cannot establish how many Chrome features Luma implements.

Use the line number to open the original definition. Hover over the number or search the Markdown source for the exact `IDC_` name.
The last column links to Luma handlers, interface controls or test cases at the audited revision.
Those links identify source evidence. This review did not execute every command on each operating system.

| Status | Meaning |
| --- | --- |
| Mapped | Luma has a direct route for the named action. Shortcuts, behavior in unusual cases and visual details may differ. |
| Partial | A related action exists with the limitation in the notes. |
| Gap | The audited Luma command paths lack this control or capability. |
| Review | Evidence is incomplete. A runtime, keyboard, native menu or platform check may be needed. |
| Platform | The reference targets a different operating system. |
| External | The action depends on an external product, service or integration. This records a dependency and gives no credit for support. |
| Internal | The reference is a development or diagnostic operation. |
| Marker | The definition identifies a boundary, alias, dynamic slot or structural menu entry. |

The [Windows dispatcher][w-dispatch], [WebKit dispatcher][k-dispatch] and [shared menu][menu] are the starting points for checking gaps.
Page context menus can also come from the embedded engine. Test those on each platform before changing a **Review** entry.
The page-menu sections below refer to actions in that menu, even when similar commands exist elsewhere.

## Command status by platform

| Platform | Mapped | Partial | Gap | Review | Platform-specific | External | Internal | Marker |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows | 57 | 47 | 114 | 86 | 16 | 68 | 7 | 53 |
| macOS | 57 | 38 | 125 | 84 | 16 | 68 | 7 | 53 |
| Linux | 53 | 39 | 122 | 89 | 17 | 68 | 7 | 53 |

Each row counts all 448 definitions. **Platform-specific** counts definitions for a different operating system. A mapped command may still have gaps in the [full workflow](feature-coverage.md).

## Verify the inventory

Run the [offline checker](../scripts/check-commands.py) from the repository root.
With full Git history, the second command verifies each pinned source file and line range and compares the rows with your local copy of the upstream header.
Neither command launches a browser. The checker validates row identities, status names and evidence references. It also checks the workflow baseline and prints counts for each platform.
It cannot decide whether an implementation behaves like Chrome.

```sh
python scripts/check-commands.py
python scripts/check-commands.py --evidence --header chrome_command_ids.h
```

## Sections

- [Addresses and navigation](#addresses-and-navigation)
- [Windows and tab selection](#windows-and-tab-selection)
- [Window layouts and platform controls](#window-layouts-and-platform-controls)
- [Installed apps and user desktops](#installed-apps-and-user-desktops)
- [Tab groups](#tab-groups)
- [Page tools and sharing](#page-tools-and-sharing)
- [Forms, payments and targeted tabs](#forms-payments-and-targeted-tabs)
- [Clipboard, page search and profiles](#clipboard-page-search-and-profiles)
- [Zoom and keyboard focus](#zoom-and-keyboard-focus)
- [Browser tools and settings](#browser-tools-and-settings)
- [Updates and optional tools](#updates-and-optional-tools)
- [Side panels, search and device tabs](#side-panels-search-and-device-tabs)
- [Spelling and writing direction](#spelling-and-writing-direction)
- [Page menus for links](#page-menus-for-links)
- [Page menus for images and media](#page-menus-for-images-and-media)
- [Page menus for text and editing](#page-menus-for-text-and-editing)
- [Page menus for frames and services](#page-menus-for-frames-and-services)
- [Bookmark bar actions](#bookmark-bar-actions)
- [Sharing, casting and the system tray](#sharing-casting-and-the-system-tray)
- [Handlers, accessibility and diagnostics](#handlers-accessibility-and-diagnostics)
- [Autofill, captions and toolbar controls](#autofill-captions-and-toolbar-controls)
- [Address bar tools and skills](#address-bar-tools-and-skills)
- [Menu boundaries and structural entries](#menu-boundaries-and-structural-entries)

## Addresses and navigation

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [19](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L19 "IDC_MinimumLabelValue") | Lower boundary for fixed labels | Marker | Marker | Marker | Label boundary |
| [26](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L26 "IDC_BACK") | Go back | Mapped | Mapped | Mapped | [Windows][w-nav] · [WebKit][k-nav] · [Tests][navtest] · [Tests][k-doc] |
| [27](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L27 "IDC_FORWARD") | Go forward | Mapped | Mapped | Mapped | [Windows][w-nav] · [WebKit][k-nav] · [Tests][navtest] |
| [28](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L28 "IDC_RELOAD") | Reload the page | Mapped | Mapped | Mapped | [Windows][w-nav] · [WebKit][k-nav] |
| [29](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L29 "IDC_HOME") | Navigate to the home page | Mapped | Mapped | Mapped | [Home][home32] uses the current tab. Alt+Home on Windows and Linux or ⇧⌘H on macOS. |
| [30](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L30 "IDC_OPEN_CURRENT_URL") | Open the entered address | Mapped | Mapped | Mapped | [Input][search] · [Windows][w-go] · [WebKit][k-go] |
| [31](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L31 "IDC_STOP") | Stop loading | Mapped | Mapped | Mapped | [Windows][w-nav] · [WebKit][k-nav] · [macOS][m-view] |
| [32](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L32 "IDC_RELOAD_BYPASSING_CACHE") | Reload without using cached resources | Mapped | Partial | Mapped | [Windows][bypass-win] · [WebKit][bypass-host] · [Linux][bypass-linux] · [Test][bypass-test]. [macOS][bypass-mac] asks the origin to revalidate cached resources. |
| [33](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L33 "IDC_RELOAD_CLEARING_CACHE") | Clear the cache and reload | Gap | Gap | Gap | [Reload][bypass-test] leaves the rest of the cache in place. |

## Windows and tab selection

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [36](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L36 "IDC_NEW_WINDOW") | Open a new window | Gap | Gap | Gap | No separate window mode in the browser commands. |
| [37](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L37 "IDC_NEW_INCOGNITO_WINDOW") | Open an incognito window | Gap | Gap | Gap | No separate window mode in the browser commands. |
| [38](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L38 "IDC_NEW_ISOLATED_WINDOW") | Open an isolated window | Gap | Gap | Gap | No separate window mode in the browser commands. |
| [39](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L39 "IDC_CLOSE_WINDOW") | Close the window | Mapped | Mapped | Mapped | [Windows][w-win] · [WebKit][k-new] |
| [40](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L40 "IDC_NEW_TAB") | Open a tab | Mapped | Mapped | Mapped | [Windows][w-new] · [WebKit][k-new] · [Tests][newtest] · [Tests][k-doc] |
| [41](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L41 "IDC_CLOSE_TAB") | Close a tab | Mapped | Mapped | Mapped | [Windows][w-close] · [WebKit][k-close] |
| [42](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L42 "IDC_SELECT_NEXT_TAB") | Select the next tab | Mapped | Mapped | Mapped | [Windows][w-new] · [WebKit][k-new] |
| [43](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L43 "IDC_SELECT_PREVIOUS_TAB") | Select the previous tab | Mapped | Mapped | Mapped | [Windows][w-new] · [WebKit][k-new] |
| [44](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L44 "IDC_CYCLE_TO_NEXT_TAB") | Cycle forward through tabs | Partial | Partial | Partial | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] Uses adjacent tabs in strip order. |
| [45](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L45 "IDC_CYCLE_TO_PREV_TAB") | Cycle backward through tabs | Partial | Partial | Partial | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] Uses adjacent tabs in strip order. |
| [46](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L46 "IDC_SELECT_TAB_0") | Select tab 1 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [47](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L47 "IDC_SELECT_TAB_1") | Select tab 2 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [48](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L48 "IDC_SELECT_TAB_2") | Select tab 3 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [49](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L49 "IDC_SELECT_TAB_3") | Select tab 4 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [50](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L50 "IDC_SELECT_TAB_4") | Select tab 5 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [51](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L51 "IDC_SELECT_TAB_5") | Select tab 6 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [52](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L52 "IDC_SELECT_TAB_6") | Select tab 7 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [53](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L53 "IDC_SELECT_TAB_7") | Select tab 8 | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [54](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L54 "IDC_SELECT_LAST_TAB") | Select the last tab | Mapped | Mapped | Mapped | [Windows][w-keys] · [macOS][m-keys] · [Linux][l-keys] · [Windows][w-new] · [WebKit][k-new] |
| [55](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L55 "IDC_DUPLICATE_TAB") | Duplicate the active tab | Partial | Partial | Partial | [Windows][w-new] · [WebKit][k-new] · [Tabs][context] Duplicates the address only. |
| [56](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L56 "IDC_RESTORE_TAB") | Reopen a closed tab | Partial | Partial | Partial | [Windows][w-new] · [WebKit][k-new] · [Tests][history-test] Reopens a stored URL. |
| [57](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L57 "IDC_SHOW_AS_TAB") | Convert a window into a tab | Gap | Gap | Gap | No conversion between a popup and a tab. |
| [58](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L58 "IDC_FULLSCREEN") | Switch full screen on or off | Mapped | Mapped | Mapped | [Windows][w-fs] · [macOS][m-view] · [Linux][l-full] |
| [59](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L59 "IDC_EXIT") | Quit the browser | Mapped | Mapped | Mapped | [Menu][exit] · [Windows][w-win] · [WebKit][k-new] |
| [60](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L60 "IDC_MOVE_TAB_NEXT") | Move the tab one place right | Mapped | Mapped | Mapped | [Menu][tab-menu] · [Windows][tab-move-win] · [WebKit][tab-move-wk] · [Tests][tab-control-tests] Stops at the pinned boundary. |
| [61](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L61 "IDC_MOVE_TAB_PREVIOUS") | Move the tab one place left | Mapped | Mapped | Mapped | [Menu][tab-menu] · [Windows][tab-move-win] · [WebKit][tab-move-wk] · [Tests][tab-control-tests] Stops at the pinned boundary. |
| [62](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L62 "IDC_SEARCH") | Start a search | Mapped | Mapped | Mapped | [Input][search] · [Search][searchengine] · [Windows][w-go] · [WebKit][k-go] |
| [63](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L63 "IDC_MINIMIZE_WINDOW") | Minimize the window | Mapped | Mapped | Review | [Windows][w-win] · [macOS][m-win] Linux window manager unverified. |
| [64](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L64 "IDC_MAXIMIZE_WINDOW") | Maximize the window | Mapped | Partial | Review | [Frame][w-frame] · [macOS][m-win] macOS offers window zoom. |
| [65](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L65 "IDC_NAME_WINDOW") | Name the window | Gap | Gap | Gap | No user-assigned window names. |

## Window layouts and platform controls

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [67](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L67 "IDC_TOGGLE_MULTITASK_MENU") | Toggle the multitasking menu | Platform | Platform | Platform | ChromeOS only. |
| [71](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L71 "IDC_USE_SYSTEM_TITLE_BAR") | Choose system window decorations | Platform | Platform | Gap | [WebKit][disabled] Linux uses a system title bar without a toggle. |
| [75](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L75 "IDC_RESTORE_WINDOW") | Restore a maximized window | Mapped | Platform | Review | [Frame][w-frame] Windows and Linux only. |
| [79](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L79 "IDC_MOVE_WINDOW") | Move the window | Partial | Platform | Platform | [Frame][w-frame] · [Tabs][tab-click] Windows drag handles. |
| [80](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L80 "IDC_SIZE_WINDOW") | Resize the window | Partial | Platform | Platform | [Frame][w-frame] · [Tabs][tab-click] Windows drag handles. |
| [83](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L83 "IDC_OPEN_IN_PWA_WINDOW") | Open in an installed web app | Gap | Gap | Gap | No installed-app, extra-window, split or vertical tab command. |
| [84](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L84 "IDC_MOVE_TAB_TO_NEW_WINDOW") | Move a tab to a new window | Gap | Gap | Gap | No installed-app, extra-window, split or vertical tab command. |
| [85](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L85 "IDC_NEW_SPLIT_TAB") | Start a split tab | Gap | Gap | Gap | No installed-app, extra-window, split or vertical tab command. |
| [86](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L86 "IDC_TOGGLE_VERTICAL_TABS") | Switch to vertical tabs | Gap | Gap | Gap | No installed-app, extra-window, split or vertical tab command. |
| [87](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L87 "IDC_VERTICAL_TABS_SEND_FEEDBACK") | Send feedback on vertical tabs | External | External | External | Chrome feedback channel. |
| [88](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L88 "IDC_TOGGLE_VERTICAL_TABS_EXPAND_ON_HOVER") | Expand vertical tabs on hover | Gap | Gap | Gap | No installed-app, extra-window, split or vertical tab command. |
| [89](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L89 "IDC_TOGGLE_VERTICAL_TABS_COLLAPSE") | Collapse the vertical tab strip | Gap | Gap | Gap | No installed-app, extra-window, split or vertical tab command. |
| [91](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L91 "IDC_TOGGLE_MULTISELECT") | Toggle multiple selection | Platform | Platform | Platform | Android only. |
| [92](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L92 "IDC_OPEN_TAB_STRIP_CONTEXT_MENU") | Open the tab strip context menu | Platform | Platform | Platform | Android only. |
| [93](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L93 "IDC_REORDER_TAB_STRIP_ITEM_LEFT") | Move a tab strip item left | Platform | Platform | Platform | Android only. |
| [94](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L94 "IDC_REORDER_TAB_STRIP_ITEM_RIGHT") | Move a tab strip item right | Platform | Platform | Platform | Android only. |

## Installed apps and user desktops

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [98](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L98 "IDC_COPY_URL") | Copy a web app page address | Partial | Partial | Partial | [Page][site] Copies an ordinary tab address. |
| [99](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L99 "IDC_OPEN_IN_CHROME") | Open a web app page in Chrome | Partial | Gap | Gap | [Windows][w-open] · [WebKit][disabled] Windows hands off a regular page. |
| [100](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L100 "IDC_WEB_APP_SETTINGS") | Open a web app’s settings | Gap | Gap | Gap | No installed web app manager. |
| [101](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L101 "IDC_WEB_APP_MENU_APP_INFO") | Show installed app details | Gap | Gap | Gap | No installed web app manager. |
| [102](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L102 "IDC_WEB_APP_UPGRADE_DIALOG") | Review a web app upgrade | Gap | Gap | Gap | No installed web app manager. |
| [103](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L103 "IDC_UNINSTALL_WEB_APP") | Remove a web app | Gap | Gap | Gap | No installed web app manager. |
| [107](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L107 "IDC_VISIT_DESKTOP_OF_LRU_USER_2") | Move to recent user 2 | Platform | Platform | Platform | ChromeOS only. |
| [108](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L108 "IDC_VISIT_DESKTOP_OF_LRU_USER_3") | Move to recent user 3 | Platform | Platform | Platform | ChromeOS only. |
| [109](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L109 "IDC_VISIT_DESKTOP_OF_LRU_USER_4") | Move to recent user 4 | Platform | Platform | Platform | ChromeOS only. |
| [110](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L110 "IDC_VISIT_DESKTOP_OF_LRU_USER_5") | Move to recent user 5 | Platform | Platform | Platform | ChromeOS only. |
| [111](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L111 "IDC_VISIT_DESKTOP_OF_LRU_USER_NEXT") | First recent user destination | Marker | Marker | Marker | ChromeOS alias of line 107. |
| [112](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L112 "IDC_VISIT_DESKTOP_OF_LRU_USER_LAST") | Last recent user destination | Marker | Marker | Marker | ChromeOS alias of line 110. |

## Tab groups

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [116](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L116 "IDC_ADD_NEW_TAB_TO_GROUP") | Open a new tab in a group | Partial | Partial | Partial | Create a tab, then [assign it to a group][groups29]. |
| [117](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L117 "IDC_CREATE_NEW_TAB_GROUP") | Create a tab group | Mapped | Mapped | Mapped | [Create a group][groups29] from one or more unpinned tabs. |
| [118](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L118 "IDC_FOCUS_NEXT_TAB_GROUP") | Focus the next group | Partial | Partial | Partial | [Cycle forward in Search tabs][groups29]. Press Enter to select a result. |
| [119](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L119 "IDC_FOCUS_PREV_TAB_GROUP") | Focus the previous group | Partial | Partial | Partial | [Cycle backward in Search tabs][groups29]. Press Enter to select a result. |
| [120](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L120 "IDC_CLOSE_TAB_GROUP") | Close a tab group | Partial | Partial | Partial | [Mark the group][groups29], then close marked tabs. One tab must remain. |
| [121](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L121 "IDC_GROUP_UNGROUPED_TABS") | Group the ungrouped tabs | Gap | Gap | Gap | No command to group all ungrouped tabs at once. |
| [122](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L122 "IDC_ADD_NEW_TAB_RECENT_GROUP") | Add a new tab to a recent group | Gap | Gap | Gap | No recent group picker when creating a tab. |

## Page tools and sharing

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [125](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L125 "IDC_BOOKMARK_THIS_TAB") | Bookmark this page | Mapped | Mapped | Mapped | [Windows][w-star] · [WebKit][k-star] · [Tests][k-doc] |
| [126](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L126 "IDC_BOOKMARK_ALL_TABS") | Bookmark every tab | Mapped | Mapped | Mapped | [All tabs][bm-code] · [Tests][bm-edit] Save open pages, including sleeping tabs, to a new folder. |
| [127](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L127 "IDC_VIEW_SOURCE") | View page source | Review | Review | Review | Embedded engine action requires verification. |
| [128](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L128 "IDC_PRINT") | Print the page | Partial | Partial | Partial | [Windows][w-print] · [Mac][m-print] · [Linux][l-print] Native dialog routes are wired. Physical printing requires a manual check. |
| [129](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L129 "IDC_SAVE_PAGE") | Save a local copy of the page | Review | Review | Review | Embedded engine action requires verification. |
| [130](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L130 "IDC_EMAIL_PAGE_LOCATION") | Email the page address | Gap | Gap | Gap | — |
| [131](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L131 "IDC_BASIC_PRINT") | Print through the system dialog | Gap | Partial | Partial | [Mac][m-print] · [Linux][l-print] System dialogs on WebKit. Windows opens browser preview. |
| [132](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L132 "IDC_SAVE_CREDIT_CARD_FOR_PAGE") | Save card details for the page | Gap | Gap | Gap | — |
| [133](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L133 "IDC_SHOW_TRANSLATE") | Show translation options | Review | Review | Review | Embedded engine action requires verification. |
| [134](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L134 "IDC_MANAGE_PASSWORDS_FOR_PAGE") | Manage passwords for this site | Partial | Gap | Gap | [Passwords][passwords] · [Windows][w-vault] Windows can access matching imported logins. |
| [135](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L135 "IDC_ROUTE_MEDIA") | Cast or route media | Gap | Gap | Gap | — |
| [136](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L136 "IDC_WINDOW_MUTE_SITE") | Mute the current site | Partial | Gap | Partial | [Tabs][context] · [Windows][w-mute] · [Linux][l-mute] Mute applies to one tab. |
| [137](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L137 "IDC_WINDOW_PIN_TAB") | Pin the current tab | Mapped | Mapped | Mapped | [Order][pins] · [Menus][tab-checks] · [Recovery][pin-state] |
| [138](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L138 "IDC_WINDOW_GROUP_TAB") | Group the current tab | Gap | Gap | Gap | — |
| [139](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L139 "IDC_SEND_TAB_TO_SELF") | Send this tab to another device | External | External | External | Requires a device-sharing service. |
| [140](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L140 "IDC_FOCUS_THIS_TAB") | Focus this tab | Review | Review | Review | Focus semantics need verification. |
| [141](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L141 "IDC_FAKE_PAGE_ACTION_FOR_DEBUG") | Simulate a page action for debugging | Internal | Internal | Internal | Developer fixture. |
| [142](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L142 "IDC_QRCODE_GENERATOR") | Generate a QR code | Partial | Partial | Partial | [Local QR preview][qr34] for the page without query or fragment. No image export. |
| [143](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L143 "IDC_WINDOW_CLOSE_TABS_TO_RIGHT") | Close tabs to the right | Mapped | Mapped | Mapped | [Confirm][group-close] · [Windows][w-close-many] · [WebKit][k-close-many] Pinned tabs stay open. |
| [144](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L144 "IDC_WINDOW_CLOSE_OTHER_TABS") | Close all other tabs | Mapped | Mapped | Mapped | [Confirm][group-close] · [Windows][w-close-many] · [WebKit][k-close-many] Pinned tabs stay open. |
| [145](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L145 "IDC_NEW_TAB_TO_RIGHT") | Insert a tab on the right | Mapped | Mapped | Mapped | [Menu][tab-menu] · [Windows][tab-add-win] · [WebKit][tab-add-wk] · [Tests][tab-native-tests] New tabs follow the pinned group. |

## Forms, payments and targeted tabs

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [146](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L146 "IDC_SAVE_AUTOFILL_ADDRESS") | Save an autofill address | Gap | Gap | Gap | No corresponding browser command. |
| [147](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L147 "IDC_OFFERS_AND_REWARDS_FOR_PAGE") | Show offers and rewards | Gap | Gap | Gap | No corresponding browser command. |
| [148](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L148 "IDC_SHARING_HUB") | Open sharing controls | Partial | Partial | Partial | [Copy or share][share34] from the menu. No system share sheet. |
| [149](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L149 "IDC_FILLED_CARD_INFORMATION") | View details for a filled card | Gap | Gap | Gap | No corresponding browser command. |
| [150](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L150 "IDC_SHARING_HUB_SCREENSHOT") | Capture a screenshot for sharing | Gap | Gap | Gap | No corresponding browser command. |
| [151](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L151 "IDC_VIRTUAL_CARD_ENROLL") | Enroll a virtual card | Gap | Gap | Gap | No corresponding browser command. |
| [152](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L152 "IDC_SAVE_IBAN_FOR_PAGE") | Save an IBAN | Gap | Gap | Gap | No corresponding browser command. |
| [153](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L153 "IDC_AUTOFILL_MANDATORY_REAUTH") | Require authentication for autofill | Gap | Gap | Gap | No corresponding browser command. |
| [154](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L154 "IDC_SHOW_PASSWORD_MANAGER") | Open the password manager | Partial | Gap | Gap | [Passwords][passwords] · [Windows][w-vault] · [Tests][vault-test] Windows import vault and save preferences. |
| [155](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L155 "IDC_SHOW_PAYMENT_METHODS") | Review payment methods | Gap | Gap | Gap | — |
| [156](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L156 "IDC_ORGANIZE_TABS") | Organize tabs | Gap | Gap | Gap | — |
| [157](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L157 "IDC_SEND_SHARED_TAB_GROUP_FEEDBACK") | Send feedback on shared groups | External | External | External | Shared group feedback service. |
| [158](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L158 "IDC_SHOW_IDENTITY_DOCS") | View identity documents | Gap | Gap | Gap | — |
| [159](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L159 "IDC_SHOW_TRAVEL") | View travel information | Gap | Gap | Gap | — |
| [160](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L160 "IDC_SHOW_CONTACT_INFO") | View contact information | Gap | Gap | Gap | — |
| [164](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L164 "IDC_MUTE_TARGET_SITE") | Mute the selected tab’s site | Partial | Gap | Partial | [Tabs][context] · [Windows][w-mute] · [Linux][l-mute] Mute applies to one tab. |
| [165](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L165 "IDC_PIN_TARGET_TAB") | Pin a chosen tab | Gap | Gap | Gap | — |
| [166](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L166 "IDC_GROUP_TARGET_TAB") | Group a chosen tab | Gap | Gap | Gap | — |
| [167](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L167 "IDC_DUPLICATE_TARGET_TAB") | Duplicate a chosen tab | Partial | Partial | Partial | [Windows][w-new] · [WebKit][k-new] · [Tabs][context] Duplicates the address only. |

## Clipboard, page search and profiles

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [170](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L170 "IDC_CUT") | Cut a selection | Review | Mapped | Review | [macOS][m-edit] Native edit menu on macOS. |
| [171](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L171 "IDC_COPY") | Copy a selection | Review | Mapped | Review | [macOS][m-edit] Native edit menu on macOS. |
| [172](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L172 "IDC_PASTE") | Paste clipboard contents | Review | Mapped | Review | [macOS][m-edit] Native edit menu on macOS. |
| [175](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L175 "IDC_FIND") | Find text on the page | Mapped | Mapped | Mapped | [Find bar][find-bar] · [WebView2][w-find] · [WebKit][k-find] · [Test][find-test] |
| [176](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L176 "IDC_FIND_NEXT") | Find the next match | Mapped | Mapped | Mapped | [Find bar][find-bar] · [Test][find-test] Enter in the search field or the down arrow button. |
| [177](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L177 "IDC_FIND_PREVIOUS") | Find the previous match | Mapped | Mapped | Mapped | [Find bar][find-bar] · [Test][find-test] Shift+Enter in the search field or the up arrow button. |
| [178](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L178 "IDC_CLOSE_FIND_OR_STOP") | Dismiss search or stop loading | Partial | Partial | Partial | [Test][find-test] Escape closes search. [Stop][escape] depends on focus. |
| [181](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L181 "IDC_CUSTOMIZE_CHROME") | Customize the browser | Partial | Partial | Partial | [Settings][settings] Offers themes and shortcut preferences. |
| [182](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L182 "IDC_CLOSE_PROFILE") | Close the profile | Gap | Gap | Gap | Single local profile. |
| [183](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L183 "IDC_MANAGE_GOOGLE_ACCOUNT") | Manage a Google Account | External | External | External | Google account or sync service. |
| [184](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L184 "IDC_SHOW_SYNC_SETTINGS") | Open legacy sync preferences | External | External | External | Legacy Chrome sync entry. |
| [185](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L185 "IDC_TURN_ON_SYNC") | Enable legacy synchronization | External | External | External | Legacy Chrome sync entry. |
| [186](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L186 "IDC_SHOW_SIGNIN_WHEN_PAUSED") | Sign in after synchronization pauses | External | External | External | Google account or sync service. |
| [187](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L187 "IDC_OPEN_GUEST_PROFILE") | Browse as a guest | Gap | Gap | Gap | Single local profile. |
| [188](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L188 "IDC_ADD_NEW_PROFILE") | Add a profile | Gap | Gap | Gap | Single local profile. |
| [189](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L189 "IDC_MANAGE_CHROME_PROFILES") | Manage browser profiles | Gap | Gap | Gap | Single local profile. |
| [190](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L190 "IDC_SHOW_SIGNIN") | Open sign-in | External | External | External | Google account or sync service. |
| [191](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L191 "IDC_SHOW_SYNC_PASSPHRASE_DIALOG") | Enter the synchronization passphrase | External | External | External | Google account or sync service. |

## Zoom and keyboard focus

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [194](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L194 "IDC_ZOOM_PLUS") | Increase page zoom | Mapped | Mapped | Mapped | [Zoom][zoom] · [Windows][w-nav] · [WebKit][k-nav] |
| [195](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L195 "IDC_ZOOM_NORMAL") | Reset page zoom | Mapped | Mapped | Mapped | [Zoom][zoom] · [Windows][w-nav] · [WebKit][k-nav] |
| [196](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L196 "IDC_ZOOM_MINUS") | Decrease page zoom | Mapped | Mapped | Mapped | [Zoom][zoom] · [Windows][w-nav] · [WebKit][k-nav] |
| [199](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L199 "IDC_FOCUS_TOOLBAR") | Focus the toolbar | Mapped | Mapped | Mapped | [First enabled toolbar control][focus34]. Shift+Alt+T or the Mac View menu. |
| [200](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L200 "IDC_FOCUS_LOCATION") | Focus the address field | Mapped | Mapped | Mapped | [Address][address] · [Windows][w-keys] · [macOS][m-menu] · [Linux][l-keys] |
| [201](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L201 "IDC_FOCUS_SEARCH") | Focus search | Partial | Review | Partial | [Windows][w-keys] · [Linux][l-keys] Ctrl+K and Ctrl+E focus the address bar. |
| [202](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L202 "IDC_FOCUS_MENU_BAR") | Focus the menu bar | Partial | Partial | Partial | [Focus the Luma menu button][focus34] with F10 or the Mac View menu. No native menu-bar traversal. |
| [203](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L203 "IDC_FOCUS_NEXT_PANE") | Focus the next pane | Review | Review | Review | Platform focus traversal needs a keyboard test. |
| [204](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L204 "IDC_FOCUS_PREVIOUS_PANE") | Focus the previous pane | Review | Review | Review | Platform focus traversal needs a keyboard test. |
| [205](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L205 "IDC_FOCUS_BOOKMARKS") | Focus the bookmarks bar | Review | Review | Review | Platform focus traversal needs a keyboard test. |
| [206](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L206 "IDC_FOCUS_INACTIVE_POPUP_FOR_ACCESSIBILITY") | Focus an inactive popup with assistive technology | Review | Review | Review | Platform focus traversal needs a keyboard test. |
| [207](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L207 "IDC_FOCUS_WEB_CONTENTS_PANE") | Focus the page pane | Mapped | Mapped | Mapped | [Return to page content][focus34] with Ctrl+F6 or the Mac View menu. On Home, focus the search box. |

## Browser tools and settings

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [210](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L210 "IDC_OPEN_FILE") | Open a local file | Gap | Gap | Gap | No file-opening or shortcut-creation command. |
| [211](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L211 "IDC_CREATE_SHORTCUT") | Create a shortcut | Gap | Gap | Gap | No file-opening or shortcut-creation command. |
| [212](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L212 "IDC_DEV_TOOLS") | Open developer tools | Mapped | Gap | Gap | [Windows][w-nav] · [Menu][menu] · [WebKit][disabled] WebView2 developer tools. |
| [213](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L213 "IDC_DEV_TOOLS_CONSOLE") | Open the developer console | Review | Review | Review | Check developer tool entry points in each engine. |
| [214](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L214 "IDC_TASK_MANAGER") | Open the task manager | Gap | Gap | Gap | No integrated browser process viewer. |
| [215](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L215 "IDC_DEV_TOOLS_DEVICES") | Inspect connected devices | Review | Review | Review | Check developer tool entry points in each engine. |
| [216](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L216 "IDC_FEEDBACK") | Send browser feedback | External | External | External | Chrome feedback channel. |
| [217](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L217 "IDC_SHOW_BOOKMARK_BAR") | Toggle the bookmarks bar | Mapped | Mapped | Mapped | [Windows][w-bar] · [WebKit][k-bar] · [Tests][bar-test] |
| [218](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L218 "IDC_SHOW_HISTORY") | Open browsing history | Mapped | Mapped | Mapped | [List][list] · [Tests][history-test] · [Site and date filters][filters-test] |
| [219](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L219 "IDC_SHOW_BOOKMARK_MANAGER") | Manage bookmarks | Partial | Partial | Partial | [Editor][bm-form] · [Tests][bm-edit] Add, edit, find, move and remove entries. Folder renaming is missing. |
| [220](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L220 "IDC_SHOW_DOWNLOADS") | Show downloads | Partial | Partial | Partial | [Windows][w-download] opens WebView2. [Mac][m-download] and [Linux][l-download] share a [session list][download-panel] with [tests][download-tests]. No WebKit resume or retry. |
| [221](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L221 "IDC_CLEAR_BROWSING_DATA") | Clear browsing data | Partial | Partial | Partial | [History][clear] · [Windows][w-hist] · [WebKit][k-hist] Clears local history and recovery data. |
| [222](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L222 "IDC_IMPORT_SETTINGS") | Import settings and data | Partial | Gap | Gap | [Import][import] · [Windows][w-vault] Windows imports password CSV files. |
| [223](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L223 "IDC_OPTIONS") | Open settings | Mapped | Mapped | Mapped | [Settings][settings] · [Menu][menu] |
| [224](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L224 "IDC_EDIT_SEARCH_ENGINES") | Edit search engine definitions | Partial | Partial | Partial | [Pick a default or manage shortcuts][custom33]. Custom engines require a single HTTPS query placeholder. Presets are fixed.
| [225](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L225 "IDC_VIEW_PASSWORDS") | View saved passwords | Partial | Gap | Gap | [Passwords][passwords] · [Windows][w-vault] Windows lists imported accounts for copying. |
| [226](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L226 "IDC_ABOUT") | Show browser information | Mapped | Mapped | Mapped | [About][faq] · [Menu][menu] |
| [227](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L227 "IDC_HELP_PAGE_VIA_KEYBOARD") | Open help with a shortcut | Gap | Gap | Gap | — |
| [228](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L228 "IDC_HELP_PAGE_VIA_MENU") | Open help from a menu | Gap | Gap | Gap | — |
| [229](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L229 "IDC_SHOW_APP_MENU") | Open the main menu | Mapped | Mapped | Mapped | [Menu][menu] |
| [230](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L230 "IDC_MANAGE_EXTENSIONS") | Manage extensions | Gap | Gap | Gap | — |
| [231](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L231 "IDC_DEV_TOOLS_INSPECT") | Start inspecting an element | Review | Review | Review | Check developer tool entry points in each engine. |

## Updates and optional tools

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [232](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L232 "IDC_UPGRADE_DIALOG") | Show the upgrade dialog | Gap | Gap | Gap | — |
| [233](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L233 "IDC_SHOW_HISTORY_CLUSTERS_SIDE_PANEL") | Show grouped history in a side panel | Gap | Gap | Gap | — |
| [234](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L234 "IDC_SCHEDULED_RESTART_DIALOG") | Show the scheduled restart dialog | Gap | Gap | Gap | — |
| [235](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L235 "IDC_PROFILING_ENABLED") | Toggle profiling | Internal | Internal | Internal | Profiling instrumentation. |
| [236](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L236 "IDC_EXTENSION_ERRORS") | Review extension errors | Gap | Gap | Gap | — |
| [237](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L237 "IDC_SHOW_AVATAR_MENU") | Open the profile menu | Partial | Partial | Partial | [Profile][profile] Local profile menu only. |
| [238](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L238 "IDC_EXTENSION_INSTALL_ERROR_FIRST") | First extension installation error slot | Marker | Marker | Marker | Extension error range. |
| [239](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L239 "IDC_TOGGLE_REQUEST_TABLET_SITE") | Request a tablet layout | Gap | Gap | Gap | — |
| [240](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L240 "IDC_DEV_TOOLS_TOGGLE") | Show or hide developer tools | Partial | Gap | Gap | [Windows][w-nav] · [WebKit][disabled] Windows opens a developer tools window. |
| [241](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L241 "IDC_DISTILL_PAGE") | Simplify the current article | Gap | Gap | Gap | — |
| [242](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L242 "IDC_TAKE_SCREENSHOT") | Take a screenshot | Gap | Gap | Gap | — |
| [243](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L243 "IDC_TOGGLE_FULLSCREEN_TOOLBAR") | Toggle the full-screen toolbar | Gap | Gap | Gap | — |
| [244](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L244 "IDC_CUSTOMIZE_TOUCH_BAR") | Customize the Touch Bar | Platform | Gap | Platform | macOS-specific control. |
| [245](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L245 "IDC_SHOW_BETA_FORUM") | Visit the beta forum | External | External | External | Chrome service or product integration. |
| [246](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L246 "IDC_TOGGLE_JAVASCRIPT_APPLE_EVENTS") | Allow JavaScript via Apple Events | Platform | Gap | Platform | macOS-specific control. |
| [247](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L247 "IDC_INSTALL_PWA") | Install a web app | Gap | Gap | Gap | — |
| [248](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L248 "IDC_SHOW_MANAGEMENT_PAGE") | Show management status | Gap | Gap | Gap | — |
| [249](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L249 "IDC_PASTE_AND_GO") | Paste an address and navigate | Gap | Gap | Gap | — |
| [250](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L250 "IDC_SHOW_FULL_URLS") | Choose to show complete addresses | Partial | Partial | Partial | [Address][ui-url] The address field displays the tab URL without a preference. |
| [251](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L251 "IDC_CARET_BROWSING_TOGGLE") | Toggle caret browsing | Review | Review | Review | — |
| [252](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L252 "IDC_CHROME_TIPS") | Read Chrome tips | External | External | External | Chrome service or product integration. |
| [253](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L253 "IDC_CHROME_WHATS_NEW") | See what changed in Chrome | External | External | External | Chrome service or product integration. |

## Side panels, search and device tabs

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [254](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L254 "IDC_PERFORMANCE") | Open performance settings | Gap | Gap | Gap | — |
| [255](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L255 "IDC_EXTENSIONS_SUBMENU_MANAGE_EXTENSIONS") | Manage extensions from the submenu | Gap | Gap | Gap | — |
| [256](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L256 "IDC_EXTENSIONS_SUBMENU_VISIT_CHROME_WEB_STORE") | Visit the Chrome Web Store | External | External | External | Chrome service or product integration. |
| [257](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L257 "IDC_READING_LIST_MENU_ADD_TAB") | Add this tab to the reading list | Mapped | Mapped | Mapped | [Save the active page][reading29]. |
| [258](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L258 "IDC_READING_LIST_MENU_SHOW_UI") | Show the reading list | Mapped | Mapped | Mapped | [Open Reading list][reading29] from the menu. |
| [259](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L259 "IDC_SHOW_READING_MODE") | Open reading mode | Gap | Gap | Gap | — |
| [260](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L260 "IDC_SHOW_BOOKMARK_SIDE_PANEL") | Open bookmarks in a side panel | Gap | Gap | Gap | — |
| [261](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L261 "IDC_SHOW_CHROME_LABS") | Open Chrome Labs | Gap | Gap | Gap | — |
| [262](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L262 "IDC_RECENT_TABS_LOGIN_FOR_DEVICE_TABS") | Sign in to see tabs on other devices | External | External | External | Chrome service or product integration. |
| [263](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L263 "IDC_OPEN_RECENT_TAB") | Open a recent tab | Partial | Partial | Partial | [Windows][w-new] · [WebKit][k-new] Reopens only the most recently closed address. |
| [264](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L264 "IDC_OPEN_SAFETY_HUB") | Open the safety dashboard | Gap | Gap | Gap | — |
| [265](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L265 "IDC_SAFETY_HUB_SHOW_PASSWORD_CHECKUP") | Check password safety | External | External | External | Chrome service or product integration. |
| [266](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L266 "IDC_SAFETY_HUB_MANAGE_EXTENSIONS") | Review extension safety | Gap | Gap | Gap | — |
| [267](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L267 "IDC_SHOW_GOOGLE_LENS_SHORTCUT") | Show a Google Lens shortcut | External | External | External | Chrome service or product integration. |
| [268](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L268 "IDC_SHOW_CUSTOMIZE_CHROME_SIDE_PANEL") | Customize Chrome in a side panel | Partial | Partial | Partial | [Settings][settings] Customization is in settings. |
| [269](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L269 "IDC_SHOW_CUSTOMIZE_CHROME_TOOLBAR") | Customize toolbar controls | Gap | Gap | Gap | — |
| [270](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L270 "IDC_TASK_MANAGER_APP_MENU") | Open the task manager from the app menu | Gap | Gap | Gap | — |
| [271](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L271 "IDC_TASK_MANAGER_SHORTCUT") | Open the task manager with a shortcut | Gap | Gap | Gap | — |
| [272](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L272 "IDC_TASK_MANAGER_CONTEXT_MENU") | Open the task manager from a context menu | Gap | Gap | Gap | — |
| [273](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L273 "IDC_TASK_MANAGER_MAIN_MENU") | Open the task manager from the main menu | Gap | Gap | Gap | — |
| [274](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L274 "IDC_SHOW_HISTORY_SIDE_PANEL") | Open history in a side panel | Gap | Gap | Gap | — |
| [275](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L275 "IDC_OPEN_GLIC") | Open Glic | External | External | External | Chrome service or product integration. |
| [276](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L276 "IDC_FIND_EXTENSIONS") | Find extensions | External | External | External | Chrome service or product integration. |
| [277](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L277 "IDC_SHOW_SEARCH_TOOLS") | Open search tools | Gap | Gap | Gap | — |
| [278](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L278 "IDC_SHOW_COMMENTS_SIDE_PANEL") | Show comments in a side panel | Gap | Gap | Gap | — |
| [279](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L279 "IDC_RECENT_TABS_SEE_DEVICE_TABS") | View tabs from other devices | External | External | External | Chrome service or product integration. |
| [280](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L280 "IDC_SHOW_AI_MODE_OMNIBOX_BUTTON") | Show the AI Mode button in the address bar | External | External | External | Chrome service or product integration. |
| [281](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L281 "IDC_CONTENT_CONTEXT_INSPECTELEMENT_WITH_DEVTOOLS") | Inspect the element with developer tools | Review | Review | Review | Check developer tool entry points in each engine. |
| [282](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L282 "IDC_REPORT_UNSAFE_SITE") | Report an unsafe site | External | External | External | Chrome service or product integration. |
| [283](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L283 "IDC_SHOW_READING_MODE_KEYBOARD") | Use a shortcut for reading mode | Gap | Gap | Gap | — |
| [284](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L284 "IDC_SHOW_TABS_FROM_OTHER_DEVICES_SIDE_PANEL") | Open other devices’ tabs in a side panel | External | External | External | Chrome service or product integration. |
| [285](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L285 "IDC_CHROME_ENTERPRISE_RELEASE_NOTES") | Read Chrome Enterprise release notes | External | External | External | Chrome service or product integration. |
| [286](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L286 "IDC_SHOW_TTC_MENU") | Open the TTC menu | Review | Review | Review | — |
| [287](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L287 "IDC_OPEN_OTHER_DEVICE_TAB") | Open a tab from another device | External | External | External | Chrome service or product integration. |

## Spelling and writing direction

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [290](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L290 "IDC_SPELLCHECK_SUGGESTION_0") | Initial spelling suggestion slot | Marker | Marker | Marker | Start of a generated list. |
| [292](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L292 "IDC_SPELLCHECK_LANGUAGES_FIRST") | First spelling language slot | Marker | Marker | Marker | Start of a generated list. |
| [293](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L293 "IDC_CHECK_SPELLING_WHILE_TYPING") | Check spelling as you type | Review | Review | Review | Check the platform text system and page engine. |
| [294](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L294 "IDC_SPELLCHECK_ADD_TO_DICTIONARY") | Add a spelling to the dictionary | Review | Review | Review | Check the platform text system and page engine. |
| [295](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L295 "IDC_SPELLCHECK_MULTI_LINGUAL") | Check spelling in several languages | Review | Review | Review | Check the platform text system and page engine. |
| [296](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L296 "IDC_SPELLCHECK_REMOVE_FROM_DICTIONARY") | Remove a dictionary entry | Review | Review | Review | Check the platform text system and page engine. |
| [299](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L299 "IDC_WRITING_DIRECTION_LTR") | Write from left to right | Review | Review | Review | Check the platform text system and page engine. |
| [300](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L300 "IDC_WRITING_DIRECTION_RTL") | Write from right to left | Review | Review | Review | Check the platform text system and page engine. |
| [304](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L304 "IDC_HIDE_APP") | Hide the application | Platform | Mapped | Platform | [macOS][m-hide] macOS only. |

## Page menus for links

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [307](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L307 "IDC_CONTENT_CONTEXT_CUSTOM_FIRST") | Start of the page-defined menu range | Marker | Marker | Marker | Reserved menu ID range. |
| [310](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L310 "IDC_EXTENSIONS_CONTEXT_CUSTOM_FIRST") | Start of the extension menu range | Marker | Marker | Marker | Reserved menu ID range. |
| [314](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L314 "IDC_CONTENT_CONTEXT_OPENLINKNEWTAB") | Open the link in a new tab | Review | Review | Review | — |
| [315](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L315 "IDC_CONTENT_CONTEXT_OPENLINKNEWWINDOW") | Open the link in a new window | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [316](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L316 "IDC_CONTENT_CONTEXT_OPENLINKOFFTHERECORD") | Open the link privately | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [317](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L317 "IDC_CONTENT_CONTEXT_SAVELINKAS") | Save the linked resource | Review | Review | Review | — |
| [318](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L318 "IDC_CONTENT_CONTEXT_COPYLINKLOCATION") | Copy the link address | Review | Review | Review | — |
| [319](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L319 "IDC_CONTENT_CONTEXT_COPYLINKTEXT") | Copy link text | Review | Review | Review | — |
| [320](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L320 "IDC_CONTENT_CONTEXT_OPENLINKINPROFILE") | Open the link in another profile | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [321](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L321 "IDC_CONTENT_CONTEXT_OPENLINKBOOKMARKAPP") | Open the link in a bookmark app | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [322](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L322 "IDC_CONTENT_CONTEXT_OPENLINKSPLITVIEW") | Open the link beside this page | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [323](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L323 "IDC_CONTENT_CONTEXT_ADD_LINK_TO_READING_LIST") | Save the link to the reading list | Gap | Gap | Gap | Save the active page only. No link context menu action. |
| [324](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L324 "IDC_CONTENT_CONTEXT_OPENLINK_ISOLATED") | Open the link in isolation | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |

## Page menus for images and media

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [326](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L326 "IDC_CONTENT_CONTEXT_SAVEIMAGEAS") | Save the image | Review | Review | Review | — |
| [327](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L327 "IDC_CONTENT_CONTEXT_COPYIMAGELOCATION") | Copy the image address | Review | Review | Review | — |
| [328](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L328 "IDC_CONTENT_CONTEXT_COPYIMAGE") | Copy the image | Review | Review | Review | — |
| [329](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L329 "IDC_CONTENT_CONTEXT_OPENIMAGENEWTAB") | Open the image in a tab | Review | Review | Review | — |
| [330](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L330 "IDC_CONTENT_CONTEXT_SEARCHWEBFORIMAGE") | Search the web using the image | Review | Review | Review | — |
| [331](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L331 "IDC_CONTENT_CONTEXT_OPEN_ORIGINAL_IMAGE_NEW_TAB") | Open the original image in a tab | Review | Review | Review | — |
| [332](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L332 "IDC_CONTENT_CONTEXT_LOAD_IMAGE") | Load an image | Review | Review | Review | — |
| [333](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L333 "IDC_CONTENT_CONTEXT_SEARCHLENSFORIMAGE") | Search the image with Google Lens | External | External | External | Provider integration. |
| [334](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L334 "IDC_CONTENT_CONTEXT_GLICSHAREIMAGE") | Share the image with Glic | External | External | External | Provider integration. |
| [335](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L335 "IDC_CONTENT_CONTEXT_VIDEO_FRAME") | Open video frame actions | Review | Review | Review | — |
| [337](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L337 "IDC_CONTENT_CONTEXT_SAVEVIDEOFRAMEAS") | Save a video frame | Review | Review | Review | — |
| [338](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L338 "IDC_CONTENT_CONTEXT_SAVEAVAS") | Save audio or video | Review | Review | Review | — |
| [339](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L339 "IDC_CONTENT_CONTEXT_COPYAVLOCATION") | Copy the media address | Review | Review | Review | — |
| [340](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L340 "IDC_CONTENT_CONTEXT_COPYVIDEOFRAME") | Copy a video frame | Review | Review | Review | — |
| [341](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L341 "IDC_CONTENT_CONTEXT_SEARCHLENSFORVIDEOFRAME") | Search a video frame with Google Lens | External | External | External | Provider integration. |
| [342](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L342 "IDC_CONTENT_CONTEXT_SEARCHWEBFORVIDEOFRAME") | Search the web using a video frame | Review | Review | Review | — |
| [343](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L343 "IDC_CONTENT_CONTEXT_OPENAVNEWTAB") | Open media in a tab | Review | Review | Review | — |
| [344](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L344 "IDC_CONTENT_CONTEXT_PICTUREINPICTURE") | Watch in picture-in-picture | Review | Review | Review | — |
| [346](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L346 "IDC_CONTENT_CONTEXT_LOOP") | Loop playback | Review | Review | Review | — |
| [347](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L347 "IDC_CONTENT_CONTEXT_CONTROLS") | Toggle media controls | Review | Review | Review | — |
| [348](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L348 "IDC_CONTENT_CONTEXT_ROTATECW") | Rotate clockwise | Review | Review | Review | — |
| [349](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L349 "IDC_CONTENT_CONTEXT_ROTATECCW") | Rotate counterclockwise | Review | Review | Review | — |

## Page menus for text and editing

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [351](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L351 "IDC_CONTENT_CONTEXT_COPY") | Copy | Review | Review | Review | — |
| [352](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L352 "IDC_CONTENT_CONTEXT_CUT") | Cut | Review | Review | Review | — |
| [353](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L353 "IDC_CONTENT_CONTEXT_PASTE") | Paste | Review | Review | Review | — |
| [354](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L354 "IDC_CONTENT_CONTEXT_DELETE") | Delete | Review | Review | Review | — |
| [355](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L355 "IDC_CONTENT_CONTEXT_UNDO") | Undo | Review | Review | Review | — |
| [356](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L356 "IDC_CONTENT_CONTEXT_REDO") | Redo | Review | Review | Review | — |
| [357](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L357 "IDC_CONTENT_CONTEXT_SELECTALL") | Select everything | Review | Review | Review | — |
| [358](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L358 "IDC_CONTENT_CONTEXT_PASTE_AND_MATCH_STYLE") | Paste without source formatting | Review | Review | Review | — |
| [359](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L359 "IDC_CONTENT_CONTEXT_COPYLINKTOTEXT") | Copy a link to selected text | Review | Review | Review | — |
| [360](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L360 "IDC_CONTENT_CONTEXT_RESHARELINKTOTEXT") | Share a text link again | Review | Review | Review | — |
| [361](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L361 "IDC_CONTENT_CONTEXT_REMOVELINKTOTEXT") | Remove a text link | Review | Review | Review | — |
| [363](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L363 "IDC_CONTENT_CONTEXT_TRANSLATE") | Translate the page | Review | Review | Review | — |
| [364](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L364 "IDC_CONTENT_CONTEXT_INSPECTELEMENT") | Inspect the selected element | Review | Review | Review | — |
| [365](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L365 "IDC_CONTENT_CONTEXT_LANGUAGE_SETTINGS") | Open language settings | Review | Review | Review | — |
| [366](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L366 "IDC_CONTENT_CONTEXT_LOOK_UP") | Look up a selection | Review | Review | Review | — |
| [367](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L367 "IDC_CONTENT_CONTEXT_SPELLING_SUGGESTION") | Use a spelling suggestion | Review | Review | Review | — |
| [368](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L368 "IDC_CONTENT_CONTEXT_SPELLING_TOGGLE") | Toggle spelling checks | Review | Review | Review | — |
| [369](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L369 "IDC_CONTENT_CONTEXT_OPEN_IN_READING_MODE") | Open the page in reading mode | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [370](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L370 "IDC_CONTENT_CONTEXT_SAVEPLUGINAS") | Save plug-in content | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [371](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L371 "IDC_CONTENT_CONTEXT_INSPECTBACKGROUNDPAGE") | Inspect an extension background page | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [372](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L372 "IDC_CONTENT_CONTEXT_RELOAD_PACKAGED_APP") | Reload a packaged app | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [373](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L373 "IDC_CONTENT_CONTEXT_RESTART_PACKAGED_APP") | Restart a packaged app | Gap | Gap | Gap | No corresponding Luma window, profile, app or reading feature. |
| [374](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L374 "IDC_CONTENT_CONTEXT_LENS_REGION_SEARCH") | Search a region with Google Lens | External | External | External | Provider integration. |
| [375](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L375 "IDC_CONTENT_CONTEXT_WEB_REGION_SEARCH") | Search a region on the web | Review | Review | Review | — |

## Page menus for frames and services

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [378](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L378 "IDC_CONTENT_CONTEXT_GENERATEPASSWORD") | Generate a password | Review | Review | Review | — |
| [379](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L379 "IDC_CONTENT_CONTEXT_EXIT_FULLSCREEN") | Exit full screen | Review | Review | Review | — |
| [380](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L380 "IDC_CONTENT_CONTEXT_SAVE_TO_MEMORY_BANKS") | Save to memory banks | External | External | External | Provider integration. |
| [381](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L381 "IDC_CONTENT_CONTEXT_BROWSE_MEMORY_BANKS") | Browse memory banks | External | External | External | Provider integration. |
| [384](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L384 "IDC_CONTENT_CONTEXT_SHOWALLSAVEDPASSWORDS") | List saved passwords | Review | Review | Review | — |
| [385](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L385 "IDC_CONTENT_CONTEXT_PARTIAL_TRANSLATE") | Translate the selection | Review | Review | Review | — |
| [387](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L387 "IDC_CONTENT_CONTEXT_RELOADFRAME") | Reload a frame | Review | Review | Review | — |
| [388](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L388 "IDC_CONTENT_CONTEXT_VIEWFRAMESOURCE") | View frame source | Review | Review | Review | — |
| [390](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L390 "IDC_CONTENT_CONTEXT_GOTOURL") | Navigate to the selected URL | Review | Review | Review | — |
| [391](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L391 "IDC_CONTENT_CONTEXT_SEARCHWEBFOR") | Search the web for selected text | Review | Review | Review | — |
| [392](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L392 "IDC_CONTENT_CONTEXT_SEARCHWEBFORNEWTAB") | Search for selected text in a new tab | Review | Review | Review | — |
| [393](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L393 "IDC_CONTENT_CONTEXT_LENS_OVERLAY") | Open the Google Lens overlay | External | External | External | Provider integration. |
| [395](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L395 "IDC_CONTENT_CONTEXT_USE_PASSKEY_FROM_ANOTHER_DEVICE") | Use another device’s passkey | Review | Review | Review | — |
| [397](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L397 "IDC_CONTENT_CONTEXT_LISTEN_TO_THIS_PAGE") | Listen to the page | Review | Review | Review | — |
| [399](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L399 "IDC_CONTENT_CONTEXT_OPEN_WITH1") | First external app destination | Marker | Marker | Marker | Dynamic destination. |
| [401](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L401 "IDC_CONTENT_CONTEXT_EMOJI") | Insert emoji | Review | Review | Review | — |
| [402](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L402 "IDC_CONTENT_CONTEXT_DICTATION") | Dictate text | Review | Review | Review | — |
| [403](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L403 "IDC_CONTEXT_COMPOSE") | Compose text | Review | Review | Review | — |
| [405](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L405 "IDC_CONTENT_CONTEXT_RELOAD_GLIC") | Reload Glic | External | External | External | Provider integration. |
| [406](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L406 "IDC_CONTENT_CONTEXT_ARCHIVE_GLIC") | Archive in Glic | External | External | External | Provider integration. |
| [407](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L407 "IDC_CONTENT_CONTEXT_GLIC") | Open Glic from the page menu | External | External | External | Provider integration. |
| [408](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L408 "IDC_CONTENT_CONTEXT_GLIC_SMART_SUGGESTION") | Show a Glic suggestion | External | External | External | Provider integration. |
| [410](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L410 "IDC_CONTENT_CONTEXT_INDIGO") | Open the Indigo try-on tool | External | External | External | Provider integration. |

## Bookmark bar actions

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [412](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L412 "IDC_BOOKMARK_BAR_OPEN_ALL") | Open all bookmarks in a folder | Mapped | Mapped | Mapped | [Folders][folder-open] · [Windows][folder-w] · [WebKit][folder-k] · [Tests][folder-test] Loads the first tab and defers the rest. |
| [413](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L413 "IDC_BOOKMARK_BAR_OPEN_ALL_NEW_WINDOW") | Open the folder in a new window | Gap | Gap | Gap | — |
| [414](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L414 "IDC_BOOKMARK_BAR_OPEN_ALL_INCOGNITO") | Open the folder privately | Gap | Gap | Gap | — |
| [415](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L415 "IDC_BOOKMARK_BAR_OPEN_INCOGNITO") | Open one bookmark privately | Gap | Gap | Gap | — |
| [416](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L416 "IDC_BOOKMARK_BAR_OPEN_ALL_NEW_TAB_GROUP") | Open the folder as a tab group | Mapped | Mapped | Mapped | [Open as a new group][folder35] in the foreground or background. |
| [417](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L417 "IDC_BOOKMARK_BAR_RENAME_FOLDER") | Rename a bookmark folder | Gap | Gap | Gap | — |
| [418](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L418 "IDC_BOOKMARK_BAR_EDIT") | Edit a bookmark | Partial | Partial | Partial | [Editor][bm-form] · [Tests][bm-edit] Edit the name, URL or folder from the bookmarks list. |
| [419](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L419 "IDC_BOOKMARK_BAR_REMOVE") | Remove a bookmark | Partial | Partial | Partial | [List][list] · [Windows][w-star] · [WebKit][k-star] Remove in the bookmarks list. |
| [420](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L420 "IDC_BOOKMARK_BAR_UNDO") | Undo a bookmark change | Gap | Gap | Gap | — |
| [421](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L421 "IDC_BOOKMARK_BAR_REDO") | Redo a bookmark change | Gap | Gap | Gap | — |
| [422](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L422 "IDC_BOOKMARK_BAR_ADD_NEW_BOOKMARK") | Add a bookmark from the bar | Partial | Partial | Partial | [Windows][w-star] · [WebKit][k-star] · [Bar][bar] Star the current tab to add a bookmark. |
| [423](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L423 "IDC_BOOKMARK_BAR_NEW_FOLDER") | Create a bookmark folder | Partial | Partial | Partial | [Editor][bm-form] · [Tests][bm-edit] Create a folder with a bookmark on the bar. No empty folders. |
| [424](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L424 "IDC_BOOKMARK_MANAGER") | Open the bookmark manager | Partial | Partial | Partial | [Editor][bm-form] · [Tests][bm-edit] Open a panel with search and editing controls. |
| [425](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L425 "IDC_BOOKMARK_BAR_ALWAYS_SHOW") | Always show the bar | Partial | Partial | Partial | [Settings][toggles] · [Windows][w-bar] · [WebKit][k-bar] Global bar visibility preference. |
| [426](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L426 "IDC_BOOKMARK_BAR_SHOW_APPS_SHORTCUT") | Show the app launcher shortcut | Gap | Gap | Gap | — |
| [427](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L427 "IDC_BOOKMARK_BAR_SHOW_MANAGED_BOOKMARKS") | Show managed bookmarks | Gap | Gap | Gap | — |
| [428](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L428 "IDC_BOOKMARK_BAR_TRACK_PRICE_FOR_SHOPPING_BOOKMARK") | Track a bookmarked item’s price | External | External | External | Price-tracking service. |
| [429](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L429 "IDC_BOOKMARK_BAR_UNTRACK_PRICE_FOR_SHOPPING_BOOKMARK") | Stop tracking the price | External | External | External | Price-tracking service. |
| [430](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L430 "IDC_BOOKMARK_BAR_ADD_TO_BOOKMARKS_BAR") | Add an item to the bar | Partial | Partial | Partial | [Windows][w-star] · [WebKit][k-star] · [Bar][bar] Star the current tab to add a bookmark. |
| [431](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L431 "IDC_BOOKMARK_BAR_REMOVE_FROM_BOOKMARKS_BAR") | Remove an item from the bar | Partial | Partial | Partial | [List][list] · [Windows][w-star] · [WebKit][k-star] Deletion also removes the saved bookmark. |
| [432](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L432 "IDC_BOOKMARK_BAR_TOGGLE_SHOW_TAB_GROUPS") | Show tab groups on the bar | Gap | Gap | Gap | — |
| [433](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L433 "IDC_BOOKMARK_BAR_MOVE") | Move a bookmark | Partial | Partial | Partial | [Editor][bm-form] · [Tests][bm-code] Move a bookmark to an existing path or a new top-level folder. No manual reordering. |
| [434](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L434 "IDC_BOOKMARK_BAR_OPEN_SPLIT_VIEW") | Open a bookmark in split view | Gap | Gap | Gap | — |
| [435](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L435 "IDC_BOOKMARK_BAR_SUBMENU") | Open bar display options | Gap | Gap | Gap | — |
| [436](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L436 "IDC_BOOKMARK_BAR_SUBMENU_ALWAYS_HIDE") | Always hide the bar | Partial | Partial | Partial | [Settings][toggles] · [Windows][w-bar] · [WebKit][k-bar] Global bar visibility preference. |
| [437](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L437 "IDC_BOOKMARK_BAR_SUBMENU_ALWAYS_SHOW") | Show the bar on all pages | Partial | Partial | Partial | [Settings][toggles] · [Windows][w-bar] · [WebKit][k-bar] Global bar visibility preference. |
| [438](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L438 "IDC_BOOKMARK_BAR_SUBMENU_ONLY_ON_NTP") | Show the bar only on new tabs | Gap | Gap | Gap | — |
| [439](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L439 "IDC_BOOKMARK_BAR_OPEN_ALL_ISOLATED") | Open the folder in isolation | Gap | Gap | Gap | — |

## Sharing, casting and the system tray

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [442](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L442 "IDC_CONTENT_CONTEXT_GENERATE_QR_CODE") | Generate a QR code from the page menu | Gap | Gap | Gap | — |
| [443](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L443 "IDC_CONTENT_CONTEXT_SHARING_SUBMENU") | Open the sharing submenu | Gap | Gap | Gap | — |
| [444](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L444 "IDC_CONTENT_CONTEXT_SEND_TAB_TO_SELF_DEVICE1") | First recipient device slot | Marker | Marker | Marker | First dynamically populated device slot. |
| [445](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L445 "IDC_CONTENT_CONTEXT_SEND_TAB_TO_SELF_MANAGE_DEVICES") | Manage receiving devices | External | External | External | Device or casting service. |
| [446](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L446 "IDC_CONTENT_CONTEXT_SEND_TAB_TO_SELF_SIGN_IN") | Sign in for device sharing | External | External | External | Device or casting service. |
| [449](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L449 "IDC_CONTENT_PASTE_FROM_CLIPBOARD") | Paste a clipboard history entry | Platform | Platform | Platform | ChromeOS clipboard history. |
| [452](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L452 "IDC_STATUS_TRAY_KEEP_CHROME_RUNNING_IN_BACKGROUND") | Keep Chrome running in the background | Gap | Gap | Gap | — |
| [453](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L453 "IDC_STATUS_TRAY_KEEP_CHROME_RUNNING_IN_BACKGROUND_SETTING") | Change the background activity preference | Gap | Gap | Gap | — |
| [456](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L456 "IDC_MEDIA_ROUTER_ABOUT") | Show casting information | External | External | External | Device or casting service. |
| [457](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L457 "IDC_MEDIA_ROUTER_HELP") | Open casting help | External | External | External | Device or casting service. |
| [458](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L458 "IDC_MEDIA_ROUTER_LEARN_MORE") | Learn how casting works | External | External | External | Device or casting service. |
| [459](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L459 "IDC_MEDIA_ROUTER_TOGGLE_MEDIA_REMOTING") | Toggle remote media playback | Gap | Gap | Gap | — |
| [463](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L463 "IDC_MEDIA_TOOLBAR_CONTEXT_REPORT_CAST_ISSUE") | Report a casting issue | External | External | External | Only in branded Google Chrome builds. |
| [465](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L465 "IDC_MEDIA_TOOLBAR_CONTEXT_SHOW_OTHER_SESSIONS") | Show other media sessions | Gap | Gap | Gap | — |
| [468](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L468 "IDC_UPDATE_SIDE_PANEL_PIN_STATE") | Pin or unpin the side panel control | Gap | Gap | Gap | — |

## Handlers, accessibility and diagnostics

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [471](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L471 "IDC_MEDIA_CONTEXT_MEDIA_STREAM_CAPTURE_LIST_FIRST") | First capture session slot | Marker | Marker | Marker | Start of a generated list. |
| [474](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L474 "IDC_CONTENT_CONTEXT_PROTOCOL_HANDLER_FIRST") | First protocol handler slot | Marker | Marker | Marker | Start of a generated list. |
| [475](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L475 "IDC_CONTENT_CONTEXT_PROTOCOL_HANDLER_SETTINGS") | Open protocol handler settings | Gap | Gap | Gap | — |
| [478](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L478 "IDC_OPEN_LINK_IN_PROFILE_FIRST") | First profile destination slot | Marker | Marker | Marker | Start of a generated list. |
| [481](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L481 "IDC_CONTENT_CONTEXT_START_SMART_SELECTION_ACTION1") | First smart selection action slot | Marker | Marker | Marker | Start of a generated list. |
| [485](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L485 "IDC_CONTENT_CONTEXT_ACCESSIBILITY_LABELS_TOGGLE") | Toggle accessibility labels | Review | Review | Review | Image description behavior needs accessibility testing. |
| [486](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L486 "IDC_CONTENT_CONTEXT_ACCESSIBILITY_LABELS_TOGGLE_ONCE") | Request accessibility labels once | Review | Review | Review | Image description behavior needs accessibility testing. |
| [490](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L490 "IDC_CONTENT_CONTEXT_QUICK_ANSWERS_INLINE_ANSWER") | Display a Quick Answers result | Platform | Platform | Platform | ChromeOS only. |
| [491](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L491 "IDC_CONTENT_CONTEXT_QUICK_ANSWERS_INLINE_QUERY") | Submit a Quick Answers query | Platform | Platform | Platform | ChromeOS only. |
| [495](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L495 "IDC_TAB_SEARCH") | Search open tabs | Mapped | Mapped | Mapped | [Search][tab-search] · [Tests][tab-search-tests] · [Windows][search-win] · [Linux][search-linux] · [macOS][m-menu] |
| [496](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L496 "IDC_TAB_SEARCH_CLOSE") | Dismiss tab search | Mapped | Mapped | Mapped | [Escape][escape] · [Tabs][tabs] |
| [499](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L499 "IDC_DEBUG_TOGGLE_TABLET_MODE") | Simulate tablet mode | Internal | Internal | Internal | Developer diagnostics. |
| [500](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L500 "IDC_DEBUG_PRINT_VIEW_TREE") | Dump the view tree | Internal | Internal | Internal | Developer diagnostics. |
| [501](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L501 "IDC_DEBUG_PRINT_VIEW_TREE_DETAILS") | Dump detailed view information | Internal | Internal | Internal | Developer diagnostics. |
| [502](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L502 "IDC_DEBUG_PRINT_WINDOW_HIERARCHY") | Dump the window tree | Internal | Internal | Internal | Developer diagnostics. |
| [503](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L503 "IDC_DEBUG_PRINT_LAYER_HIERARCHY") | Dump the graphics layer tree | Internal | Internal | Internal | Developer diagnostics. |

## Autofill, captions and toolbar controls

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [507](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L507 "IDC_CONTENT_CONTEXT_AUTOFILL_FEEDBACK") | Give feedback on autofill | External | External | External | Chrome feedback channel. |
| [509](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L509 "IDC_CONTENT_CONTEXT_AUTOFILL_FALLBACK_PASSWORDS_SELECT_PASSWORD") | Choose a password for autofill | Review | Review | Review | Check engine password suggestions. |
| [510](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L510 "IDC_CONTENT_CONTEXT_AUTOFILL_FALLBACK_PASSWORDS_IMPORT_PASSWORDS") | Import passwords from the autofill menu | Partial | Gap | Gap | [Import][import] · [Windows][w-vault] Windows offers CSV import in settings. |
| [511](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L511 "IDC_CONTENT_CONTEXT_AUTOFILL_FALLBACK_PASSWORDS_SUGGEST_PASSWORD") | Suggest an autofill password | Review | Review | Review | — |
| [512](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L512 "IDC_CONTENT_CONTEXT_AUTOFILL_FALLBACK_PASSWORDS_USE_PASSKEY_FROM_ANOTHER_DEVICE") | Use another device’s passkey for autofill | Review | Review | Review | — |
| [513](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L513 "IDC_CONTENT_CONTEXT_AUTOFILL_FALLBACK_AT_MEMORY") | Use memory for autofill | Review | Review | Review | — |
| [516](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L516 "IDC_LIVE_CAPTION") | Toggle live captions | Review | Review | Review | — |
| [519](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L519 "IDC_DEVICE_SYSTEM_TRAY_ICON_FIRST") | First device tray icon slot | Marker | Marker | Marker | Device icon range. |
| [522](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L522 "IDC_SET_BROWSER_AS_DEFAULT") | Set the default browser | Review | Review | Review | Default-browser registration requires an OS check. |
| [525](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L525 "IDC_GLIC_STATUS_ICON_MENU_CUSTOMIZE_KEYBOARD_SHORTCUT") | Change the Glic keyboard shortcut | External | External | External | Provider-specific assistant or skills service. |
| [526](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L526 "IDC_GLIC_STATUS_ICON_MENU_REMOVE_ICON") | Remove the Glic tray icon | External | External | External | Provider-specific assistant or skills service. |
| [527](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L527 "IDC_GLIC_STATUS_ICON_MENU_SETTINGS") | Open Glic settings | External | External | External | Provider-specific assistant or skills service. |
| [528](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L528 "IDC_GLIC_STATUS_ICON_MENU_EXIT") | Exit Glic | External | External | External | Provider-specific assistant or skills service. |
| [529](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L529 "IDC_GLIC_STATUS_ICON_MENU_TOGGLE") | Toggle Glic | External | External | External | Provider-specific assistant or skills service. |
| [532](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L532 "IDC_GLIC_TOGGLE_PIN") | Pin or unpin Glic | External | External | External | Provider-specific assistant or skills service. |
| [533](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L533 "IDC_TAB_SEARCH_TOGGLE_PIN") | Pin or unpin tab search | Gap | Gap | Gap | — |
| [534](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L534 "IDC_EVERYTHING_MENU_TOGGLE_PIN") | Pin or unpin the Everything menu | Gap | Gap | Gap | — |
| [535](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L535 "IDC_TAB_SCROLL_BUTTONS_TOGGLE_PIN") | Pin or unpin tab scroll buttons | Gap | Gap | Gap | — |

## Address bar tools and skills

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [538](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L538 "IDC_OMNIBOX_CONTEXT_ADD_IMAGE") | Attach an image | External | External | External | Provider-specific assistant or skills service. |
| [539](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L539 "IDC_OMNIBOX_CONTEXT_ADD_FILE") | Attach a file | External | External | External | Provider-specific assistant or skills service. |
| [540](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L540 "IDC_OMNIBOX_CONTEXT_CREATE_IMAGES") | Create images | External | External | External | Provider-specific assistant or skills service. |
| [541](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L541 "IDC_OMNIBOX_CONTEXT_DEEP_RESEARCH") | Start deep research | External | External | External | Provider-specific assistant or skills service. |
| [542](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L542 "IDC_OMNIBOX_CONTEXT_CANVAS") | Open a canvas | External | External | External | Provider-specific assistant or skills service. |
| [543](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L543 "IDC_OMNIBOX_CONTEXT_SET_MODEL_AUTO") | Choose automatic model selection | External | External | External | Provider-specific assistant or skills service. |
| [544](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L544 "IDC_OMNIBOX_CONTEXT_SET_MODEL_THINKING") | Choose the thinking model | External | External | External | Provider-specific assistant or skills service. |
| [545](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L545 "IDC_OMNIBOX_CONTEXT_SET_MODEL_REGULAR") | Choose the regular model | External | External | External | Provider-specific assistant or skills service. |
| [546](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L546 "IDC_OMNIBOX_CONTEXT_SET_MODEL_PRO_NO_GEN_UI") | Choose the Pro model without generated UI | External | External | External | Provider-specific assistant or skills service. |
| [547](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L547 "IDC_OMNIBOX_CONTEXT_SHARED_TABS_SUBMENU") | Manage shared tabs | External | External | External | Provider-specific assistant or skills service. |
| [548](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L548 "IDC_OMNIBOX_CONTEXT_SMART_TAB_SHARING") | Use smart tab sharing | External | External | External | Provider-specific assistant or skills service. |
| [549](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L549 "IDC_OMNIBOX_CONTEXT_SINGLE_TAB") | Share one tab | External | External | External | Provider-specific assistant or skills service. |
| [552](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L552 "IDC_MANAGE_SKILLS") | Manage skills | External | External | External | Provider-specific assistant or skills service. |
| [553](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L553 "IDC_BROWSE_SKILLS") | Browse skills | External | External | External | Provider-specific assistant or skills service. |
| [556](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L556 "IDC_OMNIBOX_EVERYWHERE_STATUS_ICON_MENU_TOGGLE") | Toggle the system-wide address bar | Gap | Gap | Gap | — |
| [557](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L557 "IDC_OMNIBOX_EVERYWHERE_STATUS_ICON_MENU_CUSTOMIZE_KEYBOARD_SHORTCUT") | Change its shortcut | Gap | Gap | Gap | — |
| [558](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L558 "IDC_OMNIBOX_EVERYWHERE_STATUS_ICON_MENU_SETTINGS") | Open its settings | Gap | Gap | Gap | — |
| [559](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L559 "IDC_OMNIBOX_EVERYWHERE_STATUS_ICON_MENU_EXIT") | Quit the system-wide address bar | Gap | Gap | Gap | — |
| [562](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L562 "IDC_CONTENT_CONTEXT_ASK_GOOGLE_ABOUT_THIS_PAGE") | Ask Google about this page from its menu | External | External | External | Provider-specific assistant or skills service. |
| [563](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L563 "IDC_ASK_GOOGLE_ABOUT_THIS_PAGE") | Ask Google about this page | External | External | External | Provider-specific assistant or skills service. |

## Menu boundaries and structural entries

| Line | Command or entry | Windows | macOS | Linux | Evidence and limits |
| ---: | --- | --- | --- | --- | --- |
| [578](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L578 "IDC_FIRST_UNBOUNDED_MENU") | Lower boundary for variable-length menus | Marker | Marker | Marker | Alias of the shared variable-length menu boundary. |
| [588](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L588 "IDC_EDIT_MENU") | Editing | Marker | Marker | Marker | Menu structure or placeholder. |
| [589](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L589 "IDC_ZOOM_MENU") | Zoom controls | Marker | Marker | Marker | Menu structure or placeholder. |
| [590](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L590 "IDC_PASSWORDS_AND_AUTOFILL_MENU") | Passwords and autofill | Marker | Marker | Marker | Menu structure or placeholder. |
| [591](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L591 "IDC_FIND_AND_EDIT_MENU") | Find and edit | Marker | Marker | Marker | Menu structure or placeholder. |
| [592](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L592 "IDC_SAVE_AND_SHARE_MENU") | Save and share | Marker | Marker | Marker | Menu structure or placeholder. |
| [593](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L593 "IDC_RECENT_TABS_MENU") | Recent tabs | Marker | Marker | Marker | Menu structure or placeholder. |
| [594](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L594 "IDC_SHARING_HUB_MENU") | Sharing | Marker | Marker | Marker | Menu structure or placeholder. |
| [595](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L595 "IDC_PROFILE_MENU_IN_APP_MENU") | Profile in the main menu | Marker | Marker | Marker | Menu structure or placeholder. |
| [596](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L596 "IDC_READING_LIST_MENU") | Reading list | Marker | Marker | Marker | Menu structure or placeholder. |
| [597](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L597 "IDC_EXTENSIONS_SUBMENU") | Extensions | Marker | Marker | Marker | Menu structure or placeholder. |
| [598](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L598 "IDC_BOOKMARKS_MENU") | Bookmarks | Marker | Marker | Marker | Menu structure or placeholder. |
| [599](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L599 "IDC_SAVED_TAB_GROUPS_MENU") | Saved tab groups | Marker | Marker | Marker | Menu structure or placeholder. |
| [600](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L600 "IDC_MORE_TOOLS_MENU") | Additional tools | Marker | Marker | Marker | Menu structure or placeholder. |
| [601](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L601 "IDC_HELP_MENU") | Help | Marker | Marker | Marker | Menu structure or placeholder. |
| [602](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L602 "IDC_SKILLS_AND_EXTENSIONS_MENU") | Skills and extensions | Marker | Marker | Marker | Menu structure or placeholder. |
| [603](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L603 "IDC_CONTEXTUAL_TASKS_MENU") | Contextual tasks | Marker | Marker | Marker | Menu structure or placeholder. |
| [604](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L604 "IDC_OTHER_DEVICE_TABS_MENU") | Other devices’ tabs | Marker | Marker | Marker | Menu structure or placeholder. |
| [607](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L607 "IDC_SPELLCHECK_MENU") | Spelling | Marker | Marker | Marker | Menu structure or placeholder. |
| [608](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L608 "IDC_WRITING_DIRECTION_MENU") | Writing direction | Marker | Marker | Marker | Menu structure or placeholder. |
| [611](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L611 "IDC_VIEW_MENU") | View | Marker | Marker | Marker | macOS menu structure. |
| [612](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L612 "IDC_FILE_MENU") | File | Marker | Marker | Marker | macOS menu structure. |
| [613](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L613 "IDC_CHROME_MENU") | Chrome application menu | Marker | Marker | Marker | macOS menu structure. |
| [614](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L614 "IDC_HISTORY_MENU") | History | Marker | Marker | Marker | macOS menu structure. |
| [615](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L615 "IDC_TAB_MENU") | Tabs | Marker | Marker | Marker | macOS menu structure. |
| [616](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L616 "IDC_PROFILE_MAIN_MENU") | Profiles | Marker | Marker | Marker | macOS menu structure. |
| [617](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L617 "IDC_WINDOW_MENU") | Window | Marker | Marker | Marker | macOS menu structure. |
| [618](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L618 "IDC_ALL_WINDOWS_FRONT") | Bring all windows to front | Marker | Marker | Marker | macOS menu structure. |
| [621](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L621 "IDC_INPUT_METHODS_MENU") | Input methods | Marker | Marker | Marker | Linux menu structure. |
| [624](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L624 "IDC_DEVELOPER_MENU") | Developer tools | Marker | Marker | Marker | Menu structure or placeholder. |
| [625](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L625 "IDC_FIND_MENU") | Find | Marker | Marker | Marker | Menu structure or placeholder. |
| [628](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L628 "IDC_CONTENT_CONTEXT_OPENLINKWITH") | Open a link with another app | Marker | Marker | Marker | Menu structure or placeholder. |
| [629](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L629 "IDC_CONTENT_CONTEXT_SHARING_CLICK_TO_CALL_MULTIPLE_DEVICES") | Choose a device for a call | Marker | Marker | Marker | Menu structure or placeholder. |
| [630](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L630 "IDC_CONTENT_CONTEXT_ACCESSIBILITY_LABELS") | Accessibility labels | Marker | Marker | Marker | Menu structure or placeholder. |
| [631](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L631 "IDC_CONTENT_CONTEXT_NO_SPELLING_SUGGESTIONS") | No spelling suggestions | Marker | Marker | Marker | Menu structure or placeholder. |
| [632](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L632 "IDC_RECENT_TABS_NO_DEVICE_TABS") | No remote tabs | Marker | Marker | Marker | Menu structure or placeholder. |
| [633](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L633 "IDC_WRITING_DIRECTION_DEFAULT") | Default writing direction | Marker | Marker | Marker | Menu structure or placeholder. |
| [634](https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h#L634 "IDC_CONTENT_CONTEXT_CONTEXTUAL_TASKS_SUBMENU") | Contextual tasks on a page | Marker | Marker | Marker | Menu structure or placeholder. |

[address]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L739-L742
[bar]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L205-L270
[bar-test]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L1088-L1126
[clear]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L759-L766
[context]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L1015-L1033
[disabled]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/style.css#L1021-L1030
[tab-menu]: https://github.com/DontCallMeShurley/luma-browser/blob/dc710a03922cfa3af123907123caa531e7a2ec74/ui/app.js#L1434-L1477
[tab-move-win]: https://github.com/DontCallMeShurley/luma-browser/blob/dc710a03922cfa3af123907123caa531e7a2ec74/src/browser.rs#L841-L850
[tab-move-wk]: https://github.com/DontCallMeShurley/luma-browser/blob/dc710a03922cfa3af123907123caa531e7a2ec74/src/desktop.rs#L487-L497
[tab-add-win]: https://github.com/DontCallMeShurley/luma-browser/blob/dc710a03922cfa3af123907123caa531e7a2ec74/src/browser.rs#L772-L778
[tab-add-wk]: https://github.com/DontCallMeShurley/luma-browser/blob/dc710a03922cfa3af123907123caa531e7a2ec74/src/desktop.rs#L420-L427
[tab-control-tests]: https://github.com/DontCallMeShurley/luma-browser/blob/dc710a03922cfa3af123907123caa531e7a2ec74/bench/tabs.py#L167-L195
[tab-native-tests]: https://github.com/DontCallMeShurley/luma-browser/blob/dc710a03922cfa3af123907123caa531e7a2ec74/ui/app.js#L1684-L1712
[escape]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L923-L931
[exit]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L474-L481
[faq]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L766-L774
[history-test]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L1235-L1244
[filters-test]: https://github.com/DontCallMeShurley/luma-browser/blob/0cf7b01cf16c05b8d7cc6f22147995f67ae818f4/bench/history_filters.py#L20-L120
[import]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L688-L701
[k-bar]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L502-L507
[k-close]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L285-L304
[k-dispatch]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L336-L547
[k-doc]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L1144-L1156
[k-go]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L411-L421
[k-hist]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L468-L483
[k-nav]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L422-L442
[k-new]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L371-L403
[k-star]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/desktop.rs#L446-L467
[l-full]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/linux.c#L179-L192
[l-keys]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/linux.c#L293-L353
[l-mute]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/linux.c#L399-L421
[list]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L482-L521
[tab-search]: https://github.com/DontCallMeShurley/luma-browser/blob/8a7cf5328bff75d71aadfcdfba0be3eb67f89451/ui/app.js#L699-L829
[tab-search-tests]: https://github.com/DontCallMeShurley/luma-browser/blob/8a7cf5328bff75d71aadfcdfba0be3eb67f89451/bench/tab_search.py#L26-L124
[search-win]: https://github.com/DontCallMeShurley/luma-browser/blob/8a7cf5328bff75d71aadfcdfba0be3eb67f89451/src/engine.rs#L67-L92
[search-linux]: https://github.com/DontCallMeShurley/luma-browser/blob/8a7cf5328bff75d71aadfcdfba0be3eb67f89451/native/linux.c#L799-L819
[m-edit]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/macos.m#L297-L304
[m-hide]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/macos.m#L279-L289
[m-keys]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/macos.m#L365-L390
[m-menu]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/macos.m#L279-L336
[m-view]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/macos.m#L305-L317
[m-win]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/native/macos.m#L327-L335
[menu]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L454-L481
[navtest]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L1230-L1234
[newtest]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L1216-L1222
[passwords]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L620-L688
[profile]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L795-L803
[search]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L832-L884
[searchengine]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/library.rs#L132-L178
[settings]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L536-L581
[site]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L904-L922
[tab-click]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L934-L947
[tabs]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L731-L738
[toggles]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L556-L569
[ui-url]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L339-L365
[vault-test]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L1210-L1214
[w-bar]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L889-L914
[w-close]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L450-L468
[w-dispatch]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L499-L933
[w-download]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L809-L824
[w-frame]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/frame.rs#L172-L192
[w-fs]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/frame.rs#L196-L248
[w-go]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L762-L771
[w-hist]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L847-L868
[w-keys]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/engine.rs#L67-L106
[w-mute]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L747-L761
[w-nav]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L773-L805
[bypass-win]: https://github.com/DontCallMeShurley/luma-browser/blob/f4b060844f520842052a46ba90b92a576fc90ea4/src/engine.rs#L370-L377
[bypass-host]: https://github.com/DontCallMeShurley/luma-browser/blob/f4b060844f520842052a46ba90b92a576fc90ea4/src/desktop.rs#L553-L557
[bypass-mac]: https://github.com/DontCallMeShurley/luma-browser/blob/f4b060844f520842052a46ba90b92a576fc90ea4/native/macos.m#L573-L584
[bypass-linux]: https://github.com/DontCallMeShurley/luma-browser/blob/f4b060844f520842052a46ba90b92a576fc90ea4/native/linux.c#L961-L966
[bypass-test]: https://github.com/DontCallMeShurley/luma-browser/blob/f4b060844f520842052a46ba90b92a576fc90ea4/ui/app.js#L2011-L2028
[w-new]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L708-L746
[w-open]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L482-L497
[w-star]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L825-L846
[w-vault]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L612-L645
[w-win]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/src/browser.rs#L657-L667
[zoom]: https://github.com/DontCallMeShurley/luma-browser/blob/64728d88bee9e8eeb1f5b06a8d8bbe17c2ba616e/ui/app.js#L712-L721
[find-bar]: https://github.com/DontCallMeShurley/luma-browser/blob/c20e3b3c6815d08e67799298161a62f98352b49d/ui/app.js#L719-L778
[find-test]: https://github.com/DontCallMeShurley/luma-browser/blob/c20e3b3c6815d08e67799298161a62f98352b49d/ui/app.js#L1204-L1226
[w-find]: https://github.com/DontCallMeShurley/luma-browser/blob/c20e3b3c6815d08e67799298161a62f98352b49d/src/find.rs
[k-find]: https://github.com/DontCallMeShurley/luma-browser/blob/c20e3b3c6815d08e67799298161a62f98352b49d/src/desktop.rs#L432-L457
[w-print]: https://github.com/DontCallMeShurley/luma-browser/blob/c20e3b3c6815d08e67799298161a62f98352b49d/src/browser.rs#L833-L844
[m-print]: https://github.com/DontCallMeShurley/luma-browser/blob/c20e3b3c6815d08e67799298161a62f98352b49d/native/macos.m#L618-L633
[l-print]: https://github.com/DontCallMeShurley/luma-browser/blob/c20e3b3c6815d08e67799298161a62f98352b49d/native/linux.c#L524-L532
[pins]: https://github.com/DontCallMeShurley/luma-browser/blob/f33ebf0461f1931f2e6378d854e3abd36fc839e4/src/tab_order.rs
[tab-checks]: https://github.com/DontCallMeShurley/luma-browser/blob/f33ebf0461f1931f2e6378d854e3abd36fc839e4/bench/tabs.py
[pin-state]: https://github.com/DontCallMeShurley/luma-browser/blob/f33ebf0461f1931f2e6378d854e3abd36fc839e4/src/session.rs
[group-close]: https://github.com/DontCallMeShurley/luma-browser/blob/f33ebf0461f1931f2e6378d854e3abd36fc839e4/ui/app.js#L805-L822
[w-close-many]: https://github.com/DontCallMeShurley/luma-browser/blob/f33ebf0461f1931f2e6378d854e3abd36fc839e4/src/browser.rs#L745-L776
[k-close-many]: https://github.com/DontCallMeShurley/luma-browser/blob/f33ebf0461f1931f2e6378d854e3abd36fc839e4/src/desktop.rs#L407-L437
[m-download]: https://github.com/DontCallMeShurley/luma-browser/blob/fe9d84e375a9ef3bb25977c80d81f219cad97811/native/macos.m#L315-L388
[l-download]: https://github.com/DontCallMeShurley/luma-browser/blob/fe9d84e375a9ef3bb25977c80d81f219cad97811/native/linux.c#L341-L408
[download-panel]: https://github.com/DontCallMeShurley/luma-browser/blob/fe9d84e375a9ef3bb25977c80d81f219cad97811/ui/app.js#L820-L919
[download-tests]: https://github.com/DontCallMeShurley/luma-browser/blob/fe9d84e375a9ef3bb25977c80d81f219cad97811/bench/downloads.py
[bm-code]: https://github.com/DontCallMeShurley/luma-browser/blob/adbe0d5a288d6d64103723255839e8e442a78ead/src/bookmarks.rs
[folder-open]: https://github.com/DontCallMeShurley/luma-browser/blob/92ac21b01feae8610ffbcebc907b86a6bff1a0ef/src/bookmarks.rs#L146-L174
[folder-w]: https://github.com/DontCallMeShurley/luma-browser/blob/92ac21b01feae8610ffbcebc907b86a6bff1a0ef/src/browser.rs#L972-L993
[folder-k]: https://github.com/DontCallMeShurley/luma-browser/blob/92ac21b01feae8610ffbcebc907b86a6bff1a0ef/src/desktop.rs#L600-L620
[folder-test]: https://github.com/DontCallMeShurley/luma-browser/blob/92ac21b01feae8610ffbcebc907b86a6bff1a0ef/bench/bookmark_folder.py#L91-L169
[bm-form]: https://github.com/DontCallMeShurley/luma-browser/blob/adbe0d5a288d6d64103723255839e8e442a78ead/ui/app.js#L514-L658
[bm-edit]: https://github.com/DontCallMeShurley/luma-browser/blob/adbe0d5a288d6d64103723255839e8e442a78ead/bench/bookmark_edit.py
[groups29]: https://github.com/DontCallMeShurley/luma-browser/blob/6eba1295f77ef27bc9a2b5fc484cfc9a3260ac42/bench/tab_groups.py
[reading29]: https://github.com/DontCallMeShurley/luma-browser/blob/6eba1295f77ef27bc9a2b5fc484cfc9a3260ac42/bench/reading_list.py
[home32]: https://github.com/DontCallMeShurley/luma-browser/blob/efcbafb060a2fc2c8a487ee0d8a55dc42f246fce/bench/home_control.py
[custom33]: https://github.com/DontCallMeShurley/luma-browser/blob/6cd0fdaf200e712814ccf2c17ff3d5769af9c327/bench/default_search.py
[qr34]: https://github.com/DontCallMeShurley/luma-browser/blob/59b7da801b4e0c23675a8b21fbaeeff541e5f6e3/src/page_qr.rs
[share34]: https://github.com/DontCallMeShurley/luma-browser/blob/59b7da801b4e0c23675a8b21fbaeeff541e5f6e3/bench/share_page.py
[focus34]: https://github.com/DontCallMeShurley/luma-browser/blob/59b7da801b4e0c23675a8b21fbaeeff541e5f6e3/bench/toolbar_focus.py
[folder35]: https://github.com/DontCallMeShurley/luma-browser/blob/91b33983ad580a70edebe29c1da602521b3eb6f1/bench/folder_append.py
