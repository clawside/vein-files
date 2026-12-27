# Changelog

## 0.6.2-pre-alpha — 2026-12-27

### Security hotfix
- Trash cross-filesystem restore now uses `_delete_source_verified` after the verified copy commit; concurrent source changes, uncertainty, or cancellation preserve the Trash item and its `.trashinfo`. Real `/dev/shm` → `/tmp` restore and race/cancel regressions added.
- Copy/move preflight rejects duplicate destination basenames within the same batch with `ConflictError` before any conflict dialog or write, preventing overwrite/rename/skip batches from destroying earlier results.
- Removed automatic stale-temp cleanup by filename/PID. Foreign files matching `.vein-*` are never deleted; leftovers are retained.
- `copy`/`move` report each completed/skipped item immediately. Worker includes stdout for all statuses; UI reports individual result lines on partial failure/cancellation, updates cut clipboard to only pending sources, and allows Paste to retry just those. Copy partials keep the clipboard intact.
- Service queue: `app_enqueue_service` returns `bool` and never drops silently; bounded pending retention (`svc_outbox`) provides backpressure and is drained incrementally; overflow/oversized requests show an explicit rejection notice. OP jobs are reserved only after capacity checks; large copy/move lists split safely by ≤64 sources and ≤32 KiB per request, with pending/op-job limits.
- Python helper: 49 tests. Blood: 48 tests. No GitHub Actions; all validation headless.

## 0.6.1-pre-alpha — 2026-12-27

### Security and data-integrity fixes
- Refuse copy/move when the destination is the source or an ancestor of any source (including multi-source batches), when the destination lies inside a source, when a destination symlink resolves to a source/ancestor, or when a destination directory shares an inode/alias with a source ancestor (symlink or bind mount). Applies to overwrite and all conflict policies before prompting or writing.
- Cross-filesystem move now records a complete manifest (type, mode, size, mtime/ctime, dev/ino, nlink, owner, symlink target, SHA-256) during the copy, verifies both source and destination temp tree before commit, verifies the source again after commit, atomically quarantines it as `.vein-moved-*`, verifies the quarantine, and only then deletes it. Any mismatch (including same-size/same-mtime content changes) keeps the original and returns an error without `MOVED`; the destination becomes a safe duplicate.
- Recursive deletion refuses mount points/bind mounts and filesystem boundary crossings; open/delete errors are no longer swallowed, so `delete_item`/`empty_trash` cannot report success on a partial delete. Trash-internal deletions and restores fsync their directories.
- Durability: fsync per copied file before close, fsync directories after children/metadata and after renames/commits, fsync parent on mkdir/touch/rename/restore/delete; fsync/backup cleanup errors raise without success. (Superseded in 0.6.2: automatic stale-temp cleanup by name/PID was removed; backups and quarantined moved sources remain retained.)
- Metadata: preserve mode bits, nanosecond atime/mtime, ownership when permitted, symlink targets/timestamps, and user/POSIX-ACL xattrs when supported, and verify them in the destination manifest. Source xattrs are included in identity checks.
- Trash cross-device restores use the verified copy engine and fsync before removing the Trash source; archive-extraction cleanup no longer uses `shutil.rmtree`.

### Tests and validation
- Python helper: 44 tests (12 new regression tests covering both critical audit findings, aliases/multi-source, mount guards, durability failure, stale temp recovery, xattrs, delete errors, and suppression of success output on partial multi-source failure).
- Blood: 43 tests including a headless `ui.Scene` interactive flow for Ctrl+C/Ctrl+V, conflict-modal Keep both click, operation Cancel button, Ctrl+X/Ctrl+V move, and incomplete-status notices. No desktop window was opened during validation; no GitHub Actions.

## 0.6.0-pre-alpha — 2026-12-27

### Stability and concurrency
- Bounded UI→worker request queues with non-blocking partial writes and per-frame response budgets.
- Separate local (list/thumbnail/preview/search) and service (network/mount/helper) Blood workers; worker EOF/errors release the UI instead of hanging.
- Deadlock-free shutdown: signal EOF, drain both result pipes, join with a bounded wait; stale navigation results discarded by generation/request IDs; tab close cancels its work.
- Sidebar places use semantic kinds (`place_kinds`), fixing Network/Trash and device positions when USB/phones are inserted or removed.

### File management and navigation
- Copy, cut, paste, move (cross-filesystem copy-verify-temp-commit then remove source), duplicate, new folder, new file, multi-selection, properties, eject.
- Persistent custom bookmarks (`~/.config/vein-files/bookmarks`), async cancelable recursive search (depth 8, 500 results), sorting by name/size/type/date with direction toggle.
- Operation progress with bytes/speed/ETA and cancellation; conflict modal (Replace / Skip / Keep both / Cancel); themed new-folder/file, conflict and properties modals; keyboard shortcuts.

### Security and integrity
- New secure helper operations with path validation, no-follow source opens, traversal/self-copy/root rejection, symlink-safe atomic temp commits, no silent overwrite, conflict RC 4, cancellation cleanup and bounded search.
- Existing Trash, archive, ISO and read-only AppImage protections retained.

### Performance
- Persistent FreeDesktop thumbnail cache (`$XDG_CACHE_HOME/thumbnails/normal/<md5(uri)>.png`) with `Thumb::URI`/`Thumb::MTime` validation and configurable limits (`memory_entries`, `thumbnail_files`, `thumbnail_disk_mb` in `~/.config/vein-files/cache.conf`); prunes old files.
- Explicit GPU preference via `VEIN_GPU` or `cache.conf` `gpu=` while keeping integrated GPU default and respecting `VK_*` user settings.
- Measured with `tools/bench/bench.py`: map 0.12–0.13 s, settle 1.19–1.79 s, RSS 87.9–92.0 MiB, idle CPU 0.0% across 100–50,000 files and images (3-sample medians; raw JSON in `tools/bench/results/`). 10 tab cycles: 90,680 KiB open and close (no growth), 1.13 s settle.

### Build and tests
- Local scripts: `scripts/check.sh`, `scripts/test.sh`, `scripts/benchmark.sh`, `scripts/release.sh`; pinned Blood 0.0.23 / wgpu-native / appimagetool with SHA-256 verification. GitHub Actions workflow removed (account Actions suspended).
- Blood 42/42 tests; Python helper 32/32 tests; benchmark harness and raw results vendored under `tools/bench/`.

### Known limitations
- Drag-and-drop, path autocomplete, undo, aggregate multi-job progress/queue UI, bookmark removal UI and skip-all conflict policies are not implemented yet; multi-item Trash/Delete queues per-item helper dialogs.

## 0.5.0-pre-alpha
- Graphite UI, native thumbnails and preview, editable address bar, inotify-driven places/Matugen, integrated GPU selection, async worker/virtualized views, security hardening for Trash/archives/AppImage/ISO.
