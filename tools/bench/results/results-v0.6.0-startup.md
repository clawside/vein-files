# Vein Files vs Thunar benchmark — v0.6.0-startup

- Started: `2026-12-27T13:08:40-0400`  |  Finished: `2026-12-27T13:12:10-0400`
- Hardened host: `fedora` — kernel `7.3.11-200.fc44.x86_64`
- CPU: 12th Gen Intel(R) Core(TM) i7-12700H  |  MemTotal:       16052396 kB
- Hyprland: Hyprland 0.57.2 built from branch v0.57.2 at commit 11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947 clean (VERSION: bump to 0.57.2).  |  monitor: {'width': 1920, 'height': 1080, 'scale': 1}  |  workspace: `5`
- Vein Files binary: `/home/clawside/Projects/vein-files/vein-files`
- Vein SHA-256: `f6c7a645838666fcf1d9305ff583f24f176273bce60b6dda61bb9443842bf8e2`
- Thunar: `thunar 4.20.9 (Xfce 4.20)`
- Data root: `/home/clawside/bench-data` (kept for after-benchmark)
- Raw JSON: `/home/clawside/Projects/vein-files/bench-results/bench-20261227T170839Z-v0.6.0-startup.json` | Markdown: `/home/clawside/Projects/vein-files/bench-results/bench-20261227T170839Z-v0.6.0-startup.md`
- Loadavg start/end: `[2.05, 2.68, 3.81]` / `[1.64, 2.08, 3.33]`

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
| vein | txt-100 | cold | 3/3 | 0.127 [0.126–0.131] | 1.191 [1.190–1.192] | 87.86 | 0.0 | 87.86 |
| vein | txt-100 | warm | 3/3 | 0.125 [0.099–0.131] | 1.186 [1.163–1.195] | 88.04 | 0.0 | 88.04 |
| vein | txt-1000 | cold | 3/3 | 0.128 [0.100–0.129] | 1.191 [1.161–1.191] | 88.7 | 0.0 | 88.7 |
| vein | txt-1000 | warm | 3/3 | 0.128 [0.123–0.132] | 1.190 [1.187–1.196] | 88.7 | 0.0 | 88.7 |
| vein | txt-10000 | cold | 3/3 | 0.128 [0.125–0.131] | 1.190 [1.187–1.196] | 88.93 | 0.0 | 88.93 |
| vein | txt-10000 | warm | 3/3 | 0.128 [0.097–0.130] | 1.190 [1.189–1.212] | 88.85 | 0.0 | 88.85 |
| vein | txt-50000 | cold | 3/3 | 0.124 [0.097–0.129] | 1.294 [1.286–1.311] | 90.63 | 0.0 | 90.63 |
| vein | txt-50000 | warm | 3/3 | 0.127 [0.125–0.130] | 1.438 [1.292–1.444] | 90.52 | 0.0 | 90.52 |
| vein | images | cold | 3/3 | 0.127 [0.127–0.127] | 1.790 [1.741–1.839] | 91.98 | 0.0 | 91.98 |
| vein | images | warm | 3/3 | 0.126 [0.096–0.128] | 1.339 [1.309–1.438] | 91.28 | 0.0 | 91.28 |

## Startup and idle — raw samples

