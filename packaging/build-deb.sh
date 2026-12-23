#!/usr/bin/env bash
# Builds dist/benchcraft_<version>_all.deb. Needs Node to build the screens.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=0.1.0
(cd frontend && { [ -d node_modules ] || npm install --silent; } && npm run --silent build)
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT
chmod 755 "$ROOT"
install -d "$ROOT/DEBIAN" "$ROOT/opt/benchcraft/backend/benchcraft" "$ROOT/opt/benchcraft/frontend" \
  "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/icons/hicolor/scalable/apps"
install -m 644 backend/benchcraft/*.py "$ROOT/opt/benchcraft/backend/benchcraft/"
cp -r frontend/dist "$ROOT/opt/benchcraft/frontend/"
install -m 644 requirements.txt "$ROOT/opt/benchcraft/"
install -m 644 packaging/benchcraft.svg "$ROOT/usr/share/icons/hicolor/scalable/apps/"
install -m 644 packaging/benchcraft.desktop "$ROOT/usr/share/applications/"
install -m 755 packaging/benchcraft "$ROOT/usr/bin/"
install -m 755 packaging/postinst packaging/prerm "$ROOT/DEBIAN/"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: benchcraft
Version: $VERSION
Architecture: all
Maintainer: BenchCraft maintainers <noreply@example.com>
Depends: python3 (>= 3.10), python3-venv, python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, ca-certificates, git, pkexec | policykit-1
Section: devel
Priority: optional
Description: Set up Frappe and ERPNext step by step
 Prepares an Ubuntu computer, creates benches and sites, and shows disk and memory use.
EOF
mkdir -p dist
dpkg-deb --build --root-owner-group "$ROOT" "dist/benchcraft_${VERSION}_all.deb"
