# Using Luma

[Download Luma](https://github.com/DontCallMeShurley/luma-browser/releases/latest) and check its SHA-256 against `SHA256SUMS.txt` from the same release. [Back up your profile](#local-data) before upgrading.

## Install

- **Windows x64** · Run `Luma.exe`. Install the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) if needed.
- **macOS 13+** · On Intel or Apple Silicon, open `Luma-macos-universal2.dmg`, drag Luma to Applications and eject the disk image.
- **Ubuntu 24.04 x64** · In the download folder, run `sudo apt install ./Luma-linux-x64.deb`. Open Luma from Applications or run `luma`.

Luma is experimental. Use test accounts. There’s no independent security audit or automatic updater. Windows and Linux builds are unsigned. The Mac app is ad hoc signed and lacks notarization. If blocked, [build from source](../CONTRIBUTING.md).

## Language and appearance

English is the default. Choose Spanish or Russian in **Menu → Settings → Language**. Restart for web content and WebView2 menus. Websites and system dialogs may use other languages.

**Customize Luma** controls themes, search, shortcuts and the bookmarks bar. In **Settings → Show Home button**, enter a simple HTTPS address or leave it blank for New tab. The Home shortcut also works when hidden.

After a connection failure, **Retry** can replace Reload for a direct address. It never resubmits a form.

## Everyday controls

| Action | Windows / Linux | Mac |
| --- | --- | --- |
| Address bar | Ctrl+L | ⌘L |
| Focus toolbar / menu / page | Shift+Alt+T / F10 / Ctrl+F6 | View menu |
| New / close tab | Ctrl+T / Ctrl+W | ⌘T / ⌘W |
| Search tabs | Ctrl+Shift+A | ⇧⌘A |
| Reopen last tab | Ctrl+Shift+T | ⇧⌘T |
| Home | Alt+Home | ⇧⌘H |
| Reload / force reload | Ctrl+R / Ctrl+Shift+R | ⌘R / ⇧⌘R |
| Bookmark page / all tabs | Ctrl+D / Ctrl+Shift+D | ⌘D / ⇧⌘D |
| Bookmarks | Ctrl+Shift+O | ⇧⌘O |
| History | Ctrl+H | ⌘Y |
| Downloads | Ctrl+J | ⇧⌘J |
| Find / print | Ctrl+F / Ctrl+P | ⌘F / ⌘P |

Type `luma://` to open a panel or search locally with `@tabs`, `@bookmarks`, `@history` or `@reading`. Choose with arrows and Enter. Alt+Enter opens a link in a new tab.

Try **Settings → Site search**. Map `gh` to `https://github.com/search?q=%s`, type `@gh rust` and check the host before pressing Enter.

Right-click **Back** or **Forward** for this tab’s history. In Find, press Enter or Shift+Enter to cycle matches.

**Menu → Share page** strips the query and fragment. Review the remaining address before copying it or showing a locally generated QR code.

To switch back to the tab you just left, open **Search tabs**, leave the search empty and keep **All tabs** selected. Click **Previous tab** or press Ctrl+Enter (⌘Enter on Mac). A sleeping tab loads only when selected.

In **Search tabs**, choose **Recently closed tabs** to search the closed list with the same text. The back button restores your open tabs query and filter. Changes to the closed tabs query stay in that panel.

**Search tabs → Duplicates → Mark extra copies** selects matching copies across all results. Nothing closes automatically. URLs must match, including queries and fragments. Luma skips grouped and loading tabs. It keeps active and pinned copies. Otherwise it keeps the first loaded copy, or the first tab if all are sleeping.

Ctrl+click tabs (⌘click on Mac) to mark them, or Shift+click a range. Right-click to move, pin, bookmark, unload or close the selection. Escape clears marks in the strip.

Right-click an unpinned tab and choose **Tab group** to set a name and color. Click the count to collapse or expand. Groups last for this window. **Bookmark group** saves the links.

**Save your work before unloading.** The tab menu offers **Unload tab** and **Unload background tabs**. **Unload group** includes collapsed pages. Luma asks first and skips active, pinned and loading tabs. Playback stops. Unsaved changes and Back/Forward history disappear. Select a tab to reload.

