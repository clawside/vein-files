# Vein Files vs Thunar benchmark — after-vein-perf-final

- Started: `2026-12-27T12:05:51-0400`  |  Finished: `2026-12-27T12:09:19-0400`
- Hardened host: `fedora` — kernel `7.3.11-200.fc44.x86_64`
- CPU: 12th Gen Intel(R) Core(TM) i7-12700H  |  MemTotal:       16052396 kB
- Hyprland: Hyprland 0.57.2 built from branch v0.57.2 at commit 11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947 clean (VERSION: bump to 0.57.2).  |  monitor: {'width': 1920, 'height': 1080, 'scale': 1}  |  workspace: `5`
- Vein Files binary: `/home/clawside/bench-bin-after/vein-files`
- Vein SHA-256: `421e247990c46f47b5e8d21de2701f492db20d0ee1fabae0071fe07cc51ed4cd`
- Thunar: `thunar 4.20.9 (Xfce 4.20)`
- Data root: `/home/clawside/bench-data` (kept for after-benchmark)
- Raw JSON: `/home/clawside/bench/results-after-startup.json` | Markdown: `/home/clawside/bench/results-after-startup.md`
- Loadavg start/end: `[14.8, 8.71, 4.99]` / `[1.33, 4.85, 4.21]`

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
| vein | txt-100 | cold | 3/3 | 0.126 [0.125–0.199] | 1.142 [1.140–1.211] | 86.63 | 0.0 | 86.63 |
| vein | txt-100 | warm | 3/3 | 0.127 [0.124–0.130] | 1.141 [1.138–1.143] | 86.65 | 0.0 | 86.65 |
| vein | txt-1000 | cold | 3/3 | 0.129 [0.126–0.131] | 1.144 [1.141–1.190] | 87.27 | 0.0 | 87.27 |
| vein | txt-1000 | warm | 3/3 | 0.129 [0.127–0.129] | 1.143 [1.140–1.145] | 87.2 | 0.0 | 87.2 |
| vein | txt-10000 | cold | 3/3 | 0.099 [0.098–0.127] | 1.165 [1.161–1.192] | 87.77 | 0.0 | 87.77 |
| vein | txt-10000 | warm | 3/3 | 0.129 [0.126–0.129] | 1.143 [1.142–1.190] | 87.74 | 0.0 | 87.74 |
| vein | txt-50000 | cold | 3/3 | 0.125 [0.099–0.128] | 1.190 [1.188–1.213] | 89.05 | 0.0 | 89.05 |
| vein | txt-50000 | warm | 3/3 | 0.100 [0.095–0.131] | 1.195 [1.161–1.207] | 89.08 | 0.0 | 89.08 |
| vein | images | cold | 3/3 | 0.129 [0.127–0.130] | 1.442 [1.342–1.444] | 91.34 | 0.0 | 91.34 |
| vein | images | warm | 3/3 | 0.126 [0.125–0.128] | 1.444 [1.442–1.446] | 91.18 | 0.2 | 91.18 |

## Startup and idle — raw samples

