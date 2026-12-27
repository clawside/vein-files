# Vein Files vs Thunar benchmark — baseline-before-vein-files-0.5.0-pre-alpha

- Started: `2026-12-27T11:22:31-0400`  |  Finished: `2026-12-27T11:32:11-0400`
- Hardened host: `fedora` — kernel `7.3.11-200.fc44.x86_64`
- CPU: 12th Gen Intel(R) Core(TM) i7-12700H  |  MemTotal:       16052396 kB
- Hyprland: Hyprland 0.57.2 built from branch v0.57.2 at commit 11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947 clean (VERSION: bump to 0.57.2).  |  monitor: {'width': 1920, 'height': 1080, 'scale': 1}  |  workspace: `5`
- Vein Files binary: `/home/clawside/bench-bin-before/vein-files`
- Vein SHA-256: `f7dd84adf9012adccc7a531e0bfdb431ac08f160b0ba0466a79fef05cb34de1b`
- Thunar: `thunar 4.20.9 (Xfce 4.20)`
- Data root: `/home/clawside/bench-data` (kept for after-benchmark)
- Raw JSON: `/home/clawside/bench/results-baseline.json` | Markdown: `/home/clawside/bench/results-baseline.md`
- Loadavg start/end: `[8.11, 6.16, 6.7]` / `[1.13, 1.83, 4.08]`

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
| vein | txt-100 | cold | 3/3 | 4.458 [4.436–4.473] | 5.484 [5.469–5.492] | 152.32 | 0.6 | 152.32 |
| vein | txt-100 | warm | 3/3 | 4.481 [4.456–4.528] | 5.537 [5.517–5.590] | 152.45 | 0.4 | 152.43 |
| vein | txt-1000 | cold | 3/3 | 4.447 [4.446–4.462] | 6.471 [6.468–6.488] | 164.97 | 1.4 | 164.97 |
| vein | txt-1000 | warm | 3/3 | 4.463 [4.435–4.480] | 6.484 [6.467–6.496] | 165.05 | 1.0 | 165.05 |
| vein | txt-10000 | cold | 3/3 | 4.537 [4.534–4.670] | 6.609 [6.605–6.734] | 277.64 | 7.799 | 277.65 |
| vein | txt-10000 | warm | 3/3 | 4.525 [4.525–4.549] | 6.571 [6.547–6.596] | 277.64 | 6.999 | 277.64 |
| vein | txt-50000 | cold | 3/3 | 4.876 [4.782–4.935] | 7.653 [7.457–7.665] | 769.08 | 34.595 | 769.08 |
| vein | txt-50000 | warm | 3/3 | 4.868 [4.813–5.006] | 7.636 [6.934–7.776] | 760.63 | 35.198 | 760.63 |
| vein | images | cold | 2/2 | 4.435 [4.432–4.437] | 7.103 [7.003–7.203] | 163.43 | 37.097 | 165.19 |
| vein | images | warm | 2/2 | 4.450 [4.427–4.472] | 14.462 [13.535–15.389] | 165.65 | 36.298 | 166.25 |
| thunar | txt-100 | cold | 3/3 | 0.251 [0.243–0.324] | 1.312 [1.299–1.384] | 52.72 | 0.0 | 52.72 |
| thunar | txt-100 | warm | 3/3 | 0.279 [0.273–0.281] | 1.291 [1.283–1.344] | 52.66 | 0.0 | 52.66 |
| thunar | txt-1000 | cold | 3/3 | 0.286 [0.247–0.372] | 1.350 [1.308–1.435] | 55.41 | 0.0 | 55.41 |
| thunar | txt-1000 | warm | 3/3 | 0.318 [0.282–0.423] | 1.383 [1.351–1.531] | 55.3 | 0.0 | 55.3 |
| thunar | txt-10000 | cold | 3/3 | 0.283 [0.244–0.312] | 1.808 [1.751–1.972] | 83.55 | 0.0 | 83.55 |
| thunar | txt-10000 | warm | 3/3 | 0.245 [0.240–0.271] | 1.708 [1.656–1.835] | 83.29 | 0.0 | 83.29 |
| thunar | txt-50000 | cold | 3/3 | 0.274 [0.247–0.277] | 3.113 [3.044–3.545] | 208.35 | 0.0 | 208.35 |
| thunar | txt-50000 | warm | 2/2 | 0.244 [0.243–0.245] | 3.112 [3.064–3.160] | 207.66 | 0.0 | 207.66 |
| thunar | images | cold | 2/2 | 0.317 [0.316–0.318] | 1.834 [1.831–1.838] | 59.68 | 0.0 | 59.68 |
| thunar | images | warm | 2/2 | 0.364 [0.317–0.411] | 1.478 [1.431–1.526] | 59.34 | 0.1 | 59.34 |

