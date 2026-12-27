# Vein Files vs Thunar benchmark — baseline-images

- Started: `2026-12-27T11:53:49-0400`  |  Finished: `2026-12-27T11:56:37-0400`
- Hardened host: `fedora` — kernel `7.3.11-200.fc44.x86_64`
- CPU: 12th Gen Intel(R) Core(TM) i7-12700H  |  MemTotal:       16052396 kB
- Hyprland: Hyprland 0.57.2 built from branch v0.57.2 at commit 11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947 clean (VERSION: bump to 0.57.2).  |  monitor: {'width': 1920, 'height': 1080, 'scale': 1}  |  workspace: `5`
- Vein Files binary: `/home/clawside/bench-bin-before/vein-files`
- Vein SHA-256: `f7dd84adf9012adccc7a531e0bfdb431ac08f160b0ba0466a79fef05cb34de1b`
- Thunar: `thunar 4.20.9 (Xfce 4.20)`
- Data root: `/home/clawside/bench-data` (kept for after-benchmark)
- Raw JSON: `/home/clawside/bench/results-baseline-images.json` | Markdown: `/home/clawside/bench/results-baseline-images.md`
- Loadavg start/end: `[1.8, 2.29, 2.74]` / `[1.49, 2.08, 2.59]`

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
| vein | images | cold | 3/3 | 4.454 [4.413–4.459] | 11.900 [8.334–17.295] | 165.35 | 35.597 | 166.02 |
| vein | images | warm | 3/3 | 4.444 [4.426–4.493] | 14.296 [9.227–22.659] | 165.66 | 36.798 | 166.27 |
| thunar | images | cold | 3/3 | 0.277 [0.246–0.286] | 1.804 [1.796–1.814] | 59.55 | 0.2 | 59.61 |
| thunar | images | warm | 3/3 | 0.275 [0.274–0.355] | 1.390 [1.389–1.470] | 59.58 | 0.0 | 59.58 |

## Startup and idle — raw samples

| App | Case | Mode | # | Map (s) | Settle (s) | RSS @settle (MiB) | Idle CPU (%) | RSS @idle (MiB) | Status | Focus ok | Load1 start |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| thunar | images | cold | 1 | 0.246 | 1.814 | 59.5 | 1.60 | 59.7 | ok | NO | 1.62 |
| thunar | images | cold | 2 | 0.277 | 1.796 | 59.5 | 0.00 | 59.5 | ok | yes | 2.16 |
| thunar | images | cold | 3 | 0.286 | 1.804 | 59.6 | 0.20 | 59.6 | ok | yes | 1.64 |
| thunar | images | warm | 1 | 0.274 | 1.389 | 59.6 | 0.20 | 59.6 | ok | yes | 2.58 |
| thunar | images | warm | 2 | 0.275 | 1.390 | 59.5 | 0.00 | 59.5 | ok | yes | 1.93 |
| thunar | images | warm | 3 | 0.355 | 1.470 | 59.6 | 0.00 | 59.6 | ok | yes | 1.49 |
| vein | images | cold | 1 | 4.459 | 8.334 | 163.8 | 35.60 | 165.7 | ok | yes | 1.80 |
| vein | images | cold | 2 | 4.413 | 17.295 | 166.0 | 35.20 | 166.6 | ok | yes | 2.27 |
| vein | images | cold | 3 | 4.454 | 11.900 | 165.3 | 36.60 | 166.0 | ok | yes | 1.77 |
| vein | images | warm | 1 | 4.493 | 22.659 | 166.7 | 22.20 | 166.7 | ok | yes | 3.45 |
| vein | images | warm | 2 | 4.444 | 9.227 | 163.8 | 36.80 | 165.6 | ok | yes | 1.91 |
| vein | images | warm | 3 | 4.426 | 14.296 | 165.7 | 37.80 | 166.3 | ok | yes | 1.51 |

### Invalid / retried startup attempts

| App | Case | Mode | # | Status | Error |
|---|---|---|---:|---|---|
| vein | images | warm | 1 | invalid_window | window workspace/geometry mismatch: {'class': 'vein-files', 'title': 'Vein Files', 'workspace': '2', 'at': [12, 58], 'size': [936, 1010], 'xwayland': False} |

## Repeated tab open/close — summary

| App | Folder | Cycles ok/total | Open state-change median (ms) | Open settle median (ms) | Close state-change median (ms) | Close settle median (ms) | RSS start→end (MiB) | Total wall (s) | Notes |
|---|---|---:|---:|---:|---:|---:|---|---:|---|

### Repeated tab open/close — raw cycles

| App | Cycle | Open change (ms) | Open settle (ms) | Close change (ms) | Close settle (ms) | RSS open (MiB) | RSS close (MiB) | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---|

## Reproduce / benchmark an optimized build

Same harness and data, different binary and output paths:

```bash
ssh clawside@192.168.0.200 'python3 /home/clawside/bench/bench.py \
  --vein-bin /path/to/optimized/vein-files \
  --label after \
  --output /home/clawside/bench/results-after.json \
  --markdown /home/clawside/bench/results-after.md'
```

Harness: `/home/clawside/bench/bench.py`; input helper `/home/clawside/bench/bench_input.py`; data generator `/home/clawside/bench/make_data.py`; data `/home/clawside/bench-data` (do not delete until told).
