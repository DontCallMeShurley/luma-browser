# Using Luma

[Download the latest release](https://github.com/DontCallMeShurley/luma-browser/releases/latest) and choose the package for your computer. Compare its SHA-256 digest with `SHA256SUMS.txt` from the same release. Back up your profile before upgrading.

## Install

| Platform | Package | How to run |
| --- | --- | --- |
| Windows x64 | `Luma.exe` | Run the standalone executable. Install the [Microsoft WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) if needed. |
| macOS | `Luma-macos-universal2.dmg` for Intel and Apple Silicon | Open the disk image, drag `Luma.app` to Applications and eject the image. Requires macOS 13 or later. The app uses system WebKit. |
| Linux x64 | `Luma-linux-x64.deb` | On Ubuntu 24.04, run `sudo apt install ./Luma-linux-x64.deb` in the download folder. Launch Luma from Applications or run `luma`. |

Luma is experimental. Windows and Linux builds are unsigned. The macOS app has an ad hoc signature and has not been notarized. Your OS may block the binary. You can [build from source](../CONTRIBUTING.md). Use test accounts during evaluation. There is no automatic updater or independent security audit.

## Language and appearance

English is the default even if your Windows, macOS or Linux account uses a different language. Choose **Menu → Settings → Language** for Spanish or Russian. The shell changes immediately. Restart Luma for WebView2 menus and web content. Native system dialogs and websites may choose their own language. Personal bookmark names and site titles stay as entered.

**Customize Luma** also controls themes, search engines, the bookmarks bar and shortcuts.

**Settings → Show Home button** adds a button beside Reload. Leave its address blank for the New tab page or save a simple HTTPS address. The Home shortcut works even with the button hidden.

Middle-click a bookmark or history link to open a background tab. The page loads when selected. Ctrl+click (⌘click on Mac) does the same. Add Shift to open it in front.

On Windows, **Prepare new tabs while typing** and **Keep a new tab ready** share one blank view. Both start off and use extra memory for up to ten seconds. No page is fetched in advance.

On Windows, choose either **Reduce background memory** to keep pages running or **Pause inactive tabs** to pause timers and updates after five minutes in the background. Pausing skips pinned, loading and audible pages. Select a paused tab to resume it. WebView2 can decline to pause a page. Both settings start off.

## Everyday controls

**Menu → Share page** removes the query and fragment. Review the remaining address before copying it or showing a QR code. The code is generated locally for addresses up to 512 bytes.

| Action | Windows and Linux | macOS |
| --- | --- | --- |
| Focus address bar | Ctrl+L | ⌘L |
| Focus toolbar / menu button / page | Shift+Alt+T / F10 / Ctrl+F6 | View → Focus Toolbar / Focus Menu Button / Focus Page |
| Search open tabs | Ctrl+Shift+A | ⇧⌘A |
| New tab / close tab | Ctrl+T / Ctrl+W | ⌘T / ⌘W |
| Move the current tab left or right | Ctrl+Shift+Page Up / Page Down | Window → Move Tab Left / Right |
| Reopen a closed tab | Ctrl+Shift+T | ⇧⌘T |
| Home | Alt+Home | ⇧⌘H |
| Reload | Ctrl+R | ⌘R |
| Reload without cache | Ctrl+Shift+R or Ctrl+F5 | ⇧⌘R |
| Toggle bookmark | Ctrl+D | ⌘D |
| Bookmark all tabs | Ctrl+Shift+D | ⇧⌘D |
| Open bookmarks | Ctrl+Shift+O | ⇧⌘O |
| History | Ctrl+H | ⌘Y |
| Downloads | Ctrl+J | ⇧⌘J |
| Find in page | Ctrl+F | ⌘F |
| Next / previous match | Enter / Shift+Enter | Return / Shift+Return |
| Print | Ctrl+P | ⌘P |

Type `luma://` to pick a panel like Settings or History. Type `@` to choose a local search. Use `@tabs`, `@bookmarks`, `@history` or `@reading` followed by a search term. Arrow keys and Enter pick a result. Alt+Enter opens a link in a new tab.

In **Settings → Site search**, add a keyword such as `gh` with `https://github.com/search?q=%s`. Type `@gh rust` in either search box. Check the host and press Enter to send the query. The four built-in shortcuts stay local. Pick a shortcut in **Settings → Search engine** to make it the default. Check the host first. Switch defaults before editing it.

Right-click **Back** or **Forward** to jump to a page in this tab. With the button focused, press **Alt+Down** to open the same list.

Search tabs from the left arrow on the tab strip. Filter by **Duplicates**, **Pinned** or **Sleeping**. Duplicates must share the entire web address, including the query and fragment. Use the mouse wheel to scroll the strip.

Right-click a tab and choose **New tab to the right** to open a blank tab beside it. From a pinned tab the new tab opens after the last pin. **Move tab left** and **Move tab right** move the clicked tab one position within its group without selecting a background page.

Right-click any tab and choose **Pin tab** to keep it at the front. Drag within the pinned or regular group to reorder. Choose **Unpin tab** to put it back with regular tabs. Pinned tabs have no close button, but you can close one from its menu or with the keyboard.

Use **Ctrl+Click** (**⌘+Click** on Mac) to mark tabs or **Shift+Click** for a range. With the tab strip focused, use **Shift+Space** or **Shift+Arrow**. Drag marked tabs together within the pinned or regular group. Right-click to move, pin, unpin, bookmark, unload or close marked tabs. Closing skips pins and always leaves a tab open. Escape in the strip clears the marks.

Right-click an unpinned tab and choose **Tab group** to name and color it. Click the count to collapse or expand a group. Use **Bookmark group** to save the links or **Unload group** to free memory, including hidden pages. Groups last for this window. In **Search tabs**, select a group and press **Alt+↑** or **Alt+↓** to cycle groups without losing your query.

Right-click the active tab and choose **Unload background tabs**, or choose **Unload tab** on a single background tab. Luma asks for confirmation and skips pinned and loading tabs. Save your work first. Unloading stops playback and discards unsaved changes and back and forward history. Select a tab to reload it.

**Close other tabs** and **Close tabs to the right** show how many tabs will close and ask for confirmation. Both keep pinned tabs. Luma cancels the action if the set of affected tabs changes before you confirm.

**Find in page** searches the current page as you type. Use the arrow buttons or Enter and Shift+Enter to move between matches. Escape closes the search. Windows shows the number of matches when available. WebKit reports whether a match was found.

**Print** opens the browser preview on Windows or a system dialog on macOS and Linux. Review the destination before confirming. Available PDF options depend on the platform.

## Bookmarks

Use **Reading list** to save the current link for later. The local list holds up to 500 links. Opening a link still needs a connection.

Open **Bookmarks** to search names, addresses and folder paths. **Show more bookmarks** reveals another 80 matches. Searches cover the entire library.

Choose **Import HTML** for a UTF-8 Chrome or Netscape bookmarks export. Check the counts before confirming. Luma keeps your current bookmarks and skips exact duplicates, unsupported links and oversized entries. **Export HTML** writes all bookmarks to a new, unencrypted file. Keep it private. Both actions support up to 10,000 entries and 16 MiB.

Use **Add bookmark** or the pencil next to an entry to set its name, address and folder. Choose an existing folder or create one on the bookmarks bar. An empty folder disappears when its last bookmark moves or gets removed.

**Bookmark all tabs** saves the open web pages in tab order to a new folder. It includes duplicate addresses, pinned pages and sleeping tabs without loading them. Blank tabs are skipped. If the list changes before you save, reopen the dialog. These are normal bookmarks. Full addresses, including query strings, are saved in the local library and its backup.

Select a folder on the bookmarks bar or use **Bookmarks → Folders** for nested folders. Use the arrows to reorder folders under the same parent, or **Rename** to change a name. **Open all** loads the first page. Check **Open in background** to stay on your current page. Choose **Open as a new group** to keep tabs together under the folder name. Background pages wait until selected. For folders with more than 80 bookmarks, search by title, URL or subfolder, or use **Last page**. Home and End jump to the first and last links when a link has focus.

## History

Search up to 30 addresses in **Recently closed tabs**. Page Up and Page Down move through results. Reopened tabs keep their pins and return beside surviving neighbors. Form contents and page history are lost when a tab closes.

Choose **Group by site** to expand visits under each hostname. The first 32 visits or sites appear immediately. **Show all** reveals the rest. Search and **Delete matches** include results outside the first page and in collapsed groups.

Open **Menu → History** with **Ctrl+H** on Windows and Linux or **⌘Y** on macOS. Search titles and URLs, then narrow the results by exact hostname and date. `example.com` and `www.example.com` are separate sites. **Today**, **Last 7 days** and **Last 30 days** count local calendar days, including today.

Luma keeps up to 400 distinct HTTP or HTTPS URLs, newest first. Revisiting a URL moves it to the top. Luma skips URLs over 4,096 bytes or containing a username or password.

**Remove** deletes one address. **Delete matches** removes the filtered results after confirmation. If history changes, check the matches again. Both actions also remove those addresses from recently closed tabs and tab recovery. **Clear all history** empties all three lists even with filters applied. Open tabs and bookmarks stay in place.

## Downloads

On Windows, use the download arrow or **Ctrl+J** to open the WebView2 download dialog.

On Mac and Linux, start a download from an active HTTP or HTTPS page and choose an unused file name in the save dialog. Luma declines to replace an existing file. Open **Downloads** to check progress, cancel a transfer or show a completed file in its folder.

**Clear list** removes finished entries and leaves files and active transfers alone. The list holds the last 100 outcomes for the current session. Quitting cancels unfinished downloads. A crash can leave a temporary file. Resume, retry and blob downloads are unavailable on the WebKit ports.

## Restore tabs

Under **Settings → On startup**, choose a behavior.

- **New tab** is the default. No recovery list is kept.
- **Open specific pages** saves up to 16 simple HTTPS addresses locally. Only the first page loads at launch. Choosing another startup option clears this list.
- **Offer to restore tabs after a crash** deletes the recovery list on normal exit.
- **Continue where you left off** reopens the active page after a normal exit. Other pages wait until selected. An excluded active URL leaves the new tab page visible.

Both recovery modes ask before opening anything after an interruption. Dismiss the prompt to decide later under **Menu → Restore tabs**, or choose **Discard**. Close the window to keep tabs for the next launch. Closing the last tab explicitly excludes it.

The plain-text `tabs.json` file holds up to 64 eligible HTTPS addresses, the number of pinned pages, an active position and an exit flag. Pins return only when their pages are eligible for recovery. Queries, fragments, nonstandard ports, common login and payment paths, and many opaque identifiers are excluded. The filter cannot identify every sensitive address. The snapshot excludes form contents, titles and passwords. Clearing history or choosing **New tab** removes the list.

## Local data

The profile lives under `%LOCALAPPDATA%\LumaBrowser` on Windows, `~/Library/Application Support/LumaBrowser` on macOS, or `$XDG_DATA_HOME/luma-browser` on Linux (normally `~/.local/share/luma-browser`).

`library.json` stores settings, shortcuts, bookmarks and up to 400 recent page addresses in plain text. `library.recovery.json` backs up preferences and bookmarks without browsing history. A damaged original can be retained as a `.damaged` file, which may still contain history. Close all Luma windows and back up the directory before attempting manual recovery.

Clearing Luma history does not remove cookies, site storage or passwords held by the browser engine. Luma uses its own browser profile. Chrome sync, Chrome sign-in transfer and the Chrome extension store are unavailable.

## Windows features

WebView2 password prompts, local CSV import and **Open in Chrome** are specific to Windows. Some media controls are also limited on the WebKit ports.

You can select a Google Password Manager CSV under **Passwords and import → Import from Chrome**. Luma asks before adding records to its local Windows-protected vault. Files must be local, up to 16 MB and 10,000 rows, with `url`, `username` and `password` columns. Existing logins for the same site are preserved. Delete the plain-text CSV after checking the result and keep it out of synced folders.

Imported entries are separate from WebView2 autofill. On a matching HTTPS site, use the key icon to copy one field. Other apps can read the clipboard. Luma attempts to clear its copy after 30 seconds if unchanged.

## Optional support

**Menu → About Luma → Support Luma** shows the project's public TRON address. Copying it or opening its explorer page does not initiate a transfer.