## Startup and idle — raw samples

| App | Case | Mode | # | Map (s) | Settle (s) | RSS @settle (MiB) | Idle CPU (%) | RSS @idle (MiB) | Status | Focus ok | Load1 start |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| thunar | txt-100 | cold | 1 | 0.243 | 1.299 | 52.7 | 0.00 | 52.7 | ok | yes | 6.86 |
| thunar | txt-100 | cold | 2 | 0.251 | 1.312 | 52.7 | 0.00 | 52.7 | ok | yes | 1.16 |
| thunar | txt-100 | cold | 3 | 0.324 | 1.384 | 52.8 | 0.00 | 52.8 | ok | yes | 0.79 |
| thunar | txt-100 | warm | 1 | 0.273 | 1.283 | 52.7 | 0.20 | 52.7 | ok | yes | 5.50 |
| thunar | txt-100 | warm | 2 | 0.281 | 1.291 | 52.7 | 0.00 | 52.7 | ok | yes | 0.83 |
| thunar | txt-100 | warm | 3 | 0.279 | 1.344 | 52.7 | 0.00 | 52.7 | ok | yes | 1.36 |
| thunar | txt-1000 | cold | 1 | 0.372 | 1.435 | 55.4 | 0.00 | 55.4 | ok | yes | 4.52 |
| thunar | txt-1000 | cold | 2 | 0.286 | 1.350 | 55.4 | 0.00 | 55.4 | ok | yes | 0.80 |
| thunar | txt-1000 | cold | 3 | 0.247 | 1.308 | 55.4 | 0.00 | 55.4 | ok | yes | 1.10 |
| thunar | txt-1000 | warm | 1 | 0.318 | 1.383 | 55.4 | 0.00 | 55.4 | ok | yes | 3.23 |
| thunar | txt-1000 | warm | 2 | 0.282 | 1.351 | 55.3 | 0.00 | 55.3 | ok | yes | 0.70 |
| thunar | txt-1000 | warm | 3 | 0.423 | 1.531 | 55.2 | 0.20 | 55.2 | ok | yes | 1.70 |
| thunar | txt-10000 | cold | 1 | 0.244 | 1.808 | 84.0 | 0.00 | 84.0 | ok | yes | 3.23 |
| thunar | txt-10000 | cold | 2 | 0.283 | 1.751 | 83.3 | 0.00 | 83.3 | ok | yes | 0.78 |
| thunar | txt-10000 | cold | 3 | 0.312 | 1.972 | 83.5 | 0.00 | 83.5 | ok | yes | 1.89 |
| thunar | txt-10000 | warm | 1 | 0.245 | 1.656 | 83.8 | 0.00 | 83.8 | ok | yes | 2.39 |
| thunar | txt-10000 | warm | 2 | 0.271 | 1.835 | 83.3 | 0.00 | 83.3 | ok | yes | 0.63 |
| thunar | txt-10000 | warm | 3 | 0.240 | 1.708 | 83.3 | 0.00 | 83.3 | ok | yes | 1.50 |
| thunar | txt-50000 | cold | 1 | 0.277 | 3.044 | 208.5 | 2.00 | 208.4 | ok | NO | 1.85 |
| thunar | txt-50000 | cold | 2 | 0.247 | 3.113 | 208.3 | 0.00 | 208.3 | ok | yes | 0.72 |
| thunar | txt-50000 | cold | 3 | 0.274 | 3.545 | 206.9 | 0.00 | 206.9 | ok | yes | 1.31 |
| thunar | txt-50000 | warm | 1 | 0.243 | 3.160 | 206.7 | 0.00 | 206.7 | ok | yes | 1.93 |
| thunar | txt-50000 | warm | 2 | 0.245 | 3.064 | 208.6 | 0.00 | 208.6 | ok | yes | 0.80 |
| thunar | images | cold | 1 | 0.318 | 1.838 | 59.6 | 0.00 | 59.6 | ok | yes | 1.63 |
| thunar | images | cold | 2 | 0.316 | 1.831 | 59.8 | 0.00 | 59.8 | ok | yes | 0.95 |
| thunar | images | warm | 1 | 0.317 | 1.431 | 59.3 | 0.20 | 59.3 | ok | yes | 1.34 |
| thunar | images | warm | 2 | 0.411 | 1.526 | 59.4 | 0.00 | 59.4 | ok | yes | 0.84 |
| vein | txt-100 | cold | 1 | 4.473 | 5.484 | 152.3 | 0.60 | 152.3 | ok | yes | 8.11 |
| vein | txt-100 | cold | 2 | 4.458 | 5.469 | 152.6 | 0.40 | 152.6 | ok | yes | 1.28 |
| vein | txt-100 | cold | 3 | 4.436 | 5.492 | 152.2 | 0.80 | 152.2 | ok | yes | 0.94 |
| vein | txt-100 | warm | 1 | 4.528 | 5.590 | 152.4 | 0.40 | 152.4 | ok | yes | 6.87 |
| vein | txt-100 | warm | 2 | 4.456 | 5.517 | 152.4 | 0.80 | 152.4 | ok | yes | 1.07 |
| vein | txt-100 | warm | 3 | 4.481 | 5.537 | 152.5 | 0.20 | 152.4 | ok | yes | 0.90 |
| vein | txt-1000 | cold | 1 | 4.447 | 6.471 | 165.0 | 2.20 | 165.0 | ok | yes | 5.06 |
| vein | txt-1000 | cold | 2 | 4.446 | 6.468 | 164.8 | 1.20 | 164.8 | ok | yes | 0.85 |
| vein | txt-1000 | cold | 3 | 4.462 | 6.488 | 165.0 | 1.40 | 165.0 | ok | yes | 1.41 |
| vein | txt-1000 | warm | 1 | 4.435 | 6.467 | 165.1 | 1.20 | 165.1 | ok | yes | 3.82 |
| vein | txt-1000 | warm | 2 | 4.463 | 6.484 | 165.2 | 1.00 | 165.2 | ok | yes | 0.83 |
| vein | txt-1000 | warm | 3 | 4.480 | 6.496 | 164.8 | 0.80 | 164.8 | ok | yes | 1.09 |
| vein | txt-10000 | cold | 1 | 4.537 | 6.605 | 277.6 | 6.60 | 277.6 | ok | yes | 3.63 |
| vein | txt-10000 | cold | 2 | 4.534 | 6.609 | 277.6 | 8.00 | 277.6 | ok | yes | 0.74 |
| vein | txt-10000 | cold | 3 | 4.670 | 6.734 | 281.6 | 7.80 | 281.6 | ok | yes | 1.65 |
| vein | txt-10000 | warm | 1 | 4.525 | 6.547 | 277.6 | 6.60 | 277.6 | ok | yes | 2.73 |
| vein | txt-10000 | warm | 2 | 4.525 | 6.596 | 277.6 | 7.00 | 277.6 | ok | yes | 0.74 |
| vein | txt-10000 | warm | 3 | 4.549 | 6.571 | 279.3 | 7.00 | 279.3 | ok | yes | 1.73 |
| vein | txt-50000 | cold | 1 | 4.935 | 7.665 | 769.1 | 34.59 | 769.1 | ok | yes | 2.10 |
| vein | txt-50000 | cold | 2 | 4.782 | 7.457 | 770.4 | 33.79 | 770.4 | ok | yes | 0.76 |
| vein | txt-50000 | cold | 3 | 4.876 | 7.653 | 761.5 | 37.99 | 761.5 | ok | yes | 1.38 |
| vein | txt-50000 | warm | 1 | 5.006 | 7.776 | 760.6 | 36.40 | 760.6 | ok | yes | 1.95 |
| vein | txt-50000 | warm | 2 | 4.868 | 7.636 | 760.3 | 33.99 | 760.3 | ok | yes | 0.84 |
| vein | txt-50000 | warm | 3 | 4.813 | 6.934 | 761.1 | 35.20 | 761.1 | ok | yes | 1.11 |
| vein | images | cold | 1 | 4.432 | 7.203 | 163.4 | 37.20 | 165.2 | ok | yes | 1.71 |
| vein | images | cold | 2 | 4.437 | 7.003 | 163.5 | 37.00 | 165.2 | ok | yes | 0.76 |
| vein | images | warm | 1 | 4.472 | 15.389 | 165.7 | 35.80 | 166.3 | ok | yes | 1.58 |
| vein | images | warm | 2 | 4.427 | 13.535 | 165.6 | 36.80 | 166.2 | ok | yes | 0.88 |

### Invalid / retried startup attempts

| App | Case | Mode | # | Status | Error |
|---|---|---|---:|---|---|
| vein | txt-50000 | warm | 1 | invalid_window | window workspace/geometry mismatch: {'class': 'vein-files', 'title': 'Vein Files', 'workspace': '2', 'at': [12, 58], 'size': [936, 1010], 'xwayland': False} |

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
