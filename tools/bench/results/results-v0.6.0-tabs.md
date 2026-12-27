# Vein Files vs Thunar benchmark — v0.6.0-tabs

- Started: `2026-12-27T13:12:10-0400`  |  Finished: `2026-12-27T13:12:32-0400`
- Hardened host: `fedora` — kernel `7.3.11-200.fc44.x86_64`
- CPU: 12th Gen Intel(R) Core(TM) i7-12700H  |  MemTotal:       16052396 kB
- Hyprland: Hyprland 0.57.2 built from branch v0.57.2 at commit 11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947 clean (VERSION: bump to 0.57.2).  |  monitor: {'width': 1920, 'height': 1080, 'scale': 1}  |  workspace: `5`
- Vein Files binary: `/home/clawside/Projects/vein-files/vein-files`
- Vein SHA-256: `f6c7a645838666fcf1d9305ff583f24f176273bce60b6dda61bb9443842bf8e2`
- Thunar: `thunar 4.20.9 (Xfce 4.20)`
- Data root: `/home/clawside/bench-data` (kept for after-benchmark)
- Raw JSON: `/home/clawside/Projects/vein-files/bench-results/bench-20261227T171210Z-v0.6.0-tabs.json` | Markdown: `/home/clawside/Projects/vein-files/bench-results/bench-20261227T171210Z-v0.6.0-tabs.md`
- Loadavg start/end: `[1.64, 2.08, 3.33]` / `[1.57, 2.03, 3.27]`

## Conditions and definitions

- **cold**: fresh process; every file under the case dir passed through os.posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED); directory fadvise attempted; system libraries, previous app pages, inode/dentry caches and thumbnails (except bench-image thumbnails for images cold runs) are NOT dropped (no root).
- **warm**: fresh process launched immediately after the previous sample closed and its window disappeared, with warm page cache.
- **map**: wall time from just before fork/exec (Popen) until `hyprctl clients -j` reports mapped=true for the launched PID in the expected window class (and workspace 5 / 1896x1010 geometry).
- **settle**: after map: RSS must stay within max(256 kB, 0.5%) over a trailing 1.0 s window AND process CPU must be <= 30% of one core over a trailing 0.5 s window; minimum 1.0 s after map. Poll interval 50 ms.
- **idle**: 5.0 s immediately after settle, window focused on workspace 5, cursor parked at the desktop gap; RSS from /proc/PID/status VmRSS, CPU from /proc/PID/stat utime+stime (main process only, children excluded).
- **tab_cycles**: fresh warm launch, settle as above; Vein: left click + at (393,81), left click active tab x at (511,82) when 2 tabs; Thunar: Ctrl+T / Ctrl+W via uinput virtual keyboard; state transitions detected from region screenshots (grim, cursor parked outside region). 10 cycles. uinput mouse/keyboard need no root (ACL on /dev/uinput).
- **measurement_note**: All launches on dedicated persistent workspace 5 on the 1920x1080 laptop display via SSH; window tiled at 1896x1010. Shared desktop background load (Firefox, Spotify, Hermes, etc.) was NOT quiesced; loadavg is recorded. One app instance at a time; only this harness's PIDs are terminated.

### Test data

| Case | Path | Files | Size |
|---|---|---:|---:|
| txt-100 | `/home/clawside/bench-data/txt-100` | 100 | 0.0 MiB |
| txt-1000 | `/home/clawside/bench-data/txt-1000` | 1000 | 0.0 MiB |
| txt-10000 | `/home/clawside/bench-data/txt-10000` | 10000 | 0.2 MiB |
| txt-50000 | `/home/clawside/bench-data/txt-50000` | 50000 | 1.0 MiB |
| images | `/home/clawside/bench-data/images` | 800 | 15.7 MiB |

## Startup and idle — medians

| App | Case | Mode | ok/n | Map median (s) [min–max] | Settle median (s) [min–max] | RSS @settle median (MiB) | Idle CPU median (%) | RSS @idle median (MiB) |
|---|---|---|---:|---|---|---:|---:|---:|

## Startup and idle — raw samples

| App | Case | Mode | # | Map (s) | Settle (s) | RSS @settle (MiB) | Idle CPU (%) | RSS @idle (MiB) | Status | Focus ok | Load1 start |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|

## Repeated tab open/close — summary

| App | Folder | Cycles ok/total | Open state-change median (ms) | Open settle median (ms) | Close state-change median (ms) | Close settle median (ms) | RSS start→end (MiB) | Total wall (s) | Notes |
|---|---|---:|---:|---:|---:|---:|---|---:|---|
| vein | txt-1000 | 10/10 | 150.7 [131.9–196.1] | 661.3 [629.4–704.4] | 198.7 [188.1–211.5] | 684.9 [674.6–698.2] | 88.48 → 88.59 | 21.52 |  |

### Repeated tab open/close — raw cycles

| App | Cycle | Open change (ms) | Open settle (ms) | Close change (ms) | Close settle (ms) | RSS open (MiB) | RSS close (MiB) | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| vein | 1 | 196.1 | 704.4 | 202.4 | 687.9 | 88.6 | 88.6 | ok |
| vein | 2 | 155.8 | 661.5 | 192.0 | 677.6 | 88.6 | 88.6 | ok |
| vein | 3 | 151.0 | 651.7 | 211.5 | 698.2 | 88.6 | 88.6 | ok |
| vein | 4 | 150.3 | 665.1 | 200.5 | 686.6 | 88.6 | 88.6 | ok |
| vein | 5 | 141.6 | 648.8 | 207.0 | 692.2 | 88.6 | 88.6 | ok |
| vein | 6 | 155.8 | 661.5 | 188.1 | 674.6 | 88.6 | 88.6 | ok |
| vein | 7 | 149.8 | 661.1 | 207.6 | 692.4 | 88.6 | 88.6 | ok |
| vein | 8 | 152.3 | 667.9 | 196.8 | 683.0 | 88.6 | 88.6 | ok |
| vein | 9 | 131.9 | 629.4 | 190.6 | 676.6 | 88.6 | 88.6 | ok |
| vein | 10 | 138.1 | 647.9 | 195.1 | 683.1 | 88.6 | 88.6 | ok |

## Reproduce / benchmark an optimized build

Same harness and data, different binary and output paths:

```bash
python3 tools/bench/bench.py \
  --vein-bin /home/clawside/Projects/vein-files/vein-files \
  --data-root /home/clawside/bench-data \
  --label after \
  --output bench-results/after.json \
  --markdown bench-results/after.md
```

Harness: `tools/bench/bench.py`; input helper `tools/bench/bench_input.py`; data generator `tools/bench/make_data.py`; data root `/home/clawside/bench-data` (not copied into the repository).
