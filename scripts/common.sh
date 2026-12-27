# shellcheck shell=bash
# Shared helpers for the local (no GitHub Actions) Vein Files scripts.
# Callers must enable `set -euo pipefail` before sourcing this file.

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)

# Pinned toolchain/source revisions (keep in sync with packaging/build-release.sh).
BLOOD_VERSION=0.0.23
BLOOD_REV=f22c305f52ddb871f7e63158f7302ff6ffe356e5
BLOOD_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/vein-files-04"
WGPU_VERSION=29.0.1.1
WGPU_LIB_SHA256=be0d8270dd9d78e1039eeb413ee21be8a89776a752e56d6b0f57eefbbc2d749c
APPIMAGETOOL_SHA256=e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03

log() {
    printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*"
}

die() {
    printf '[%s] ERROR: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
    exit 1
}

require_cmd() {
    local cmd=$1
    command -v "$cmd" >/dev/null 2>&1 || die "required command not found: $cmd"
}

on_error() {
    local rc=$1 line=$2 cmd=$3
    trap - ERR
    printf '[%s] ERROR: exit %s at line %s: %s\n' "$(date -u +%H:%M:%S)" "$rc" "$line" "$cmd" >&2
    exit "$rc"
}

set_error_trap() {
    trap 'on_error $? $LINENO "$BASH_COMMAND"' ERR
}

prepare_report() {
    local kind=$1
    mkdir -p "$ROOT/reports"
    REPORT="$ROOT/reports/${kind}-$(date -u +%Y%m%dT%H%M%SZ).txt"
    exec > >(tee "$REPORT") 2>&1
    set_error_trap
}

check_pinned_blood() {
    export PATH="$HOME/.blood/bin:$PATH"
    require_cmd blood
    local out ver
    out=$(blood --version)
    log "Blood: $out"
    ver=$(awk 'NR==1 {print $2}' <<<"$out")
    [[ "$ver" == "$BLOOD_VERSION" ]] || die "Blood version mismatch: expected $BLOOD_VERSION, got ${ver:-unknown}"
}

prepare_blood_workspace() {
    export PATH="$HOME/.blood/bin:$PATH"
    require_cmd git
    mkdir -p "$BLOOD_CACHE"
    local src="$BLOOD_CACHE/$BLOOD_REV"
    if [[ ! -d "$src" ]]; then
        log "Fetching pinned Blood source $BLOOD_REV"
        local tmp
        tmp=$(mktemp -d "$BLOOD_CACHE/source.XXXXXX")
        if ! git -C "$tmp" init -q \
            || ! git -C "$tmp" fetch --depth 1 https://github.com/anomalyco/blood.git "$BLOOD_REV" \
            || ! git -C "$tmp" checkout -q --detach FETCH_HEAD; then
            rm -rf "$tmp"
            die "could not fetch pinned Blood revision $BLOOD_REV"
        fi
        local got
        got=$(git -C "$tmp" rev-parse HEAD)
        if [[ "$got" != "$BLOOD_REV" ]]; then
            rm -rf "$tmp"
            die "fetched Blood revision $got, expected $BLOOD_REV"
        fi
        mv -T "$tmp" "$src"
    fi

    local head
    head=$(git -C "$src" rev-parse HEAD 2>/dev/null || true)
    [[ "$head" == "$BLOOD_REV" ]] || die "cached Blood source $src is at ${head:-unknown}, expected $BLOOD_REV"

    log "Preparing isolated Blood workspace in $src (repo source is not modified)"
    cd "$src"
    printf 'Workspace { members: ["std", "pkg/**", "apps/vein"] }\n' > workspace.blood
    rm -rf apps/vein
    mkdir -p apps/vein
    cp "$ROOT"/vein/*.blood apps/vein/
    BLOOD_WORKSPACE="$src"
}

verify_sha256() {
    local file=$1 expected=$2 actual
    [[ -f "$file" ]] || die "file not found for SHA-256 check: $file"
    actual=$(sha256sum -- "$file" | awk '{print $1}')
    [[ "$actual" == "$expected" ]] || die "SHA-256 mismatch for $file: got $actual, expected $expected"
    log "SHA-256 ok: $file"
}
