#!/usr/bin/env bash
set -euo pipefail

source_deb=$1
version=$2
output=$3

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
stage="$tmp/package"
bundle="$stage/usr/share/s3way-rdesk-client"

test "$(dpkg-deb -f "$source_deb" Architecture)" = amd64
dpkg-deb -x "$source_deb" "$tmp/upstream"
original="$tmp/upstream/usr/share/rustdesk"
test -x "$original/rustdesk"
test -d "$original/lib"
test -d "$original/data"

mkdir -p "$bundle" "$stage/DEBIAN" "$stage/usr/bin" \
  "$stage/usr/share/applications" \
  "$stage/usr/share/icons/hicolor/256x256/apps" \
  "$stage/usr/share/icons/hicolor/scalable/apps" \
  "$stage/usr/share/doc/s3way-rdesk-client"

# Deliberately copy only the Flutter bundle, not the upstream service, polkit
# helper, service-management scripts or rustdesk command/desktop registration.
cp -a "$original/rustdesk" "$original/lib" "$original/data" "$bundle/"
ln -s ../share/s3way-rdesk-client/rustdesk "$stage/usr/bin/s3way-rdesk-client"
cp res/128x128@2x.png "$stage/usr/share/icons/hicolor/256x256/apps/s3way-rdesk-client.png"
cp res/scalable.svg "$stage/usr/share/icons/hicolor/scalable/apps/s3way-rdesk-client.svg"
cp LICENCE "$stage/usr/share/doc/s3way-rdesk-client/copyright"

cat > "$stage/usr/share/applications/s3way-rdesk-client.desktop" <<'EOF'
[Desktop Entry]
Name=S3way Rdesk Client
GenericName=Remote Desktop Client
Comment=Connect to remote computers
Exec=s3way-rdesk-client %u
Icon=s3way-rdesk-client
Terminal=false
Type=Application
StartupNotify=true
Categories=Network;RemoteAccess;GTK;
StartupWMClass=rustdesk
EOF

depends=$(dpkg-deb -f "$source_deb" Depends)
test -n "$depends"
cat > "$stage/DEBIAN/control" <<EOF
Package: s3way-rdesk-client
Version: $version
Section: net
Priority: optional
Architecture: amd64
Maintainer: s3way Project <s3way.project@gmail.com>
Homepage: https://github.com/s3wayProject/s3way-rdesk-client
Depends: $depends
Description: S3way Rdesk Client
 Outgoing-only remote desktop client.
EOF

(
  cd "$stage"
  find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums
)

dpkg-deb --root-owner-group -Zxz --build "$stage" "$output"
test "$(dpkg-deb -f "$output" Package)" = s3way-rdesk-client
test "$(dpkg-deb -f "$output" Version)" = "$version"
dpkg-deb --info "$output"
dpkg-deb --contents "$output"
