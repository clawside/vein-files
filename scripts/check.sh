#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/common.sh"

prepare_report check
cd "$ROOT"

log "==> Vein Files check"
log "repo: $ROOT"
log "pins: Blood $BLOOD_VERSION, Blood source $BLOOD_REV"

require_cmd python3
require_cmd bash
check_pinned_blood

log "==> Python syntax/compile checks"
mapfile -t py_files < <(
    find "$ROOT" \
        \( -path "$ROOT/.git" -o -path "$ROOT/dist" -o -path "$ROOT/packaging/work" \
           -o -path "$ROOT/reports" -o -path "$ROOT/bench-results" -o -name '__pycache__' \) -prune \
        -o -type f -name '*.py' -print | sort
)
(( ${#py_files[@]} > 0 )) || die "no Python files found to compile"
PY_ROOT="$ROOT" python3 - "${py_files[@]}" <<'PY'
import os
import sys

root = os.environ["PY_ROOT"]
bad = 0
for path in sys.argv[1:]:
    rel = os.path.relpath(path, root)
    try:
        with open(path, "rb") as fh:
            compile(fh.read(), path, "exec")
    except Exception as exc:
        bad += 1
        print(f"FAIL python compile: {rel}: {exc}", file=sys.stderr)
    else:
        print(f"ok python compile: {rel}")
if bad:
    sys.exit(1)
print(f"ok: {len(sys.argv) - 1} Python files compiled")
PY

log "==> Shell syntax checks (bash -n)"
mapfile -t sh_files < <(
    find "$ROOT" \
        \( -path "$ROOT/.git" -o -path "$ROOT/dist" -o -path "$ROOT/packaging/work" \
           -o -path "$ROOT/reports" -o -path "$ROOT/bench-results" \) -prune \
        -o -type f -name '*.sh' -print | sort
)
(( ${#sh_files[@]} > 0 )) || die "no shell scripts found"
for f in "${sh_files[@]}"; do
    bash -n "$f"
    log "ok bash -n: ${f#"$ROOT"/}"
done

log "==> Blood check (vein package copied into pinned Blood workspace)"
prepare_blood_workspace
BLOOD_JOBS="${BLOOD_JOBS:-2}" blood check vein.main

log "==> check OK"
log "report: ${REPORT#"$ROOT"/}"
