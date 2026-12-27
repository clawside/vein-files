Name: vein-files
Version: 0.6.1
Release: 1%{?dist}
Summary: Explorador de archivos ligero con interfaz nativa en Blood
License: MIT
URL: https://github.com/clawside/vein-files
Source0: vein-files-%{version}.tar.gz
BuildArch: x86_64

Requires: python3
Requires: python3-gobject
Requires: gtk3
Requires: vulkan-loader
Recommends: p7zip
Recommends: udisks2
Recommends: ntfs-3g
Recommends: dosfstools
Recommends: exfatprogs
Recommends: fuse
Recommends: mesa-vulkan-drivers

%global debug_package %{nil}
%global __requires_exclude ^libwgpu_native\.so.*

%description
Vein Files es un explorador de archivos para Linux escrito en Blood (pre-alpha),
con interfaz nativa GPU (Vulkan/Wayland), selección múltiple, menú contextual,
extracción segura de archivos, inspección de AppImage sin ejecutarlos y montaje
de ISOs.

%prep
%autosetup -n vein-files-%{version}

%build

%install
install -d %{buildroot}%{_libdir}/vein-files
install -d %{buildroot}%{_bindir}
install -d %{buildroot}%{_datadir}/applications
install -d %{buildroot}%{_datadir}/icons/hicolor/scalable/apps
install -d %{buildroot}%{_datadir}/doc/vein-files
install -d %{buildroot}%{_datadir}/licenses/vein-files
install -m755 vein-files %{buildroot}%{_libdir}/vein-files/vein-files
install -m644 vein_actions.py %{buildroot}%{_libdir}/vein-files/vein_actions.py
install -m755 libwgpu_native.so %{buildroot}%{_libdir}/vein-files/libwgpu_native.so
ln -s %{_libdir}/vein-files/vein-files %{buildroot}%{_bindir}/vein-files
install -m644 packaging/vein-files.desktop %{buildroot}%{_datadir}/applications/vein-files.desktop
install -m644 packaging/vein-files.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/vein-files.svg
install -m644 README.md %{buildroot}%{_datadir}/doc/vein-files/README.md
install -m644 LICENSE %{buildroot}%{_datadir}/licenses/vein-files/LICENSE

%files
%{_bindir}/vein-files
%{_libdir}/vein-files
%{_datadir}/applications/vein-files.desktop
%{_datadir}/icons/hicolor/scalable/apps/vein-files.svg
%{_datadir}/doc/vein-files/README.md
%{_datadir}/licenses/vein-files/LICENSE
