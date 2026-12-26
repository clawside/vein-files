#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
ver=0.5.0
dist="$root/dist"
top="$root/packaging/work"

rm -rf "$top"
mkdir -p "$top" "$dist"
dist="$(cd "$dist" && pwd)"

stage="$top/vein-files-$ver"
mkdir -p "$stage/packaging"
install -m755 "$root/vein-files" "$stage/vein-files"
patchelf --set-rpath '$ORIGIN' "$stage/vein-files"
install -m644 "$root/vein_actions.py" "$stage/vein_actions.py"
install -m755 /usr/local/lib/libwgpu_native.so "$stage/libwgpu_native.so"
install -m644 "$root/README.md" "$stage/README.md"
install -m644 "$root/LICENSE" "$stage/LICENSE"
install -m644 "$root/packaging/vein-files.desktop" "$stage/packaging/vein-files.desktop"
install -m644 "$root/packaging/vein-files.svg" "$stage/packaging/vein-files.svg"
install -m644 "$root/packaging/vein-files.png" "$stage/packaging/vein-files.png"

tar -C "$top" -czf "$top/vein-files-$ver.tar.gz" "vein-files-$ver"

# ---------- RPM ----------
rpmtop="$top/rpm"
mkdir -p "$rpmtop/BUILD" "$rpmtop/RPMS" "$rpmtop/SOURCES" "$rpmtop/SPECS" "$rpmtop/SRPMS"
cp "$top/vein-files-$ver.tar.gz" "$rpmtop/SOURCES/"
cp "$root/packaging/vein-files.spec" "$rpmtop/SPECS/"
rpmbuild -bb --define "_topdir $rpmtop" "$rpmtop/SPECS/vein-files.spec" >"$top/rpmbuild.log" 2>&1
cp "$rpmtop"/RPMS/x86_64/vein-files-*.rpm "$dist/"

# ---------- DEB ----------
aroot="$top/AppDir-deb-root"
mkdir -p "$aroot/usr/lib/vein-files" "$aroot/usr/bin" "$aroot/usr/share/applications" \
         "$aroot/usr/share/icons/hicolor/scalable/apps" "$aroot/usr/share/doc/vein-files"
install -m755 "$stage/vein-files" "$aroot/usr/lib/vein-files/vein-files"
install -m644 "$stage/vein_actions.py" "$aroot/usr/lib/vein-files/vein_actions.py"
install -m755 "$stage/libwgpu_native.so" "$aroot/usr/lib/vein-files/libwgpu_native.so"
ln -s /usr/lib/vein-files/vein-files "$aroot/usr/bin/vein-files"
install -m644 "$stage/packaging/vein-files.desktop" "$aroot/usr/share/applications/vein-files.desktop"
install -m644 "$stage/packaging/vein-files.svg" "$aroot/usr/share/icons/hicolor/scalable/apps/vein-files.svg"
install -m644 "$stage/README.md" "$aroot/usr/share/doc/vein-files/README.md"
install -m644 "$stage/LICENSE" "$aroot/usr/share/doc/vein-files/copyright"

ctl="$top/deb-control"
mkdir -p "$ctl"
size=$(du -sk "$aroot" | cut -f1)
cat > "$ctl/control" <<EOF
Package: vein-files
Version: $ver-1
Section: utils
Priority: optional
Architecture: amd64
Maintainer: clawside <clawside@users.noreply.github.com>
Installed-Size: $size
Depends: libc6, libgcc-s1, libstdc++6, libglib2.0-0, libfontconfig1, libfreetype6, libharfbuzz0b, libwayland-client0, libxkbcommon0, libxcb1, libxcb-randr0, libpng16-16, libbz2-1.0, liblzma5, libpcre2-8-0, libffi8, libxml2, libbrotli1, libgraphite2-3, libxau6, zlib1g, libvulkan1, python3, python3-gi, gir1.2-gtk-3.0
Recommends: unzip, p7zip-full, unrar-free | unrar, tar, udisks2, fuse3, ntfs-3g, dosfstools, exfatprogs
Description: Explorador de archivos ligero con interfaz nativa en Blood
 Vein Files es un explorador de archivos para Linux con interfaz GPU
 (Vulkan/Wayland), selección múltiple, menú contextual, extracción de
 archivos y montaje de ISOs y AppImage.
EOF
tar --owner=0 --group=0 --numeric-owner -C "$ctl" -cJf "$top/control.tar.xz" ./control
tar --owner=0 --group=0 --numeric-owner -C "$aroot" -cJf "$top/data.tar.xz" .
printf '2.0\n' > "$top/debian-binary"
( cd "$top" && ar rc "$dist/vein-files_${ver}-1_amd64.deb" debian-binary control.tar.xz data.tar.xz )

# ---------- AppImage ----------
appdir="$top/AppDir"
mkdir -p "$appdir/usr/lib/vein-files" "$appdir/usr/bin" "$appdir/usr/share/applications" \
         "$appdir/usr/share/icons/hicolor/scalable/apps"
install -m755 "$stage/vein-files" "$appdir/usr/lib/vein-files/vein-files"
install -m644 "$stage/vein_actions.py" "$appdir/usr/lib/vein-files/vein_actions.py"
install -m755 "$stage/libwgpu_native.so" "$appdir/usr/lib/vein-files/libwgpu_native.so"
ln -s ../lib/vein-files/vein-files "$appdir/usr/bin/vein-files"
install -m644 "$stage/packaging/vein-files.png" "$appdir/vein-files.png"
cp "$appdir/vein-files.png" "$appdir/.DirIcon"
install -m644 "$stage/packaging/vein-files.svg" "$appdir/usr/share/icons/hicolor/scalable/apps/vein-files.svg"
mkdir -p "$appdir/usr/share/doc/vein-files"
install -m644 "$stage/LICENSE" "$appdir/usr/share/doc/vein-files/LICENSE"
cat > "$appdir/vein-files.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Vein Files
Comment=Explorador de archivos y lanzador para Linux
Exec=vein-files %f
Icon=vein-files
Terminal=false
Categories=Utility;
MimeType=inode/directory;application/vnd.appimage;
StartupNotify=true
X-AppImage-Version=0.5.0-pre-alpha
EOF
cat > "$appdir/AppRun" <<'EOF'
#!/bin/sh
HERE=$(dirname "$(readlink -f "$0")")
export LD_LIBRARY_PATH="$HERE/usr/lib/vein-files${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$HERE/usr/lib/vein-files/vein-files" "$@"
EOF
chmod +x "$appdir/AppRun"

tool="$HOME/.cache/appimagetool-x86_64.AppImage"
if [ ! -x "$tool" ]; then
    curl -fL --retry 2 -o "$tool" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
    chmod +x "$tool"
fi
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$tool" "$appdir" "$dist/vein-files-$ver-x86_64.AppImage"

ls -lh "$dist"