| App | Case | Mode | # | Map (s) | Settle (s) | RSS @settle (MiB) | Idle CPU (%) | RSS @idle (MiB) | Status | Focus ok | Load1 start |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| vein | txt-100 | cold | 1 | 0.199 | 1.211 | 87.0 | 0.00 | 87.0 | ok | yes | 14.73 |
| vein | txt-100 | cold | 2 | 0.125 | 1.140 | 86.6 | 0.00 | 86.6 | ok | yes | 5.75 |
| vein | txt-100 | cold | 3 | 0.126 | 1.142 | 86.6 | 0.00 | 86.6 | ok | yes | 2.29 |
| vein | txt-100 | warm | 1 | 0.130 | 1.143 | 87.2 | 0.00 | 87.2 | ok | yes | 13.63 |
| vein | txt-100 | warm | 2 | 0.127 | 1.141 | 86.4 | 0.20 | 86.4 | ok | yes | 4.94 |
| vein | txt-100 | warm | 3 | 0.124 | 1.138 | 86.7 | 0.00 | 86.7 | ok | yes | 2.16 |
| vein | txt-1000 | cold | 1 | 0.126 | 1.190 | 87.4 | 0.40 | 87.4 | ok | yes | 12.54 |
| vein | txt-1000 | cold | 2 | 0.129 | 1.141 | 87.2 | 0.00 | 87.2 | ok | yes | 4.71 |
| vein | txt-1000 | cold | 3 | 0.131 | 1.144 | 87.3 | 0.00 | 87.3 | ok | yes | 1.99 |
| vein | txt-1000 | warm | 1 | 0.127 | 1.140 | 87.2 | 0.20 | 87.2 | ok | yes | 10.77 |
| vein | txt-1000 | warm | 2 | 0.129 | 1.143 | 87.2 | 0.00 | 87.2 | ok | yes | 4.33 |
| vein | txt-1000 | warm | 3 | 0.129 | 1.145 | 87.3 | 0.00 | 87.3 | ok | yes | 1.83 |
| vein | txt-10000 | cold | 1 | 0.098 | 1.161 | 87.8 | 0.00 | 87.8 | ok | yes | 9.91 |
| vein | txt-10000 | cold | 2 | 0.099 | 1.165 | 87.6 | 0.00 | 87.6 | ok | yes | 3.81 |
| vein | txt-10000 | cold | 3 | 0.127 | 1.192 | 87.8 | 0.00 | 87.8 | ok | yes | 1.63 |
| vein | txt-10000 | warm | 1 | 0.126 | 1.190 | 87.7 | 0.00 | 87.7 | ok | yes | 9.19 |
| vein | txt-10000 | warm | 2 | 0.129 | 1.142 | 87.7 | 0.00 | 87.7 | ok | yes | 3.58 |
| vein | txt-10000 | warm | 3 | 0.129 | 1.143 | 87.8 | 0.20 | 87.8 | ok | yes | 1.50 |
| vein | txt-50000 | cold | 1 | 0.099 | 1.213 | 89.0 | 0.00 | 89.0 | ok | yes | 8.09 |
| vein | txt-50000 | cold | 2 | 0.128 | 1.190 | 89.0 | 0.00 | 89.0 | ok | yes | 3.19 |
| vein | txt-50000 | cold | 3 | 0.125 | 1.188 | 89.2 | 0.00 | 89.2 | ok | yes | 1.38 |
| vein | txt-50000 | warm | 1 | 0.100 | 1.161 | 89.1 | 0.00 | 89.1 | ok | yes | 7.52 |
| vein | txt-50000 | warm | 2 | 0.131 | 1.195 | 89.0 | 0.00 | 89.0 | ok | yes | 3.01 |
| vein | txt-50000 | warm | 3 | 0.095 | 1.207 | 89.2 | 0.00 | 89.2 | ok | yes | 1.24 |
| vein | images | cold | 1 | 0.130 | 1.444 | 91.6 | 0.00 | 91.6 | ok | yes | 6.52 |
| vein | images | cold | 2 | 0.127 | 1.442 | 91.2 | 0.00 | 91.2 | ok | yes | 2.77 |
| vein | images | cold | 3 | 0.129 | 1.342 | 91.3 | 0.00 | 91.3 | ok | yes | 1.22 |
| vein | images | warm | 1 | 0.126 | 1.442 | 91.0 | 0.20 | 91.0 | ok | yes | 6.08 |
| vein | images | warm | 2 | 0.128 | 1.446 | 91.2 | 0.00 | 91.2 | ok | yes | 2.49 |
| vein | images | warm | 3 | 0.125 | 1.444 | 91.4 | 0.20 | 91.4 | ok | yes | 1.18 |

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
