#!/usr/bin/env bash
# Builds dist/benchcraft_<version>_amd64.deb with everything the app itself needs inside it.
# Building needs Node (for the screens), uv (to pick the libraries) and internet.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=0.4.0
# The Python of Ubuntu 22.04, 24.04 and 26.04.
PYTHONS="3.10 3.12 3.14"
(cd frontend && { [ -d node_modules ] || npm install --silent; } && npm run --silent build)
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT
chmod 755 "$ROOT"
install -d "$ROOT/DEBIAN" "$ROOT/opt/benchcraft/backend/benchcraft" "$ROOT/opt/benchcraft/frontend" \
  "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/icons/hicolor/scalable/apps"
install -m 644 backend/benchcraft/*.py "$ROOT/opt/benchcraft/backend/benchcraft/"
cp -r frontend/dist "$ROOT/opt/benchcraft/frontend/"
install -m 644 requirements.txt "$ROOT/opt/benchcraft/"

# Put the Python libraries inside the package, so installing it does not download them.
WHEELS="$ROOT/opt/benchcraft/wheels"
mkdir -p "$WHEELS" dist/.build
# This one is published as source only, so it is built here once.
python3 -m venv dist/.build/venv
dist/.build/venv/bin/pip install --quiet --upgrade pip wheel
dist/.build/venv/bin/pip wheel --quiet --no-deps -w "$WHEELS" proxy_tools
for py in $PYTHONS; do
  uv pip compile --quiet --python-version "$py" --python-platform x86_64-manylinux_2_28 requirements.txt \
    -o "dist/.build/$py.txt"
  grep -v '^proxy-tools' "dist/.build/$py.txt" > "dist/.build/$py-wheels.txt"
  dist/.build/venv/bin/pip download --quiet --no-deps --only-binary=:all: --implementation cp --python-version "$py" \
    --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 \
    -d "$WHEELS" -r "dist/.build/$py-wheels.txt"
done
chmod 644 "$WHEELS"/*
install -m 644 packaging/benchcraft.svg "$ROOT/usr/share/icons/hicolor/scalable/apps/"
install -m 644 packaging/benchcraft.desktop "$ROOT/usr/share/applications/"
install -m 755 packaging/benchcraft "$ROOT/usr/bin/"
install -m 755 packaging/postinst packaging/prerm "$ROOT/DEBIAN/"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: benchcraft
Version: $VERSION
Architecture: amd64
Maintainer: BenchCraft maintainers <noreply@example.com>
Depends: python3 (>= 3.10), python3-venv, python3-gi, file, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, ca-certificates, git, pkexec | policykit-1
Section: devel
Priority: optional
Description: Set up Frappe and ERPNext step by step
 Prepares an Ubuntu computer, creates benches and sites, and shows disk and memory use.
EOF
mkdir -p dist
dpkg-deb --build --root-owner-group "$ROOT" "dist/benchcraft_${VERSION}_amd64.deb"
