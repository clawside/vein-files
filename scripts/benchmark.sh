#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/common.sh"

usage() {
    cat <<'EOF'
Usage: scripts/benchmark.sh [wrapper options] [bench.py options]

Runs the vendored Vein Files vs Thunar benchmark harness and writes timestamped
JSON/Markdown results under bench-results/. Per-run logs and screenshots go to
bench-results/logs/<run>/ (gitignored).

Wrapper options:
  --vein-bin PATH    Vein Files binary (default: $VEIN_BENCH_VEIN_BIN or <repo>/vein-files)
  --data-root DIR    Benchmark data root (default: $VEIN_BENCH_DATA_ROOT or ~/bench-data)
  --label LABEL      Result label (default: $VEIN_BENCH_LABEL or local)
  --prepare-data     Generate missing benchmark data with tools/bench/make_data.py
  --dry-run          Validate prerequisites and print the command only
  -h, --help         Show this help

--output, --markdown, --log-dir and --bench-dir are managed by this script.

Other arguments are passed through to tools/bench/bench.py, e.g.:
  --apps vein,thunar --cases txt-100,txt-1000 --samples-small 5 --samples-large 3
  --tab-cycles 10 --skip-startup --skip-tabs --resume

Prerequisites: Fedora 44 Hyprland desktop session with a 1920x1080 monitor,
hyprctl, thunar, pgrep and python3; tab cycles also need grim, wtype, Pillow and
writable /dev/uinput. Close any running vein-files/Thunar instances first.
Benchmark data is NOT stored in the repo; generate it with:
  python3 tools/bench/make_data.py --root "$HOME/bench-data"
See tools/bench/README.md for details and calibration constraints.
EOF
}

vein_bin="${VEIN_BENCH_VEIN_BIN:-$ROOT/vein-files}"
data_root="${VEIN_BENCH_DATA_ROOT:-$HOME/bench-data}"
label="${VEIN_BENCH_LABEL:-local}"
prepare_data=0
dry_run=0
extra=()

while (($#)); do
    case "$1" in
        --vein-bin)
            [[ $# -ge 2 ]] || die "--vein-bin requires a value"
            vein_bin=$2
            shift 2
            ;;
        --vein-bin=*) vein_bin=${1#*=}; shift ;;
        --data-root)
            [[ $# -ge 2 ]] || die "--data-root requires a value"
            data_root=$2
            shift 2
            ;;
        --data-root=*) data_root=${1#*=}; shift ;;
        --label)
            [[ $# -ge 2 ]] || die "--label requires a value"
            label=$2
            shift 2
            ;;
        --label=*) label=${1#*=}; shift ;;
        --prepare-data) prepare_data=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        --output|--output=*|--markdown|--markdown=*|--log-dir|--log-dir=*|--bench-dir|--bench-dir=*)
            die "--output/--markdown/--log-dir/--bench-dir are managed by scripts/benchmark.sh"
            ;;
        -h|--help) usage; exit 0 ;;
        *) extra+=("$1"); shift ;;
    esac
done

[[ -n "$label" ]] || die "label must not be empty"
label_safe=${label//[^A-Za-z0-9._-]/_}
stamp=$(date -u +%Y%m%dT%H%M%SZ)
results_dir="$ROOT/bench-results"
out_base="bench-$stamp-$label_safe"
out_json="$results_dir/$out_base.json"
out_md="$results_dir/$out_base.md"
run_logs="$results_dir/logs/$out_base"

[[ ! -e "$out_json" && ! -e "$out_md" ]] || die "refusing to overwrite existing results: $out_json / $out_md"
mkdir -p "$run_logs" "$results_dir"
exec > >(tee "$run_logs/benchmark.log") 2>&1
set_error_trap
cd "$ROOT"

log "==> Vein Files benchmark"
log "repo: $ROOT"

require_cmd python3
require_cmd hyprctl
require_cmd pgrep
require_cmd thunar
[[ -f "$ROOT/tools/bench/bench.py" ]] || die "missing harness: tools/bench/bench.py"
[[ -f "$ROOT/tools/bench/bench_input.py" ]] || die "missing harness helper: tools/bench/bench_input.py"
[[ -x "$vein_bin" ]] || die "Vein Files binary not found or not executable: $vein_bin"

if (( prepare_data )); then
    log "==> Preparing benchmark data under $data_root"
    python3 "$ROOT/tools/bench/make_data.py" --root "$data_root"
fi
[[ -d "$data_root" ]] || die "data root not found: $data_root (run: python3 tools/bench/make_data.py --root \"$data_root\")"

skip_tabs=0
for arg in ${extra[@]+"${extra[@]}"}; do
    if [[ "$arg" == "--skip-tabs" ]]; then
        skip_tabs=1
    fi
done
if (( ! skip_tabs )); then
    require_cmd grim
    require_cmd wtype
    [[ -w /dev/uinput ]] || die "/dev/uinput is not writable by $(id -un); tab cycles require uinput access"
    python3 -c 'import PIL' >/dev/null 2>&1 || die "Python Pillow (PIL) is required for tab-cycle screenshots"
fi

cmd=(
    python3 "$ROOT/tools/bench/bench.py"
    --vein-bin "$vein_bin"
    --data-root "$data_root"
    --bench-dir "$ROOT/tools/bench"
    --log-dir "$run_logs"
    --label "$label"
    --output "$out_json"
    --markdown "$out_md"
    ${extra[@]+"${extra[@]}"}
)

log "vein binary: $vein_bin"
log "data root: $data_root"
log "json output: ${out_json#"$ROOT"/}"
log "md output: ${out_md#"$ROOT"/}"
log "run logs: ${run_logs#"$ROOT"/}"
log "command: ${cmd[*]}"

if (( dry_run )); then
    log "==> dry-run OK (benchmark not started)"
    exit 0
fi

"${cmd[@]}"

[[ -s "$out_json" && -s "$out_md" ]] || die "benchmark finished without producing JSON/Markdown outputs"
python3 - "$out_json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as fh:
    data = json.load(fh)
meta = data.get("meta") or {}
if not meta.get("label") or not meta.get("finished_at"):
    raise SystemExit("benchmark JSON missing expected metadata")
print(
    "validation ok: label={} startup={} tabs={} invalid={}".format(
        meta.get("label"),
        len(data.get("startup", [])),
        len(data.get("tabs", [])),
        len(data.get("invalid_attempts", [])),
    )
)
PY

log "==> benchmark OK"
log "JSON: ${out_json#"$ROOT"/}"
log "MD: ${out_md#"$ROOT"/}"
log "logs: ${run_logs#"$ROOT"/}"
