Name:           ps5-download-manager
Version:        @VERSION@
Release:        1%{?dist}
Summary:        Download manager for PS5 Fedora
License:        GPL-3.0-or-later
URL:            https://github.com/nexgen999/PS5-Fedora_Download-Manager
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       librsvg2
Requires:       xdg-utils
Requires:       desktop-file-utils

# Facultatifs selon l'usage (l'application fonctionne sans eux).
Recommends:     yt-dlp
Recommends:     ffmpeg
Recommends:     rb_libtorrent-python3
Recommends:     megatools

%description
PS5 Fedora - Download Manager: full download manager for the Fedora desktop
(GTK 4 / Libadwaita): download table and statistics, parallel downloads,
pause and resume, speed limit, automatic resume, history, FTP client with two
panes and site manager, torrents (libtorrent), video and audio streaming
(yt-dlp, ffmpeg), file hosts (gofile.io, mediafire, akirabox, vikingfile, mega),
settings by category, terminal, updates and web control page.

%prep
%autosetup

%build
# Python : rien à compiler.

%install
install -d %{buildroot}%{_datadir}/%{name}
cp -a app/. %{buildroot}%{_datadir}/%{name}/
find %{buildroot}%{_datadir}/%{name} -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true
find %{buildroot}%{_datadir}/%{name} -name "*.pyc" -delete 2>/dev/null || true
rm -f %{buildroot}%{_datadir}/%{name}/install.sh
for name in CHANGELOG.md CHANGELOG_en.md; do
    if [ -f "$name" ]; then
        install -m 0644 "$name" %{buildroot}%{_datadir}/%{name}/"$name"
    fi
done
install -Dm0644 LICENSE %{buildroot}%{_datadir}/licenses/%{name}/LICENSE
install -d %{buildroot}%{_datadir}/applications
sed "s|^Exec=.*|Exec=%{_bindir}/ps5-download-manager %U|" app/ps5-download-manager.desktop \
    > %{buildroot}%{_datadir}/applications/ps5-download-manager.desktop
install -Dm0755 app/ps5-download-manager %{buildroot}%{_bindir}/ps5-download-manager
rm -f %{buildroot}%{_datadir}/%{name}/ps5-download-manager
for size in 48 64 128 256 512; do
    install -Dm0644 "app/icons/${size}/ps5-download-manager.png" \
        "%{buildroot}%{_datadir}/icons/hicolor/${size}x${size}/apps/ps5-download-manager.png"
done
install -Dm0644 app/icons/ps5-download-manager.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/ps5-download-manager.svg

%check
appstream-util validate-relax --nonet %{buildroot}%{_datadir}/applications/ps5-download-manager.desktop 2>/dev/null || true
desktop-file-validate %{buildroot}%{_datadir}/applications/ps5-download-manager.desktop || true

%files
%{_bindir}/ps5-download-manager
%{_datadir}/%{name}
%{_datadir}/applications/ps5-download-manager.desktop
%{_datadir}/icons/hicolor/*/apps/ps5-download-manager.*
%license %{_datadir}/licenses/%{name}/LICENSE

%changelog
* Fri Dec 25 2026 PS5 Fedora <https://github.com/nexgen999> - @VERSION@-1
- First version of PS5 Fedora - Download Manager.
