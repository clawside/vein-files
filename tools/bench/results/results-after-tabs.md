# Vein Files vs Thunar benchmark — after-vein-tabs

- Started: `2026-12-27T12:09:26-0400`  |  Finished: `2026-12-27T12:09:48-0400`
- Hardened host: `fedora` — kernel `7.3.11-200.fc44.x86_64`
- CPU: 12th Gen Intel(R) Core(TM) i7-12700H  |  MemTotal:       16052396 kB
- Hyprland: Hyprland 0.57.2 built from branch v0.57.2 at commit 11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947 clean (VERSION: bump to 0.57.2).  |  monitor: {'width': 1920, 'height': 1080, 'scale': 1}  |  workspace: `5`
- Vein Files binary: `/home/clawside/bench-bin-after/vein-files`
- Vein SHA-256: `421e247990c46f47b5e8d21de2701f492db20d0ee1fabae0071fe07cc51ed4cd`
- Thunar: `thunar 4.20.9 (Xfce 4.20)`
- Data root: `/home/clawside/bench-data` (kept for after-benchmark)
- Raw JSON: `/home/clawside/bench/results-after-tabs.json` | Markdown: `/home/clawside/bench/results-after-tabs.md`
- Loadavg start/end: `[2.83, 5.1, 4.29]` / `[3.09, 5.02, 4.29]`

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
| vein | txt-1000 | 10/10 | 152.6 [140.9–185.8] | 667.5 [650.3–684.7] | 201.1 [149.1–230.8] | 687.4 [634.9–719.2] | 87.41 → 87.55 | 21.56 |  |

### Repeated tab open/close — raw cycles

| App | Cycle | Open change (ms) | Open settle (ms) | Close change (ms) | Close settle (ms) | RSS open (MiB) | RSS close (MiB) | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| vein | 1 | 185.8 | 684.7 | 208.6 | 695.3 | 87.5 | 87.5 | ok |
| vein | 2 | 151.6 | 669.3 | 158.1 | 643.7 | 87.5 | 87.5 | ok |
| vein | 3 | 149.8 | 661.0 | 156.6 | 643.7 | 87.5 | 87.5 | ok |
| vein | 4 | 156.2 | 671.8 | 205.0 | 692.4 | 87.5 | 87.5 | ok |
| vein | 5 | 146.6 | 657.9 | 206.8 | 693.5 | 87.5 | 87.5 | ok |
| vein | 6 | 160.6 | 682.1 | 230.8 | 719.2 | 87.5 | 87.5 | ok |
| vein | 7 | 148.1 | 656.0 | 202.8 | 688.9 | 87.5 | 87.5 | ok |
| vein | 8 | 140.9 | 650.3 | 149.1 | 634.9 | 87.5 | 87.5 | ok |
| vein | 9 | 155.9 | 669.3 | 199.3 | 685.9 | 87.6 | 87.6 | ok |
| vein | 10 | 153.6 | 665.7 | 181.1 | 668.1 | 87.6 | 87.6 | ok |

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
