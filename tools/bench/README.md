# Vendored benchmark harness and real results

These files are copied from the laptop benchmark workspace (`~/bench`) so the
Vein Files repository is self-contained and does not depend on GitHub Actions or
machine-local scripts. No benchmark data directories, temporary binaries, or
large logs are vendored.

## Contents

- `bench.py` — reproducible startup, idle, and tab-cycle benchmark harness for
  Vein Files vs Thunar.
- `bench_input.py` — uinput/wtype helpers used by the tab-cycle benchmark.
- `make_data.py` — deterministic benchmark data generator.
- `probe_launch.py` — diagnostic single-app launch probe.
- `results/` — selected real result JSON/Markdown pairs from the laptop run.

## Prerequisites

The harness was calibrated on the Fedora 44 Hyprland laptop
(`clawside@192.168.0.200`), as user `clawside`, with:

- a 1920x1080 monitor/scale 1 and Hyprland workspace 5 available;
- `hyprctl`, `pgrep`, `thunar` (for the Thunar comparison);
- for tab-cycle measurements: `grim`, `wtype`, Python Pillow (`PIL`), and a
  writable `/dev/uinput` (ACL granted to the desktop user; no root needed);
- `python3`;
- the desktop session environment. Over SSH, export `XDG_RUNTIME_DIR`,
  `WAYLAND_DISPLAY`, and `HYPRLAND_INSTANCE_SIGNATURE` (or let the harness
  discover the Hyprland signature under `$XDG_RUNTIME_DIR/hypr`);
- no other `vein-files` or `thunar` process running, and no leftover
  `vein_actions.py` helper.

The benchmark deliberately uses workspace 5 and a 1920x1080 geometry. Window
coordinates in `bench.py` (`WINDOW_AT`, `VEIN_PLUS_XY`, tab regions, etc.) are
specific to that layout; re-calibrate them before using a different monitor
size or layout.

## Data root

Benchmark data is generated locally and is intentionally not stored in the
repository. The default data root is `$VEIN_BENCH_DATA_ROOT` or
`~/bench-data` (on the laptop: `/home/clawside/bench-data`), containing:

- `txt-100`, `txt-1000`, `txt-10000`, `txt-50000` (plain `.txt` files);
- `images` (800 PNG/JPEG files);
- `smoke` (5 files).

Generate it once with:

```bash
python3 tools/bench/make_data.py --root ~/bench-data
```

Existing directories with the expected file counts are skipped; pass `--force`
to regenerate them. The images case needs Pillow at generation time.

## Path configuration

`bench.py` no longer requires hardcoded `/home/clawside` paths. Defaults come
from environment variables, with fallbacks that preserve the old laptop layout:

| Environment variable | Default | Purpose |
|---|---|---|
| `XDG_RUNTIME_DIR` | `/run/user/1000` | Wayland/Hyprland runtime dir |
| `WAYLAND_DISPLAY` | `wayland-1` | Wayland socket name |
| `HYPRLAND_INSTANCE_SIGNATURE` | discovered in `$XDG_RUNTIME_DIR/hypr` | Hyprland IPC signature |
| `VEIN_BENCH_VEIN_BIN` | legacy `~/bench-bin-before/vein-files` if present, else `<repo>/vein-files` | binary under test |
| `VEIN_BENCH_DATA_ROOT` | `~/bench-data` | generated data root |
| `VEIN_BENCH_DIR` | `~/bench` | harness work/log root |
| `VEIN_BENCH_OUTPUT` | `<bench-dir>/results-baseline.json` | JSON output |
| `VEIN_BENCH_MARKDOWN` | `<bench-dir>/results-baseline.md` | Markdown output |
| `VEIN_BENCH_LOG_DIR` | `~/bench/logs` | `probe_launch.py` log dir |

All of these can also be overridden with CLI flags on the individual scripts.
`bench.py` creates parent directories for its JSON/Markdown outputs.

## Running

Prefer the repository wrapper:

```bash
scripts/benchmark.sh --vein-bin ./vein-files --label local
scripts/benchmark.sh --dry-run --skip-tabs
scripts/benchmark.sh --cases txt-100,txt-1000 --samples-small 1 --samples-large 1 --skip-tabs
```

`scripts/benchmark.sh` runs Vein Files against Thunar by default, writes
timestamped `bench-results/bench-<utc>-<label>.json` and `.md` files, and keeps
per-run logs/screenshots in `bench-results/logs/` (gitignored). It never writes
to the committed `tools/bench/results/` files.

Direct harness invocation is also supported:

```bash
python3 tools/bench/bench.py \
  --vein-bin ./vein-files \
  --data-root ~/bench-data \
  --label after \
  --output /tmp/bench-after.json \
  --markdown /tmp/bench-after.md
```

Use `python3 tools/bench/bench.py --help` for all harness flags (`--apps`,
`--cases`, `--samples-small`, `--samples-large`, `--tab-cycles`, `--skip-startup`,
`--skip-tabs`, `--resume`, `--hypr-sig`, etc.).

## Committed result files

`results/` contains selected real JSON/Markdown pairs from the laptop
(`results-baseline*`, `results-after-*`, `results-smoke-after`,
`results-baseline-thunar-50k`). The duplicate `results-baseline-orig.*` pair was
omitted because it is byte-identical to `results-baseline.*`. Any paths recorded
inside those files are historical metadata from the laptop run.
