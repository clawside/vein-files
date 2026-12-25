#!/usr/bin/env bash
set -euo pipefail
base=$(cd -- "$(dirname -- "$0")" && pwd)
export PATH="$HOME/.blood/bin:$PATH"
rev=f22c305f52ddb871f7e63158f7302ff6ffe356e5
command -v blood >/dev/null || { echo "Instala Blood 0.0.23 primero."; exit 1; }
blood --version
cache="${XDG_CACHE_HOME:-$HOME/.cache}/vein-files-04"
mkdir -p "$cache"
if [[ ! -d "$cache/$rev" ]]; then
    tmp=$(mktemp -d "$cache/source.XXXXXX")
    git -C "$tmp" init -q
    git -C "$tmp" fetch --depth 1 https://github.com/anomalyco/blood.git "$rev"
    git -C "$tmp" checkout -q --detach FETCH_HEAD
    [[ $(git -C "$tmp" rev-parse HEAD) == "$rev" ]]
    mv -T "$tmp" "$cache/$rev"
fi
cd "$cache/$rev"
export BLOOD_JOBS="${BLOOD_JOBS:-2}"
echo 'Workspace { members: ["std", "pkg/**", "apps/vein"] }' > workspace.blood
mkdir -p apps/vein
cp "$base"/vein/*.blood apps/vein/
blood check vein.main
blood test -k 'vein '
blood build vein.main -o "$base/vein-files"
echo "Compilado en $base/vein-files"
if [[ -n ${WAYLAND_DISPLAY:-} || -n ${DISPLAY:-} ]]; then
    cd "$HOME"
    exec "$base/vein-files"
else
    printf 'En una terminal del escritorio ejecuta: cd ~ && %q\n' "$base/vein-files"
fi
