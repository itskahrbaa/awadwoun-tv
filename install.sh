#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "== Awadoun TV Viewer — install =="

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 غير موجود." >&2
  exit 1
fi

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install --disable-pip-version-check --upgrade pip
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt

for tool in ffmpeg ffplay v4l2-ctl arecord; do
  if command -v "$tool" >/dev/null 2>&1; then
    echo "OK     $tool: $(command -v "$tool")"
  else
    echo "MISSING $tool — ثبّته عبر مدير حزم النظام قبل التشغيل."
  fi
done

if command -v wmctrl >/dev/null 2>&1; then
  echo "OK     wmctrl (اختياري لإدارة النوافذ)"
else
  echo "OPTIONAL wmctrl غير موجود — التطبيق لا يحتاجه؛ ملء الشاشة والكتم داخل Qt."
fi

chmod +x run.sh
echo "انتهى التثبيت. شغّل: ./run.sh"
