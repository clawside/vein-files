# Vein Files vs Thunar benchmark — baseline-tabs

- Started: `2026-12-27T11:52:55-0400`  |  Finished: `2026-12-27T11:53:44-0400`
- Hardened host: `fedora` — kernel `7.3.11-200.fc44.x86_64`
- CPU: 12th Gen Intel(R) Core(TM) i7-12700H  |  MemTotal:       16052396 kB
- Hyprland: Hyprland 0.57.2 built from branch v0.57.2 at commit 11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947 clean (VERSION: bump to 0.57.2).  |  monitor: {'width': 1920, 'height': 1080, 'scale': 1}  |  workspace: `5`
- Vein Files binary: `/home/clawside/bench-bin-before/vein-files`
- Vein SHA-256: `f7dd84adf9012adccc7a531e0bfdb431ac08f160b0ba0466a79fef05cb34de1b`
- Thunar: `thunar 4.20.9 (Xfce 4.20)`
- Data root: `/home/clawside/bench-data` (kept for after-benchmark)
- Raw JSON: `/home/clawside/bench/results-baseline-tabs.json` | Markdown: `/home/clawside/bench/results-baseline-tabs.md`
- Loadavg start/end: `[2.65, 2.5, 2.83]` / `[1.86, 2.31, 2.75]`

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
| vein | txt-1000 | 10/10 | 144.4 [134.9–176.0] | 644.0 [631.9–675.6] | 189.6 [180.1–197.5] | 675.0 [665.3–684.5] | 166.8 → 167.04 | 26.73 |  |
| thunar | txt-1000 | 10/10 | 151.2 [141.4–156.4] | 658.2 [616.6–682.2] | 161.4 [139.9–164.1] | 651.0 [630.1–654.1] | 55.65 → 55.85 | 21.32 |  |

### Repeated tab open/close — raw cycles

| App | Cycle | Open change (ms) | Open settle (ms) | Close change (ms) | Close settle (ms) | RSS open (MiB) | RSS close (MiB) | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| vein | 1 | 176.0 | 674.5 | 189.1 | 673.0 | 166.9 | 166.9 | ok |
| vein | 2 | 143.7 | 639.4 | 186.9 | 672.5 | 166.9 | 166.9 | ok |
| vein | 3 | 152.2 | 661.7 | 197.0 | 681.8 | 167.0 | 167.0 | ok |
| vein | 4 | 145.1 | 646.4 | 180.1 | 665.5 | 167.0 | 167.0 | ok |
| vein | 5 | 153.4 | 665.6 | 194.3 | 679.3 | 167.0 | 167.0 | ok |
| vein | 6 | 144.1 | 641.1 | 190.0 | 675.3 | 167.0 | 167.0 | ok |
| vein | 7 | 139.2 | 675.6 | 189.1 | 674.6 | 167.0 | 167.0 | ok |
| vein | 8 | 134.9 | 631.9 | 197.5 | 684.5 | 167.0 | 167.0 | ok |
| vein | 9 | 142.1 | 640.5 | 190.9 | 676.4 | 167.0 | 167.0 | ok |
| vein | 10 | 144.7 | 641.7 | 181.3 | 665.3 | 167.0 | 167.0 | ok |
| thunar | 1 | 148.4 | 616.6 | 163.5 | 654.1 | 56.0 | 56.0 | ok |
| thunar | 2 | 146.9 | 655.6 | 162.6 | 651.1 | 56.0 | 56.0 | ok |
| thunar | 3 | 151.0 | 654.7 | 158.5 | 648.5 | 56.0 | 56.0 | ok |
| thunar | 4 | 151.6 | 682.2 | 164.1 | 653.0 | 56.0 | 56.1 | ok |
| thunar | 5 | 155.3 | 661.5 | 163.3 | 653.8 | 56.1 | 56.1 | ok |
| thunar | 6 | 154.5 | 656.2 | 139.9 | 630.1 | 56.1 | 56.1 | ok |
| thunar | 7 | 151.1 | 671.4 | 157.9 | 648.4 | 56.1 | 56.1 | ok |
| thunar | 8 | 151.4 | 662.9 | 155.9 | 645.3 | 56.1 | 56.1 | ok |
| thunar | 9 | 156.4 | 660.3 | 161.9 | 652.0 | 56.1 | 56.1 | ok |
| thunar | 10 | 141.4 | 647.2 | 160.8 | 651.0 | 55.8 | 55.8 | ok |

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
