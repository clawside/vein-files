#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/common.sh"

prepare_report test
cd "$ROOT"

log "==> Vein Files tests"
log "repo: $ROOT"
log "pins: Blood $BLOOD_VERSION, Blood source $BLOOD_REV"

require_cmd python3
check_pinned_blood

prepare_blood_workspace
log "==> Blood tests (blood test -k 'vein ')"
BLOOD_JOBS="${BLOOD_JOBS:-2}" blood test -k 'vein '
log "ok: Blood tests"

cd "$ROOT"
log "==> Python helper tests (test_actions.py)"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_actions.py
log "ok: Python helper tests"

log "==> test OK"
log "report: ${REPORT#"$ROOT"/}"
