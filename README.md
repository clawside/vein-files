<div align="center">

<img src="docs/banner.png" alt="Vein Files — browse any folder, open any file, yours either way." width="100%">

![LICENSE](https://img.shields.io/badge/LICENSE-MIT-DC1F3A?style=flat-square&labelColor=1b1d21)
![VERSION](https://img.shields.io/badge/VERSION-0.5.0--pre--alpha-DC1F3A?style=flat-square&labelColor=1b1d21)
![BLOOD](https://img.shields.io/badge/BLOOD-0.0.23-DC1F3A?style=flat-square&labelColor=1b1d21)
![PLATFORM](https://img.shields.io/badge/PLATFORM-LINUX-DC1F3A?style=flat-square&labelColor=1b1d21)
![STATUS](https://img.shields.io/badge/STATUS-PRE--ALPHA-DC1F3A?style=flat-square&labelColor=1b1d21)

**A fast Linux file manager written in [Blood](https://github.com/anomalyco/blood).** Tabs, grid and list views with native photo thumbnails, a preview pane, an editable address bar, desktop actions, archive extraction, loop mounts, network shares and live USB/device places — native, local, no Electron. Interface in Spanish and English.

[Try Vein Files](#quick-start) · [Set up Matugen](#matugen) · [Report an issue](https://github.com/clawside/vein-files/issues/new)

</div>

Open **Downloads** in one tab and **Documents** in another. You can browse the first as a grid and view the second as a list. When you switch back, each tab keeps its folder, view, and history.

> [!NOTE]
> **0.5.0-pre-alpha** is the current development cycle. It focuses on the interface and browsing: the graphite restyle, native file thumbnails, image/text preview, an editable address bar, modern line icons, motion polish and live place updates. Prebuilt testing packages for this pre-alpha are on the [v0.5.0-pre-alpha release](https://github.com/clawside/vein-files/releases/tag/v0.5.0-pre-alpha); the earlier v0.4.0 builds remain available. Rename and Trash remain available and still ask before destructive actions; changes saved in an external editor affect the original file.

## What's new in 0.5.0 pre-alpha

- **Graphite interface with one red vein.** A new palette, a single red accent marking the active tab, place and selected file, a compact 232 px Places sidebar, 284 px preview pane and a quieter file grid. Rounded line icons cover the sidebar, toolbar, header, folders and files.
- **Native thumbnails on the files themselves.** Image files decode their own thumbnails and show them in both the grid and list views as soon as a folder opens; no thumbnail daemon or cache folder. Thumbnails fade in as they finish.
- **Preview pane.** Selecting a supported photo or text file opens a right-hand preview with format and dimensions (or line count), decoded internally by Blood. Selecting an unsupported or unreadable file shows a quiet inline message.
- **Editable address bar.** The toolbar path is now a real field: type an absolute path (`/home/you`), `~`, `~/folder` or a folder relative to the current folder and press Enter. Invalid paths leave the current view in place with a notice.
- **History beside the mark.** Back and forward chevrons moved to the header next to the Vein Files logo; each tab keeps its own history, folder, list/grid mode and scroll position.
- **Live places and freshness.** The sidebar refreshes every second: plugging or unplugging a USB drive, phone or network share updates the places list without restarting, and a tab leaves a folder that vanished instead of staying in a dead location. Mounted network shares replace the discovery shortcuts, and mounted devices show their real protocol/name.
- **Short transitions.** Selection, hover, tab, menu, thumbnail and preview changes animate with small settle curves—no looping effects, bouncing springs or heavy glow.
- **Bilingual and Trash-aware.** Spanish or English follows the system locale; Trash exposes Restore / Delete permanently and Empty Trash / Restore all from the context menu.

| Control | Action |
| --- | --- |
| ← and → | Back and forward in the tab's history |
| ↑ | Go up to the parent folder |
| ↓ | Return to the subfolder you just came from, or open the folder right-clicked |
| Right-click | Show the actions panel for that item, in both list and grid views |

**Open** enters a folder or uses the default application. **Open with…** shows the desktop picker. **Edit** uses the default editor for text files. For images and other formats, use **Open with…**.

**Rename** changes the name within the same folder. **Trash** uses GIO and never falls back to permanent deletion. Press **×** to close the panel. While an external dialog is open, the main window waits for your response. If you have another tab in the same folder, press **Reload** there to see the changes.

Inside **Trash**, the context menu adapts to the folder: right-click an item for **Restore** or **Delete permanently**; right-click empty space for **Empty Trash** or **Restore all**. Restoring uses the freedesktop `.trashinfo` metadata to put each item back in its original folder.

The interface is bilingual: it follows the system locale, using Spanish when `LC_ALL`, `LC_MESSAGES` or `LANG` starts with `es`, and English otherwise. Desktop dialogs follow the same rule.

### Address bar

The toolbar address bar mirrors the current folder and accepts:

- absolute paths (`/home/you/Projects` or `/mnt/data`)
- `~` for your home folder and `~/folder` for a folder inside it
- relative folder names (`Descargas`, `../Documents`)
- trailing slashes are accepted and normalized

Press **Enter** to navigate. The field selects all its text with **Ctrl+A** and stays focused for another path. If the target does not exist or is not a folder, the current tab stays where it is and a notice explains what failed. Back/forward history and the tab title update with each successful jump.

## Quick start

Prebuilt **testing** binaries for Linux are available on the [v0.5.0-pre-alpha release](https://github.com/clawside/vein-files/releases/tag/v0.5.0-pre-alpha):

| Package | Install / run |
| --- | --- |
| Fedora x86_64 (`.rpm`) | `sudo dnf install ./vein-files-0.5.0-1.fc44.x86_64.rpm` |
| Debian / Ubuntu amd64 (`.deb`) | `sudo apt install ./vein-files_0.5.0-1_amd64.deb` |
| Linux x86_64 (`.AppImage`) | `chmod +x vein-files-0.5.0-x86_64.AppImage && ./vein-files-0.5.0-x86_64.AppImage` |

These are early pre-alpha testing builds (AppImage metadata reports `0.5.0-pre-alpha`). To compile from source on Fedora with Wayland, install the dependencies first.

| Component | Requirements |
| --- | --- |
| Build | Git, [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and Clang 19 or later |
| Graphics | Vulkan driver and `wgpu-native` v29 in `/usr/local` |
| Development libraries | Wayland, XCB, xkbcommon, FreeType, HarfBuzz and Fontconfig |

For desktop actions and USB mounting, install PyGObject, GTK 3, udisks2 and filesystem helpers on Fedora if you do not already have them. The main interface uses Blood. Keep `vein_actions.py` next to the executable.

```bash
sudo dnf install python3-gobject gtk3 udisks2 ntfs-3g dosfstools exfatprogs
```

```bash
git clone https://github.com/clawside/vein-files.git
cd vein-files
bash test.sh
```

The [build script](test.sh) downloads a pinned Blood revision into the user cache, checks the code, runs the [tests](vein/vein_tests.blood), and opens the app if it detects a graphical session. If you build over SSH without a display, run the command it prints at the end in a terminal on your desktop.

To reopen the app from the project folder, run `./vein-files`.

To test rename and Trash in a temporary directory, plus the USB device selection and mount commands, run `/usr/bin/python3 test_actions.py`. Dialog responses are simulated.

## First walkthrough

1. Press **+** to open the current folder in another tab.
2. Type `~/Downloads` in the address bar and press **Enter**, or select **Downloads** in **Places**. Press **List** to switch views. If the sidebar is hidden, widen the window until it reaches 730 points. Click a photo to see its thumbnail in the grid and its preview on the right.
3. Press **Show hidden** and check the counter at the bottom. It shows how many items are visible and how many were read in total.
4. Switch back to the first tab to continue where you left off.

## Matugen

Vein Files includes a dark theme. To use the [Matugen](https://github.com/InioX/matugen) palette, run the following command once as a normal user with Python 3.11 or later.

```bash
python3 matugen.py
```

The [script](matugen.py) backs up the configuration file before adding the `[templates.vein_files]` section. Then generate your usual theme and press **Reload** in Vein Files. You can also close and reopen the app.

<details>
<summary>Glyph configuration and restoring the dark theme</summary>

If Glyph uses a different configuration file, pass its path: `python3 matugen.py /path/to/config.toml`. If Glyph regenerates that file, register the [template](vein-colors.tpl) in the source configuration.

Vein Files reads ten colors from `$XDG_CONFIG_HOME/vein-files/colors`, normally `~/.config/vein-files/colors`. The palette updates on start or when you press **Reload**. The compositor controls the window frame.

To disable the integration, remove the `[templates.vein_files]` section, rename the generated colors file, and press **Reload**.

</details>

<details>
<summary>Personal folders, devices and limits of this version</summary>

| Place | Location |
| --- | --- |
| Home and Computer | `$HOME` and `/` |
| Personal folders | Paths from XDG's `user-dirs.dirs`, with Spanish or English names as fallback |
| USB drives | Each mounted partition under `/run/media/$USER` gets its own **Unidad de USB · label** sidebar entry |
| Network | Mounted shares under `$XDG_RUNTIME_DIR/gvfs`, plus discovered SMB shares and **Connect…** while nothing is mounted |
| Trash | `$XDG_DATA_HOME/Trash/files`, normally `~/.local/share/Trash/files` |

### Network shares

**Network** discovers SMB/Samba hosts with NetBIOS broadcast and Avahi and lists their shares, plus a **Connect…** entry for manual SMB, SFTP, FTP, WebDAV, WebDAV HTTPS, AFP and NFS connections. When any network share is mounted, the shortcut list hides and the share appears under **Network** itself. Mounting uses GVfs and your desktop session; credentials are asked only when needed.

You can name hosts explicitly in `$XDG_CONFIG_HOME/vein-files/network.conf` (normally `~/.config/vein-files/network.conf`):

```ini
# SMB host(s) to scan for shares
host=DESK
# Optional direct shortcuts for other protocols
uri=sftp://user@server/|My server
uri=davs://server/webdav/|WebDAV
# Skip LAN discovery when hosts are configured explicitly
discover=no
```

Environment variables `VEIN_NET_HOSTS` (comma-separated hosts), `VEIN_NET_URIS` (comma-separated URIs, optional `|label`) and `VEIN_NET_DISCOVER=1` override the configuration. Installed GVfs backends determine the available protocols: `gvfs-smb` for SMB/Samba, built-in SFTP/FTP/WebDAV/AFP, and `gvfs-nfs` for NFS.

USB drives are mounted automatically when Vein Files starts. The sidebar refreshes every second: unplugging a USB drive, phone (Android MTP or iPhone) or network share updates the places list immediately, and the current tab leaves a vanished device instead of staying in a dead folder.

### Preview pane and thumbnails

Selecting an image or text file opens the preview pane on the right; image files also render small thumbnails directly inside their grid tiles and list rows.

- **Images are previewed natively** (PNG, JPEG, GIF, WebP, BMP, QOI, PPM) — decoded and scaled by Blood's own image package, with no external viewer or Python dependency. The preview shows the format and dimensions; thumbnails are generated on demand in the background (up to 66 × 50 pixels).
- **Text files** (`.txt`, `.md`, `.log`, `.csv`, `.json`, `.toml`, `.yaml`, `.ini`, `.conf`, `.xml`, `.html`, `.css`, `.js`, `.ts`, `.py`, `.sh`, `.c`, `.h`, `.cpp`, `.rs`, `.blood`, `.sql`, `Makefile`, `README`, `LICENSE`) are shown as scrollable, wrapped text with a line count.
- Unsupported, empty or unreadable files show an inline message instead of breaking the preview; a file over 32 MiB is skipped rather than freezing the window.
- Thumbnails are temporary GPU images owned by the active folder; switching folders releases them rather than keeping an on-disk cache.

Every mounted USB partition gets its own **Unidad de USB · label** entry in **Places**, so several drives are distinguishable and the sidebar scrolls when needed. NTFS (`ntfs-3g`), FAT/FAT32 (`vfat`), exFAT and other udisks2 filesystems are accepted without formatting or modifying the drive. Mounting runs as your user through udisks2, so it needs the local desktop session. If you insert a drive while the app is open, the one-second refresh mounts it and updates the sidebar automatically. If a location is unavailable, the previous view is kept.

Folder reading is synchronous. Directories with many entries may take a while to respond.

</details>

## Reporting an issue

[Open an issue](https://github.com/clawside/vein-files/issues/new) with your Fedora version, compositor, steps to reproduce the bug, and what happened. If you attach a screenshot or log, hide private paths and file names.
