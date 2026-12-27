#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/common.sh"

prepare_report release
cd "$ROOT"

log "==> Vein Files release build"
log "repo: $ROOT"
log "pins: Blood $BLOOD_VERSION, wgpu-native $WGPU_VERSION, appimagetool SHA-256 pinned"

for tool in patchelf rpmbuild ar curl sha256sum awk install tar; do
    require_cmd "$tool"
done
check_pinned_blood

[[ -f "$ROOT/packaging/build-release.sh" ]] || die "missing packaging/build-release.sh"
[[ -x "$ROOT/vein-files" ]] || die "missing executable $ROOT/vein-files; build it first (e.g. bash test.sh)"
[[ -f "$ROOT/vein_actions.py" ]] || die "missing $ROOT/vein_actions.py"
bash -n "$ROOT/packaging/build-release.sh"

version=$(awk -F= '/^ver=/{print $2; exit}' "$ROOT/packaging/build-release.sh")
[[ -n "$version" ]] || die "could not read version (ver=) from packaging/build-release.sh"
build_wgpu_sha=$(awk -F= '/^wgpu_sha256=/{print $2; exit}' "$ROOT/packaging/build-release.sh")
[[ "$build_wgpu_sha" == "$WGPU_LIB_SHA256" ]] || die "packaging/build-release.sh wgpu SHA pin differs from scripts/common.sh"
build_appimage_sha=$(awk -F= '/^appimagetool_sha256=/{print $2; exit}' "$ROOT/packaging/build-release.sh")
[[ "$build_appimage_sha" == "$APPIMAGETOOL_SHA256" ]] || die "packaging/build-release.sh appimagetool SHA pin differs from scripts/common.sh"

verify_sha256 /usr/local/lib/libwgpu_native.so "$WGPU_LIB_SHA256"

appimagetool="${HOME}/.cache/appimagetool-x86_64.AppImage"
if [[ -e "$appimagetool" ]]; then
    verify_sha256 "$appimagetool" "$APPIMAGETOOL_SHA256"
else
    log "appimagetool not cached yet; build-release.sh will download and verify its pinned SHA-256"
fi

log "==> Running packaging/build-release.sh (version $version)"
bash "$ROOT/packaging/build-release.sh"

dist="$ROOT/dist"
mapfile -t rpms < <(find "$dist" -maxdepth 1 -type f -name "vein-files-${version}-*.rpm" | sort)
mapfile -t debs < <(find "$dist" -maxdepth 1 -type f -name "vein-files_${version}-*_amd64.deb" | sort)
mapfile -t appimages < <(find "$dist" -maxdepth 1 -type f -name "vein-files-${version}-x86_64.AppImage" | sort)
(( ${#rpms[@]} == 1 )) || die "expected exactly one RPM for $version, found ${#rpms[@]}"
(( ${#debs[@]} == 1 )) || die "expected exactly one DEB for $version, found ${#debs[@]}"
(( ${#appimages[@]} == 1 )) || die "expected exactly one AppImage for $version, found ${#appimages[@]}"

artifacts=("${rpms[0]}" "${debs[0]}" "${appimages[0]}")
for f in "${artifacts[@]}"; do
    [[ -s "$f" ]] || die "release artifact missing or empty: $f"
done

log "==> Writing dist/SHA256SUMS"
(
    cd "$dist"
    sha256sum "${artifacts[0]##*/}" "${artifacts[1]##*/}" "${artifacts[2]##*/}" > SHA256SUMS
    sha256sum -c SHA256SUMS
)

log "==> release OK"
log "version: $version"
log "SHA256SUMS: ${dist#"$ROOT"/}/SHA256SUMS"
log "report: ${REPORT#"$ROOT"/}"