When a history or bookmark suggestion matches an open page, choose **Switch to this tab** to reuse it. With the suggestion highlighted, press **Tab** and then **Enter**. A moon marks a sleeping tab.

Open **⋮ → Performance** to see how many tabs are sleeping and review the tabs you can unload.

## Bookmarks

Middle-click a bookmark or history link to open it in the background. Pages load when selected. **Reading list** saves links. You still need a connection.

**Bookmark all tabs** saves full URLs, queries included, in the library and backup. In **Bookmarks → Folders**, choose **Open all**. You can open in the background or select **Open as a new group**.

**Import HTML** merges a UTF-8 Chrome or Netscape export, skipping exact duplicates and unsupported links. Check the counts before confirming. **Export HTML** creates an unencrypted file. Keep it private. Both actions allow 10,000 entries and 16 MiB.

## History

Search up to 400 distinct URLs by title or address. Filter by exact hostname and date. Choose **Group by site** to expand visits under each hostname. **Most pages** puts sites with more matching pages first.

**Delete matches** includes collapsed groups. Removing addresses also removes them from tab recovery and **Recently closed tabs** (up to 30 links). **Clear all history** empties all three lists regardless of filters. Open tabs and bookmarks stay.

## Downloads

Windows uses WebView2’s download dialog.

On Mac and Linux, download from the active page to an unused filename. Open **Downloads** to check progress, cancel or reveal files. **Clear list** keeps files. Quitting cancels transfers. Resume, retry and blob downloads are unavailable.

## Restore tabs

Go to **Settings → On startup**.

- **New tab** is the default and clears recovery data.
- **Open specific pages** saves up to 16 HTTPS addresses. Only the first loads at launch. Switching modes clears this list.
- **Offer to restore tabs after a crash** clears the list on normal exit.
- **Continue where you left off** reopens the active page. Other tabs load when selected.

Both recovery modes ask after a crash. Choose **Discard** or dismiss the prompt to decide later in **Menu → Restore tabs**. To continue next time, close the window. Closing the last tab excludes it.

`tabs.json` stores up to 64 HTTPS addresses in plain text, plus pin and selection information. Luma skips queries, fragments, nonstandard ports, local hosts, common login and payment paths and many opaque IDs. Sensitive URLs can still slip through. Forms, titles and passwords stay out.

## Local data

Quit Luma and copy the entire profile folder before upgrading or repairing it.

- Windows · `%LOCALAPPDATA%\LumaBrowser`
- macOS · `~/Library/Application Support/LumaBrowser`
- Linux · `$XDG_DATA_HOME/luma-browser`, usually `~/.local/share/luma-browser`

`library.json` stores settings, shortcuts, bookmarks and history in plain text. `library.recovery.json` excludes history. A `.damaged` copy may still contain it. Clearing history leaves cookies, site storage and passwords intact.

Luma uses a separate profile. Chrome sync, sign-in transfer and the Chrome extension store are unavailable.

## Windows features

These memory settings start off.

- **Prepare new tabs while typing** and **Keep a new tab ready** share a blank view for up to ten seconds. This uses extra memory. No page loads in advance.
- **Keep a spare renderer (experimental)** asks WebView2 to start an extra process. It can stay in memory beyond those ten seconds. Restart Luma after changing this setting. Both this option and **Keep a new tab ready** are off by default.
- Choose **Reduce background memory** to keep pages running or **Pause inactive tabs** to pause timers after five minutes. Pausing skips pinned, loading and audible tabs. Select to resume.

**Open in Chrome** and WebView2 password prompts are Windows-only.

**Passwords and import → Import from Chrome** accepts a local Google Password Manager CSV with `url`, `username` and `password` columns (16 MiB, 10,000 rows). **Keep the plain-text CSV out of synced folders and delete it after checking the import.**

The import preserves existing logins. The Windows-protected vault is separate from WebView2 autofill. Use the key icon on a matching HTTPS site to copy one field. Other apps can read the clipboard. Luma tries to clear its copy after 30 seconds if unchanged.

## Optional support

**Menu → About Luma → Support Luma** shows the public TRON address. Copying it or opening the explorer sends no funds.
