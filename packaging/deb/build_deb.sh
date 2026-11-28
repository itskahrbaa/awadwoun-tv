#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

VERSION="${1:-1.0.0}"
DEB_ROOT="packaging/deb/awadoun-tv-viewer"
APP_DIR="$DEB_ROOT/usr/share/awadoun-tv-viewer"
OUT="dist/awadoun-tv-viewer_${VERSION}_all.deb"

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "dpkg-deb غير موجود؛ لا يمكن بناء حزمة .deb." >&2
  exit 1
fi

echo "== بناء awadoun-tv-viewer ${VERSION} =="

rm -rf "$APP_DIR"
mkdir -p "$DEB_ROOT/DEBIAN" "$DEB_ROOT/usr/bin" \
  "$DEB_ROOT/usr/share/applications" \
  "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps" \
  "$DEB_ROOT/usr/share/doc/awadoun-tv-viewer" \
  "$DEB_ROOT/var/lib/awadoun-tv-viewer" "$APP_DIR"

python_bin=".venv/bin/python"
if [[ ! -x "$python_bin" ]]; then
  python_bin="python3"
fi

for item in main.py awadoun_tv_viewer tests docs README.md LICENSE \
  requirements.txt pyproject.toml install.sh run.sh AGENT.md; do
  cp -a "$item" "$APP_DIR/"
done

find "$APP_DIR" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$APP_DIR" -type f -name '*.pyc' -delete

cp "$APP_DIR/README.md" "$APP_DIR/LICENSE" "$APP_DIR/docs/AI_CONTEXT.md" \
  "$DEB_ROOT/usr/share/doc/awadoun-tv-viewer/"

# توليد أيقونة التطبيق محليًا من SVG موجود في المشروع، دون أي رسم خارجي.
"$python_bin" - <<'PY'
from pathlib import Path
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

src = Path("packaging/deb/app-icon.svg")
dst = Path("packaging/deb/awadoun-tv-viewer/usr/share/icons/hicolor/256x256/apps/awadoun-tv-viewer.png")
renderer = QSvgRenderer(str(src))
if not renderer.isValid():
    raise SystemExit("تعذّر قراءة SVG الأيقونة")
size = QSize(256, 256)
image = QImage(size, QImage.Format.Format_ARGB32)
image.fill(0x00000000)
painter = QPainter(image)
renderer.render(painter)
painter.end()
if not image.save(str(dst), "PNG"):
    raise SystemExit("تعذّر حفظ أيقونة PNG")
PY

sed -i "s/^Version: .*/Version: ${VERSION}/" "$DEB_ROOT/DEBIAN/control"

chmod 0755 "$DEB_ROOT/DEBIAN/postinst" "$DEB_ROOT/DEBIAN/prerm" \
  "$DEB_ROOT/DEBIAN/postrm" "$DEB_ROOT/usr/bin/awadoun-tv-viewer"
find "$DEB_ROOT/usr/share" -type f -exec chmod 0644 {} +

mkdir -p dist
rm -f "$OUT"
dpkg-deb --build --root-owner-group "$DEB_ROOT" "$OUT"

echo "تم: $OUT"
