#!/usr/bin/env bash
set -euo pipefail

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
source="$tmp/source"
bundle="$source/usr/share/rustdesk"

mkdir -p "$source/DEBIAN" "$bundle/lib" "$bundle/data" "$bundle/files/systemd"
cat > "$source/DEBIAN/control" <<'EOF'
Package: rustdesk
Version: 1.0.0
Architecture: amd64
Maintainer: Test <test@example.com>
Depends: libc6
Description: Fixture
EOF
printf '#!/bin/sh\nexit 0\n' > "$bundle/rustdesk"
printf '#!/bin/sh\nexit 0\n' > "$source/DEBIAN/postinst"
chmod +x "$bundle/rustdesk" "$source/DEBIAN/postinst"
touch "$bundle/lib/librustdesk.so" "$bundle/data/flutter_assets" "$bundle/files/systemd/rustdesk.service"
dpkg-deb --root-owner-group --build "$source" "$tmp/upstream.deb"

bash .github/scripts/s3way-package-linux-deb.sh "$tmp/upstream.deb" 0.1.0 "$tmp/client.deb"
dpkg-deb -R "$tmp/client.deb" "$tmp/client"
test -x "$tmp/client/usr/share/s3way-rdesk-client/rustdesk"
test -L "$tmp/client/usr/bin/s3way-rdesk-client"
test "$(dpkg-deb -f "$tmp/client.deb" Depends)" = libc6
test ! -e "$tmp/client/DEBIAN/postinst"
test ! -e "$tmp/client/usr/share/s3way-rdesk-client/files"
test ! -e "$tmp/client/usr/share/rustdesk"
echo "Client-only Debian package verified"
