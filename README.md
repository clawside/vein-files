<div align="center">

<img src="docs/banner.png" alt="Vein Files — browse any folder, open any file, yours either way." width="100%">

![LICENSE](https://img.shields.io/badge/LICENSE-MIT-DC1F3A?style=flat-square&labelColor=1b1d21)
[![VERSION](https://img.shields.io/badge/VERSION-0.6.2--pre--alpha-DC1F3A?style=flat-square&labelColor=1b1d21)](https://github.com/clawside/vein-files/releases/tag/v0.6.2-pre-alpha)
![BLOOD](https://img.shields.io/badge/BLOOD-0.0.23-DC1F3A?style=flat-square&labelColor=1b1d21)
![PLATFORM](https://img.shields.io/badge/PLATFORM-LINUX-DC1F3A?style=flat-square&labelColor=1b1d21)
![STATUS](https://img.shields.io/badge/STATUS-PRE--ALPHA-DC1F3A?style=flat-square&labelColor=1b1d21)

**A fast Linux file manager written in [Blood](https://github.com/anomalyco/blood).** Tabs, grid and list views with native photo thumbnails, a preview pane, browser-style address bar and history, desktop actions, validated archive extraction, ISO loop mounts, read-only AppImage inspection, network shares and live USB/device places — native, local, no Electron. Interface in Spanish and English.

[Try Vein Files](#quick-start) · [Set up Matugen](#matugen) · [Report an issue](https://github.com/clawside/vein-files/issues/new)

</div>

Open **Downloads** in one tab and **Documents** in another. You can browse the first as a grid and view the second as a list. When you switch back, each tab keeps its folder, view, and history.

> [!NOTE]
> **0.6.2-pre-alpha** is a security hotfix over 0.6.1-pre-alpha. Cross-device Trash restoration now uses the verified move engine and keeps the Trash item and its `.trashinfo` on any uncertainty or cancellation. Batches reject duplicate destination basenames before any write. Automatic stale-temp cleanup by name/PID was removed so foreign files are never deleted; completed per-file results are reported on partial failures/cancellation, the cut clipboard retains only pending sources for retry, and the service request queue uses backpressure plus explicit rejection, pending-job retention, and safe chunking of large copy/move batches. Local validation only (no GitHub Actions). Prebuilt testing packages are attached to the [v0.6.2-pre-alpha release](https://github.com/clawside/vein-files/releases/tag/v0.6.2-pre-alpha); validate them against your desktop before relying on this pre-alpha for irreplaceable files.

## What's new in 0.6.2 pre-alpha (security hotfix)

- **Verified cross-device restore.** Cross-filesystem Trash restore now copies through the same manifest engine, verifies source and destination, commits with `fsync`, then removes the Trash source through `_delete_source_verified` (re-verifies identity/content/xattrs, quarantines, verifies quarantine, deletes). Any change, cancellation, or uncertainty keeps the original Trash item plus its `.trashinfo` unchanged; restore-all reports per-item failures and only removes metadata after safe deletion. A real `/dev/shm` → `/tmp` restore is covered.
- **Batch collision detection.** Before prompting or writing, a copy/move batch rejects duplicate destination basenames among its own items (`ConflictError`), even with `overwrite`/`rename`/`skip`. Moving `a/file` and `b/file` into one destination can no longer overwrite the first result and destroy both originals.
- **No unsafe temp cleanup.** Automatic `_cleanup_stale_temps` by filename/PID was removed entirely; foreign files matching `.vein-*` names and pid-looking names are never deleted. Incomplete temps remain hidden for manual inspection; backups and `.vein-moved-*` quarantine entries remain. Interrupted operations are inspected, not auto-purged.
- **Per-file partial results and retry of pending work.** `copy`/`move` emit each `COPIED`/`MOVED`/`SKIPPED` line immediately as each item finishes, even if a later item fails or is cancelled. The worker now returns stdout for every operation status; the UI parses completed result lines, includes them in the notice, reloads the tab, and for cut/move removes only the handled sources from the clipboard. The remaining pending sources stay in cut mode so Paste retries only them; copy partials keep the full clipboard. Cancellation after some completions follows the same path and never says done.
- **Service queue backpressure and batching.** `app_enqueue_service` now returns a result and never silently drops: full service output is retained in an explicitly bounded pending queue and retried on later frames; overflow or oversized requests are rejected with a visible notice. Pending OP jobs are checked before creating any `OpJob`, so rejected operations never leave orphaned jobs. Large `copy`/`move` source lists are split into safe chunks (≤64 sources and ≤32 KiB per request), with total pending/job limits enforced; each chunk is its own tracked job and can complete/fail independently.
- **Regression coverage.** 49 Python helper tests (real cross-device restore, concurrent Trash mutation, cancel-after-copy preservation, duplicate batch basenames, real partial CLI failure, preserved foreign temp names) and 48 Blood tests (queue backpressure/explicit rejection, split batches, partial move/copy clipboard and retry, partial cancellation). No GitHub Actions; validation headless.

## What's new in 0.6.1 pre-alpha (security and data integrity)

- **Ancestor overwrite fix.** Copy/move targets are validated against all sources before any conflict prompt or write. A target equal to or an ancestor of any source (for example copying `outer/outer` into `outer` with overwrite) is rejected, as are symlink targets resolving to an ancestor/source, shared directory inodes through symlink or bind mounts, targets inside a source tree, and multi-source batches with cross-source ancestor relationships. The same checks run again per item before work starts.
- **Robust cross-filesystem move verification.** The copy records per-entry type, mode, size, mtime/ctime, device/inode, link count, owner, symlink target, and SHA-256 content hashes. Before commit the source is re-verified against that manifest and the destination temp tree is hashed and compared. After commit, the source is verified again and atomically renamed to a hidden `.vein-moved-*` quarantine entry in the same directory, verified once more, and only then deleted. If anything changed or is uncertain (including a same-size/same-mtime replacement), the source is kept at its original name or the quarantine entry, the operation returns an error, and no `MOVED` line is emitted. Verification runs on the whole tree; destination keeps the safe copy.
- **Deletion and mount safety.** Recursive deletion checks every directory's device against its parent and refuses `/proc/self/mountinfo` mount points (including bind aliases), so deleting or overwriting a folder cannot descend into mounted filesystems. Open/delete errors are no longer swallowed: a failed recursive delete raises before `delete_item`/`empty_trash` can report success, and Trash/source dirs are fsynced.
- **Durability and recovery.** Copied files are fsynced before close and metadata is flushed; directories are fsynced after their children and after renames/commits; automatic cleanup of stale temps by name/PID was removed in 0.6.2 (leftovers are retained for manual inspection). `.vein-backup-*` and `.vein-moved-*` entries are deliberately retained for recovery after interruptions; failed fsync or a failed backup cleanup raises without printing success. `make_dir`, `touch`, rename, restore, delete, and Trash operations fsync their parent directories.
- **Metadata.** Regular files and directories preserve mode bits, nanosecond mtime/atime, owner/group when permitted (otherwise clearing EPERM only), and user/POSIX-ACL extended attributes when supported; destination metadata and xattrs are verified against the source manifest. Symlinks preserve targets and timestamps. Copy and restore paths share this verifier; Trash cross-device restores also verify and fsync.
- **Regression coverage.** 44 Python tests (including ancestor overwrite by path, symlink alias, multi-source, target symlink to ancestor, cross-FS same-size/same-mtime source mutation, mutation during copy, mount-point refusal during copy/move/delete/overwrite, fsync failure with no success, stale temp recovery, xattr preservation, non-swallowed delete errors, and buffered result lines on partial multi-source failure) and 43 Blood tests (new headless interactive Scene flow: Ctrl+C/Ctrl+V, conflict modal Keep-both activation, Cancel button, Ctrl+X/Ctrl+V move, and error status never reported as done).

## What's new in 0.6.0 pre-alpha

- **Concurrency and stability.** Bounded request queue with non-blocking partial writes; response processing is capped per frame; the local file worker and a separate network/service worker isolate slow SMB discovery and helper dialogs from browsing. Worker EOF/errors release the UI into a basic-mode notice instead of hanging; folder loads are generation-checked, stale results are discarded, and closing a tab cancels its queued thumbnails/previews. App shutdown sends EOF, drains both result pipes and joins the workers (with a hard timeout) instead of deadlocking on a full pipe.
- **File operations (real, secure helper backend).** Copy, cut, paste, duplicate, move, new folder, new file, rename, multi-selection, bulk copy/cut, trash/restore, permanent delete, properties and eject. Copy/move/duplicate/new create are queued as jobs in the service worker; the UI shows per-file bytes/speed/ETA and a Cancel button (the helper checks a cancel flag and removes partial temporary files). Conflicts ask with **Replace / Skip / Keep both / Cancel** in a themed modal. Cross-filesystem moves copy to a temp name, verify, commit atomically and only then remove the source. Security validation covers path traversal, symlinks, self-copy, root targets, no-follow opens, atomic temp commits and non-silent overwrite.
- **Navigation.** Async cancelable search over subfolders with a toolbar field and live result list (capped at 500, depth 8, skips symlinks and unreadable folders); sort by name, size, type or date (toggle direction); persistent bookmarks in `~/.config/vein-files/bookmarks`; per-tab history; keyboard selection/navigation and shortcuts (`Ctrl+C/X/V`, `Ctrl+D` duplicate, `Ctrl+Shift+N` folder, `Ctrl+Alt+N` file, `F2`, `Delete`, `↑/↓`).
- **Dialogs and themes.** New themed modals for new folder/file, properties, conflicts and operation progress; all colors come from the active Matugen palette and both light/dark themes are supported.
- **Persistent thumbnail cache.** Standard thumbnails are written to `$XDG_CACHE_HOME/thumbnails/normal/<md5(uri)>.png` with `Thumb::URI` and `Thumb::MTime` text chunks and validated on read; stale files are ignored without affecting the view. Per-tab memory entries and disk cache limits are configurable in `~/.config/vein-files/cache.conf` (`memory_entries`, `thumbnail_files`, `thumbnail_disk_mb`). Old cache files are pruned to the limits. An explicit `VEIN_GPU=nvidia|intel|amd|off` (or `gpu=` in `cache.conf`) overrides the default integrated-GPU selection; user `VK_DRIVER_FILES`/`VK_ICD_FILENAMES` are always respected.
- **Local validation and release scripts.** `scripts/check.sh`, `scripts/test.sh`, `scripts/benchmark.sh` and `scripts/release.sh` run entirely locally with pinned Blood/wgpu/appimagetool versions and SHA-256 verification; GitHub Actions is not used because the account's Actions are suspended. The benchmark harness and raw result JSON files live under `tools/bench/`.



- **Graphite interface with one red vein.** A new palette, a single red accent marking the active tab, place and selected file, a compact 232 px Places sidebar, 284 px preview pane and a quieter file grid. Rounded line icons cover the sidebar, toolbar, header, folders and files.
- **Browser-style address bar and history.** The toolbar path is an editable field that accepts absolute paths, `~`, `~/folder` and folders relative to the current directory. Back and forward chevrons live in the header next to the logo; each tab keeps its folder, list/grid mode, scroll position and history.
- **Fast, fluid browsing.** Directory reads, preview reads and image decodes run on a dedicated Blood worker thread outside the UI loop. List and grid views use real virtualization (`ui.VList`): a 50,000-entry folder only builds and lays out the visible rows plus a one-row margin. Thumbnails are decoded asynchronously only for visible rows, cached per tab (bounded to 512, released on folder/tab close) and invalidated by filesystem events. Startup no longer waits for USB/network discovery, and idle CPU is 0% in the benchmark.
- **Event-driven refresh, no polling timers.** Linux inotify events watch each tab's folder, the Matugen palette directory, removable-media roots and GVfs; the old one-second poll and 70 ms thumbnail timer are gone. Folder content, USB/phone/network places and the palette update from events. Network share discovery is lazy: it runs when you open **Network**, press **Reload**, or a mount changes.
- **Integrated GPU preferred.** When an Intel or AMD integrated GPU is present, Vein Files points the Vulkan loader and EGL at it before the window host starts, so the NVIDIA discrete GPU is not opened or woken for ordinary UI rendering.
- **Native thumbnails and preview.** Image files decode their own thumbnails in grid and list views; selecting a photo or text file opens the right-hand preview. Thumbnails are generated off the UI thread, prioritized for visible rows, capped at **512 per tab**, invalidated on filesystem changes, and released on folder/tab close together with the preview image.
- **Live Matugen palette.** The ten-color palette file is parsed strictly; a partial or malformed write keeps the last valid palette instead of falling back to defaults. Vein Files watches the palette directory with inotify and applies a new valid palette without a restart; **Reload** and startup still work.
- **Hardened Trash and restore.** Restore is authorized only inside your home Trash or freedesktop removable Trash layouts, validates `.trashinfo` `Path=` values (absolute or relative to the mount), rejects symlink traversal and out-of-device destinations, restores atomically without replacing existing items, and uses a safe temporary copy across filesystems. Permanent deletion is symlink-safe and never follows links.
- **Safer archives, ISOs and AppImages.** ZIP and TAR archives are validated and extracted in Python's standard library; `.7z`, `.rar`, `.gz`, `.xz` and `.bz2` use the `7z` tool. Traversal, symlinks/special files, duplicates, encryption, oversized trees and compression bombs are rejected before or after extraction. AppImage context action **Inspeccionar / Inspect** lists contents with `7z` without chmodding, executing or mounting the file. ISO mounts clean up their loop device if mounting fails.
- **Bounded network and USB commands.** Network mounts, discovery, USB mounting, `7z` extraction and archive listing run with timeouts instead of waiting indefinitely.
- **Quieter USB and network places.** USB drives are mounted at startup and when you press **Refresh** only. Inotify events on removable-media and GVfs roots detect mounts/unmounts without polling; vanished paths are left automatically. **Network** always offers **Conectar… / Connect…** while nothing is mounted, even before discovery runs, and hides the shortcuts while a share is mounted.
- **Bilingual and Trash-aware.** Spanish or English follows the system locale; Trash exposes Restore / Delete permanently and Empty Trash / Restore all from the context menu. Short transitions replace looping effects.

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

Prebuilt **testing** binaries for Linux are available on the [v0.6.2-pre-alpha release](https://github.com/clawside/vein-files/releases/tag/v0.6.2-pre-alpha):

| Package | Install / run |
| --- | --- |
| Fedora x86_64 (`.rpm`) | `sudo dnf install ./vein-files-0.6.2-1.fc44.x86_64.rpm` |
| Debian / Ubuntu amd64 (`.deb`) | `sudo apt install ./vein-files_0.6.2-1_amd64.deb` |
| Linux x86_64 (`.AppImage`) | `chmod +x vein-files-0.6.2-x86_64.AppImage && ./vein-files-0.6.2-x86_64.AppImage` |

These are early pre-alpha testing builds (AppImage metadata reports `0.6.2-pre-alpha`). To compile from source on Fedora with Wayland, install the dependencies first.

| Component | Requirements |
| --- | --- |
| Build | Git, [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and Clang 19 or later |
| Graphics | Vulkan driver and `wgpu-native` v29 in `/usr/local` |
| Development libraries | Wayland, XCB, xkbcommon, FreeType, HarfBuzz and Fontconfig |

For desktop actions, network shares, archive extraction and USB/ISO mounting, the main interface uses Blood and a Python helper (`vein_actions.py`). Keep `vein_actions.py` next to the executable. Install on Fedora:

```bash
sudo dnf install python3-gobject gtk3 udisks2 7zip ntfs-3g dosfstools exfatprogs
```

- **Python 3** with PyGObject and GTK 3 runs dialogs, network discovery and mounting. ZIP and TAR extraction use only Python's standard library (`zipfile`, `tarfile`); `unzip` and `unrar` are no longer required.
- **`7z`** (Fedora package `7zip`, or `p7zip-plugins` on older releases) is required for `.7z`, `.rar`, `.gz`, `.xz` and `.bz2` extraction, and for read-only AppImage inspection.
- **udisks2** provides `udisksctl` for USB and ISO loop mounts; **ntfs-3g**, **dosfstools** and **exfatprogs** cover common removable filesystems.
- For network shares, install the GVfs backends you need: `gvfs-smb` for SMB/Samba and `gvfs-nfs` for NFS. SFTP, FTP, WebDAV and AFP are built in.

```bash
git clone https://github.com/clawside/vein-files.git
cd vein-files
bash test.sh
```

The [build script](test.sh) downloads a pinned Blood revision into the user cache, checks the code, runs the Blood tests, builds the binary, and opens the app if it detects a graphical session. If you build over SSH without a display, run the command it prints at the end in a terminal on your desktop.

To reopen the app from the project folder, run `./vein-files`.

## Testing

```bash
bash scripts/check.sh         # pinned Blood check + Python compile + bash -n; report in reports/
bash scripts/test.sh          # Blood 48 tests + Python helper 49 tests; report in reports/
bash scripts/benchmark.sh      # optional benchmark (needs Fedora/Hyprland; see tools/bench/README.md)
```

- **Blood:** 48/48 tests pass, and the binary builds. Regressions cover bounded virtualization, wheel scrolling, thumbnail priority/eviction, worker cancellation/generation, bounded queues, partial non-blocking writes, worker disconnect recovery, tab-close cancellation, sidebar place identities, sorting, bookmarks, modal rendering, operation job state, persistent thumbnail cache validation/limits, the headless interactive copy/paste/conflict/cancel/move flow, service queue backpressure/rejection, split large batches, and partial result/clipboard retry and cancellation handling.
- **Python helper:** 49/49 tests pass. Headless tests cover rename, Trash/restore/authorization/real cross-device restore with verified move deletion, concurrent Trash mutation and cancel preservation, archives, AppImage inspection, ISO cleanup, timeouts, network configuration, secure copy/move/duplicate/mkdir/touch, traversal/symlink/self-copy/root/ancestor rejection, batch duplicate-name conflicts, conflict policies, cancellation cleanup, properties, search, eject, progress/cancel flags, mount-point refusal, fsync failure without success, metadata/xattr preservation, cross-filesystem source mutation detection, partial result reporting, and preservation of foreign `.vein-*` names.
- **No GitHub Actions:** the former workflow file was removed; all validation runs through `scripts/*.sh` locally.
- **Runtime checks:** live inotify refresh, Matugen palette replacement/restoration, image preview, 50,000-entry navigation, virtualized thumbnail loading, no NVIDIA file descriptors, and helper CLI copy/progress/cancel flows.

## Measured performance (0.6.0 pre-alpha)

Final 0.6.0 build measured with the same harness, workspace, data and three-sample median protocol (raw JSON: `tools/bench/results/results-v0.6.0-startup.json` and `results-v0.6.0-tabs.json`):

| Case | Mode | Map (s) | Settle (s) | RSS (MiB) | Idle CPU (%) |
|---|---:|---:|---:|---:|---:|
| txt-100 | cold / warm | 0.127 / 0.125 | 1.191 / 1.186 | 87.86 / 88.04 | 0.0 / 0.0 |
| txt-1000 | cold / warm | 0.128 / 0.128 | 1.191 / 1.190 | 88.70 / 88.70 | 0.0 / 0.0 |
| txt-10000 | cold / warm | 0.128 / 0.128 | 1.190 / 1.191 | 88.93 / 88.85 | 0.0 / 0.0 |
| txt-50000 | cold / warm | 0.124 / 0.127 | 1.294 / 1.438 | 90.63 / 90.52 | 0.0 / 0.0 |
| images | cold / warm | 0.127 / 0.126 | 1.790 / 1.339 | 91.98 / 91.28 | 0.0 / 0.0 |

The 50,000-file case holds the ~90 MiB target and 0.0% idle CPU. Ten repeated tab open/close cycles in txt-1000 stayed at 90,680 KiB both open and close (no leak), map 0.123 s, settle 1.133 s, median open/close visual change 150.7/198.7 ms, total wall 21.5 s. Compared with v0.5.0, startup/CPU/RSS are essentially unchanged (small directories ~+1 MiB from the extra worker/cache state), while the image case takes ~0.3–0.4 s longer to settle because thumbnails are now persisted as validated PNGs on first use. Thunar remains lighter on RSS (~53–60 MiB for text/images) but Vein keeps its faster map/settle and lower memory than the historical baseline.

### Historical 0.5.0 pre-alpha measurements

Harness: `bench.py` on the Fedora 44 / Hyprland laptop (i7-12700H, 16 GB, RTX 3060 Laptop + Intel Iris Xe, 1920×1080 workspace 5, window 1896×1010). Directories: `/home/clawside/bench-data` with plain `.txt` folders (100/1,000/10,000/50,000 files) and an `images` folder (800 PNG/JPEG, 15.7 MiB). Three samples per cell (median); cold evicts file pages with `posix_fadvise(DONTNEED)`, warm uses page cache; `map` is fork/exec→window mapped, `settle` requires RSS stable ≥1 s and CPU ≤30%, then 5 s idle measurement. Desktop background load was shared and is recorded in the raw JSON.

| Case | Mode | Vein before map | Vein after map | Thunar map | Vein before RSS | Vein after RSS | Thunar RSS | Vein before idle CPU | Vein after idle CPU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| txt-100 | cold | 4.458 s | 0.126 s | 0.251 s | 152.32 MiB | 86.63 MiB | 52.72 MiB | 0.6% | 0.0% |
| txt-100 | warm | 4.481 s | 0.127 s | 0.279 s | 152.45 MiB | 86.65 MiB | 52.66 MiB | 0.4% | 0.0% |
| txt-1000 | cold | 4.447 s | 0.129 s | 0.286 s | 164.97 MiB | 87.27 MiB | 55.41 MiB | 1.4% | 0.0% |
| txt-1000 | warm | 4.463 s | 0.129 s | 0.318 s | 165.05 MiB | 87.20 MiB | 55.30 MiB | 1.0% | 0.0% |
| txt-10000 | cold | 4.537 s | 0.099 s | 0.283 s | 277.64 MiB | 87.77 MiB | 83.55 MiB | 7.8% | 0.0% |
| txt-10000 | warm | 4.525 s | 0.129 s | 0.245 s | 277.64 MiB | 87.74 MiB | 83.29 MiB | 7.0% | 0.0% |
| txt-50000 | cold | 4.876 s | 0.125 s | 0.285 s | 769.08 MiB | 89.05 MiB | 208.40 MiB | 34.6% | 0.0% |
| txt-50000 | warm | 4.868 s | 0.100 s | 0.246 s | 760.63 MiB | 89.08 MiB | 208.55 MiB | 35.2% | 0.0% |
| images | cold | 4.454 s | 0.129 s | 0.277 s | 165.35 MiB | 91.34 MiB | 59.55 MiB | 35.6% | 0.0% |
| images | warm | 4.445 s | 0.126 s | 0.275 s | 165.66 MiB | 91.18 MiB | 59.58 MiB | 36.8% | 0.2% |

Tab cycles (10× open/close in a 1,000-file folder): Vein map 4.52 s → 0.20 s, settle 6.49 s → 1.21 s, RSS 167.0 MiB → 87.5 MiB; Thunar map 0.27 s, settle 1.34 s, RSS 56.1 MiB. Median open/close visual change: Vein 144.4/189.6 ms before, 152.6/201.1 ms after, Thunar 151.3/161.4 ms. Navigation/scroll responsiveness is evidenced by the 11.9–14.3 s image settle and 35–37% CPU before versus 1.44 s and 0% after; the virtualized list scrolls 800 images with only visible thumbnails decoded.

### Performance architecture and obstacles

- **Blood threading limits.** `Thread.spawn` entries cannot capture locals or use `Unix`/`Env`/`Signals`; persistent thread handles are linear. Solution without new dependencies: one persistent worker thread owns raw request/result pipe ends passed in a `WorkerJob`; the UI owns the other ends as plain `i32` descriptors and registers the result read end with `Shell.fd` (level-triggered wake). The handle is joined only at shutdown after closing the request write end.
- **File notifications.** Blood's std has no public high-level watch service in 0.0.23; Vein Files uses the existing `std.sys.pal_watch_linux_*` inotify wrappers (already in the pinned toolchain) and registers the inotify descriptor with `Shell.fd`. Events are drained non-blocking and mapped by watch descriptor to folder/palette/media/GVfs actions.
- **Cancellation.** Each tab has a generation counter. Folder changes increment it and send `CANCEL tab gen`; the worker drops queued work for older generations, results are validated against generation/request IDs on arrival, and at most four thumbnail requests and one preview request are in flight (preview selections coalesce to the latest choice).
- **GPU wake avoidance.** The window host creates its Vulkan instance once and wgpu otherwise selects among all adapters. Before opening the window, `configure_gpu_env` reads `/sys/class/drm/renderD*/device/vendor` and, when an Intel/AMD integrated adapter is present, sets `VK_DRIVER_FILES`/`VK_ICD_FILENAMES` and `__EGL_VENDOR_LIBRARY_FILENAMES` (Mesa EGL) using a small `setenv` FFI declaration already permitted by the package (`ffi.symbols`). This keeps the NVIDIA driver libraries and `/dev/nvidia*` out of the process (measured RSS 160 → 91 MiB on the same images case). On systems without an integrated GPU the environment is left untouched.
- **Optional network discovery.** SMB/NetBIOS discovery takes ~4 s (`net-list`). Running it synchronously used to delay first paint by ~4.4 s; it now runs in the worker only when Network is opened, Reload is pressed, or a GVfs event occurs, while **Connect…** is available from the start.
- **Thumbnail cache.** Per-tab memory cache defaults to 512 entries (configurable via `memory_entries`), round-robin eviction skips the item being inserted, `thumb_pending`/`thumb_failed` prevent duplicate or retry loops, and folder changes/reloads release textures and clear caches. Persisted PNG thumbnails live under `$XDG_CACHE_HOME/thumbnails/normal` with `Thumb::URI`/`Thumb::MTime` chunks; `thumbnail_files`/`thumbnail_disk_mb` bound the disk cache and old entries are pruned.
- **Separate local and service workers.** Two worker threads share the same raw-pipe protocol: the local worker handles LIST/THUMB/PREVIEW/SEARCH/CANCEL, while the service worker runs slow network discovery, mounts and helper jobs (copy/move/duplicate/properties/actions), so an SMB scan or a dialog never blocks folder navigation. Responses are budgeted per wake/frame; request queues are byte/line bounded and auxiliary requests are dropped under backpressure with pending-state cleanup.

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

The [script](matugen.py) backs up the configuration file before adding the `[templates.vein_files]` section. Then generate your usual theme; Vein Files watches the palette file and applies it live. You can also press **Reload**, or close and reopen the app.

<details>
<summary>Glyph configuration, live reload and restoring the dark theme</summary>

If Glyph uses a different configuration file, pass its path: `python3 matugen.py /path/to/config.toml`. If Glyph regenerates that file, register the [template](vein-colors.tpl) in the source configuration.

Vein Files reads ten `#RRGGBB` colors from `$XDG_CONFIG_HOME/vein-files/colors`, normally `~/.config/vein-files/colors`. It watches that directory with inotify and applies a new palette when the file changes; **Reload** forces the same read. A missing event still falls back to the stat check on Reload or startup. The file must contain exactly ten valid colors. If Matugen writes a partial or malformed file, the last valid palette stays active rather than resetting to defaults. Before any valid palette is loaded, the built-in dark palette is used. The compositor controls the window frame.

To disable the integration, remove the `[templates.vein_files]` section, rename the generated colors file, and press **Reload**.

</details>

## Trash and security behavior

- **Authorized Trash roots only.** Restore, permanent delete, Empty Trash and Restore all operate only on your home Trash (`$XDG_DATA_HOME/Trash`, normally `~/.local/share/Trash`) or a freedesktop removable Trash: `.Trash-$uid` or `.Trash/$uid` at a real mount point. A shared `.Trash` must be sticky and world-writable, the per-user directory must belong to your UID, and symlinked Trash directories are rejected.
- **Bounded, validated metadata.** `.trashinfo` files are opened as regular files without following symlinks and read with a 64 KiB cap. `Path=` accepts absolute paths and paths relative to the Trash mount, with percent-decoding validated. Traversal components, NUL bytes, malformed encodings, paths inside any Trash directory, and destinations outside the original device are rejected.
- **No overwrite on restore.** Restore uses `RENAME_NOREPLACE`, so an existing destination file or broken symlink is never replaced. Across filesystems, Vein Files copies into a private temporary entry in the destination directory, atomically renames that entry into place without replacing an existing name, and removes the temporary entry on failure.
- **Symlink-safe deletion.** Permanent deletion and Empty Trash walk directory entries with file-descriptor operations and `O_NOFOLLOW`; they never follow symlinks (a link is removed, not its target). Restore rejects unsupported special file types.
- **Confirmation for destructive actions.** Move to Trash, Delete permanently, Empty Trash and Restore all ask before acting. Moving to Trash uses GIO and never falls back to permanent deletion.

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

**Network** discovers SMB/Samba hosts with NetBIOS broadcast and Avahi and lists their shares. **Connect…** is always present while no share is mounted, even if discovery finds nothing, and opens manual SMB, SFTP, FTP, WebDAV, WebDAV HTTPS, AFP and NFS connections. When any network share is mounted, the shortcut list and **Connect…** hide and the share appears under **Network** itself. Mounting uses GVfs and your desktop session; credentials are asked only when needed, and network operations have bounded timeouts.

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

### USB drives and live places

USB drives are mounted automatically when Vein Files starts and when you press **Refresh**; there is no periodic auto-mount loop. Inotify events on `/run/media/$USER` and the GVfs root update the places list when a drive, phone (Android MTP or iPhone) or network share appears or disappears; mounted shares replace discovery shortcuts, and a tab leaves a vanished device instead of staying in a dead folder. If you insert a drive while the app is open, press **Refresh** to mount it (media-root events also trigger a mount attempt).

Every mounted USB partition gets its own **Unidad de USB · label** entry in **Places**, so several drives are distinguishable and the sidebar scrolls when needed. NTFS (`ntfs-3g` / `ntfs3`), FAT/FAT32 (`vfat`), exFAT and other udisks2 filesystems are accepted without formatting or modifying the drive. Mounting runs as your user through udisks2, so it needs the local desktop session. If a location is unavailable, the previous view is kept.

### Preview pane and thumbnails

Selecting an image or text file opens the preview pane on the right; image files also render small thumbnails directly inside their grid tiles and list rows.

- **Images are previewed natively** (PNG, JPEG, GIF, WebP, BMP, QOI, PPM) — decoded and scaled by Blood's own image package, with no external viewer or Python dependency. The preview shows the format and dimensions; thumbnails (up to 66 × 50 pixels) and previews are decoded asynchronously on the worker thread, with thumbnails prioritized for visible rows.
- **Thumbnail cap and release.** Each tab keeps at most **512** thumbnails; eviction is round-robin and skip-protected, and filesystem changes invalidate the cache. Changing folder releases that tab's old thumbnails; closing a tab releases its thumbnails and clears its preview image. Graphics uploads are released through `WindowHost.release_image` on replacement, folder change and tab close.
- **Text files** (`.txt`, `.md`, `.log`, `.csv`, `.json`, `.toml`, `.yaml`, `.ini`, `.conf`, `.xml`, `.html`, `.css`, `.js`, `.ts`, `.py`, `.sh`, `.c`, `.h`, `.cpp`, `.rs`, `.blood`, `.sql`, `Makefile`, `README`, `LICENSE`) are shown as scrollable, wrapped text with a line count.
- Unsupported, empty or unreadable files show an inline message instead of breaking the preview. Image preview and thumbnail reads are bounded at 32 MiB and text previews at 256 KiB, so oversized files are skipped instead of freezing the window.
- Thumbnails are GPU images owned by the active folder plus a persistent FreeDesktop cache validated by `Thumb::URI`/`Thumb::MTime`; invalid or unreadable cache files are ignored.

### Archives, ISOs and AppImages

- **Extract here** creates a unique destination folder beside the archive. The selected archive must be a regular file opened without following symlinks. ZIP and TAR (`.zip`, `.tar`, `.tar.gz`, `.tar.xz`, `.tar.bz2`, `.tgz`, `.txz`, `.tbz2`) are handled by Python's standard library; `.7z`, `.rar`, `.gz`, `.xz` and `.bz2` use `7z`.
- Archive names are validated before writing: absolute paths, `..` traversal, backslashes, duplicate entries, encrypted ZIP entries, symlinks and special files are rejected. Extraction is capped at **20,000 entries**, **4 GiB uncompressed** and a **1000× compression ratio**, and the extracted tree is audited against the same limits. A failed extraction removes its partial destination folder. For `7z`/RAR and single-file compressed streams, the listing is validated first with `7z l -slt` and the result is audited after extraction.
- **Inspect** (shown for `.AppImage`/`.appimage`) validates the AppImage ELF/AI header and lists contents read-only with `7z`, showing entry count, uncompressed size and a sample of paths. It never changes permissions, executes the file or mounts it.
- **Mount** (shown for `.iso`/`.img`) sets up a read-only loop device with `udisksctl` and mounts it through udisks2. If the mount fails or times out, the loop device is deleted. Mount and extraction commands have bounded timeouts.

</details>

## Roadmap / not yet implemented

- Drag-and-drop (internal and from external applications), path autocomplete, and safe undo for copy/move.
- Aggregate operation progress across queued jobs and speed/ETA for directory copies; currently each file reports its own progress and queued jobs run serially with a visible status.
- Bookmark removal UI, and separate conflict choices for "skip all"/"apply to all" in multi-file conflicts.
- Remove/rename bookmark management; multi-item Trash/Delete currently queues one confirmation/action per item through the existing helper dialogs.

## Reporting an issue

[Open an issue](https://github.com/clawside/vein-files/issues/new) with your Fedora version, compositor, steps to reproduce the bug, and what happened. If you attach a screenshot or log, hide private paths and file names.