| App | Case | Mode | # | Map (s) | Settle (s) | RSS @settle (MiB) | Idle CPU (%) | RSS @idle (MiB) | Status | Focus ok | Load1 start |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| vein | txt-100 | cold | 1 | 0.131 | 1.192 | 87.9 | 0.00 | 87.9 | ok | yes | 2.05 |
| vein | txt-100 | cold | 2 | 0.127 | 1.191 | 88.0 | 0.00 | 88.0 | ok | yes | 1.54 |
| vein | txt-100 | cold | 3 | 0.126 | 1.190 | 87.7 | 0.00 | 87.7 | ok | yes | 1.21 |
| vein | txt-100 | warm | 1 | 0.131 | 1.195 | 88.0 | 0.00 | 88.0 | ok | yes | 2.13 |
| vein | txt-100 | warm | 2 | 0.125 | 1.186 | 88.1 | 0.00 | 88.1 | ok | yes | 1.50 |
| vein | txt-100 | warm | 3 | 0.099 | 1.163 | 88.0 | 0.00 | 88.0 | ok | yes | 1.35 |
| vein | txt-1000 | cold | 1 | 0.129 | 1.191 | 88.7 | 0.00 | 88.7 | ok | yes | 1.87 |
| vein | txt-1000 | cold | 2 | 0.100 | 1.161 | 88.3 | 0.20 | 88.3 | ok | yes | 1.49 |
| vein | txt-1000 | cold | 3 | 0.128 | 1.191 | 88.7 | 0.00 | 88.7 | ok | yes | 1.52 |
| vein | txt-1000 | warm | 1 | 0.128 | 1.190 | 88.8 | 0.00 | 88.8 | ok | yes | 1.80 |
| vein | txt-1000 | warm | 2 | 0.123 | 1.187 | 88.7 | 0.00 | 88.7 | ok | yes | 1.45 |
| vein | txt-1000 | warm | 3 | 0.132 | 1.196 | 88.5 | 0.20 | 88.5 | ok | yes | 1.64 |
| vein | txt-10000 | cold | 1 | 0.128 | 1.190 | 88.9 | 0.00 | 88.9 | ok | yes | 1.60 |
| vein | txt-10000 | cold | 2 | 0.131 | 1.196 | 89.3 | 0.20 | 89.3 | ok | yes | 1.45 |
| vein | txt-10000 | cold | 3 | 0.125 | 1.187 | 88.9 | 0.00 | 88.9 | ok | yes | 1.62 |
| vein | txt-10000 | warm | 1 | 0.097 | 1.212 | 89.1 | 0.00 | 89.1 | ok | yes | 1.48 |
| vein | txt-10000 | warm | 2 | 0.128 | 1.189 | 88.6 | 0.00 | 88.6 | ok | yes | 1.57 |
| vein | txt-10000 | warm | 3 | 0.130 | 1.190 | 88.8 | 0.00 | 88.8 | ok | yes | 1.57 |
| vein | txt-50000 | cold | 1 | 0.097 | 1.311 | 90.6 | 0.00 | 90.6 | ok | yes | 1.36 |
| vein | txt-50000 | cold | 2 | 0.129 | 1.294 | 90.6 | 0.00 | 90.6 | ok | yes | 1.53 |
| vein | txt-50000 | cold | 3 | 0.124 | 1.286 | 91.3 | 0.20 | 91.3 | ok | yes | 1.61 |
| vein | txt-50000 | warm | 1 | 0.127 | 1.444 | 90.4 | 0.00 | 90.4 | ok | yes | 1.30 |
| vein | txt-50000 | warm | 2 | 0.130 | 1.292 | 90.5 | 0.00 | 90.5 | ok | yes | 1.59 |
| vein | txt-50000 | warm | 3 | 0.125 | 1.438 | 91.4 | 0.20 | 91.4 | ok | yes | 1.91 |
| vein | images | cold | 1 | 0.127 | 1.790 | 92.0 | 0.20 | 92.0 | ok | yes | 1.19 |
| vein | images | cold | 2 | 0.127 | 1.741 | 91.8 | 0.00 | 91.8 | ok | yes | 1.47 |
| vein | images | cold | 3 | 0.127 | 1.839 | 92.4 | 0.00 | 92.4 | ok | yes | 1.84 |
| vein | images | warm | 1 | 0.128 | 1.339 | 91.2 | 0.00 | 91.2 | ok | yes | 1.33 |
| vein | images | warm | 2 | 0.126 | 1.438 | 91.3 | 0.00 | 91.3 | ok | yes | 1.31 |
| vein | images | warm | 3 | 0.096 | 1.309 | 91.3 | 0.00 | 91.3 | ok | yes | 1.78 |

## Repeated tab open/close — summary

| App | Folder | Cycles ok/total | Open state-change median (ms) | Open settle median (ms) | Close state-change median (ms) | Close settle median (ms) | RSS start→end (MiB) | Total wall (s) | Notes |
|---|---|---:|---:|---:|---:|---:|---|---:|---|

### Repeated tab open/close — raw cycles

| App | Cycle | Open change (ms) | Open settle (ms) | Close change (ms) | Close settle (ms) | RSS open (MiB) | RSS close (MiB) | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---|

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
