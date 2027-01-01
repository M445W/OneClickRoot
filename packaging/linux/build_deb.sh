#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${1:-$(sed -n 's/^version *= *"\([^"]*\)".*/\1/p' "$ROOT_DIR/pyproject.toml" | head -n1)}"
[[ -n "$VERSION" ]] || { echo "Error: version not found in pyproject.toml" >&2; exit 1; }
ARCH="all"
PKG_NAME="oneclickroot"
STAGE_DIR="$ROOT_DIR/build/deb/${PKG_NAME}_${VERSION}_${ARCH}"
OUT_DIR="$ROOT_DIR/dist"
OUT_DEB="$OUT_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "Error: dpkg-deb not found. Run this script on Debian/Ubuntu (or in CI)." >&2
  exit 1
fi

rm -rf "$STAGE_DIR"
mkdir -p \
  "$STAGE_DIR/DEBIAN" \
  "$STAGE_DIR/usr/bin" \
  "$STAGE_DIR/usr/share/oneclickroot/app/oneclickroot" \
  "$STAGE_DIR/usr/share/oneclickroot/tools" \
  "$STAGE_DIR/etc/oneclickroot" \
  "$STAGE_DIR/lib/udev/rules.d" \
  "$STAGE_DIR/usr/share/applications" \
  "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps" \
  "$OUT_DIR"

# Copy pure-Python app package (exclude __pycache__ / *.pyc)
cp -a "$ROOT_DIR/src/." "$STAGE_DIR/usr/share/oneclickroot/app/oneclickroot/"
find "$STAGE_DIR/usr/share/oneclickroot/app/oneclickroot" -name "__pycache__" -type d -exec rm -rf {} +

# Default config & Magisk/Kitsune APK (do NOT bundle Windows .exe / .dll binaries)
cp "$ROOT_DIR/config.yaml" "$STAGE_DIR/etc/oneclickroot/config.yaml"
if compgen -G "$ROOT_DIR/tools/*.apk" >/dev/null; then
  cp "$ROOT_DIR"/tools/*.apk "$STAGE_DIR/usr/share/oneclickroot/tools/"
fi

# Desktop integration & Samsung udev rules
cp "$ROOT_DIR/packaging/linux/99-samsung-oneclickroot.rules" "$STAGE_DIR/lib/udev/rules.d/"
cp "$ROOT_DIR/packaging/linux/oneclickroot.desktop" "$STAGE_DIR/usr/share/applications/"
cp "$ROOT_DIR/packaging/linux/oneclickroot.svg" "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps/"

cat > "$STAGE_DIR/usr/bin/oneclickroot" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/usr/share/oneclickroot/app${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -B -m oneclickroot.cli "$@"
EOF
chmod 0755 "$STAGE_DIR/usr/bin/oneclickroot"

cat > "$STAGE_DIR/usr/bin/oneclickroot-gui" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/usr/share/oneclickroot/app${PYTHONPATH:+:$PYTHONPATH}"
exec /usr/bin/python3 -B -c 'import sys; from oneclickroot.cli import main_gui; sys.exit(main_gui())' "$@"
EOF
chmod 0755 "$STAGE_DIR/usr/bin/oneclickroot-gui"

cat > "$STAGE_DIR/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: M445W <https://github.com/M445W/OneClickRoot>
Depends: python3 (>= 3.10), python3-tk, python3-serial, python3-yaml, python3-rich, adb, fastboot
Recommends: lz4, python3-lz4
Description: Multi-Brand Mass-Root Automation for Samsung Galaxy A04 & Xiaomi Redmi 12C
 Parallel Samsung Galaxy A04 and Xiaomi Redmi 12C (earth) mass-root and
 flashing tool with hybrid ADB/Modem/Download/Fastboot/MTK BROM detection,
 Auto-BIT matching, and HOME_CSC data-preservation guards.
EOF

cat > "$STAGE_DIR/DEBIAN/conffiles" <<'EOF'
/etc/oneclickroot/config.yaml
EOF

cat > "$STAGE_DIR/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v udevadm >/dev/null 2>&1; then
  udevadm control --reload-rules >/dev/null 2>&1 || true
  for vid in 04e8 0e8d 2717 18d1; do
    udevadm trigger --attr-match=idVendor="$vid" >/dev/null 2>&1 || true
  done
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
EOF
chmod 0755 "$STAGE_DIR/DEBIAN/postinst"

dpkg-deb --build --root-owner-group "$STAGE_DIR" "$OUT_DEB"
echo "Built Linux .deb package: $OUT_DEB"
