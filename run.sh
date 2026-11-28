#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -x .venv/bin/python ]]; then
  echo "البيئة الافتراضية غير موجودة. شغّل ./install.sh أولًا." >&2
  exit 1
fi

exec .venv/bin/python main.py "$@"
