#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python_bin="${PYTHON:-$(command -v python3.12 || echo python3)}"
  "$python_bin" -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else "Install Python 3.12 and set PYTHON=python3.12")'
  "$python_bin" -m venv .venv
fi
source .venv/bin/activate
python -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else "Recreate .venv using Python 3.12")'
if ! cmp -s requirements.txt .venv/installed.txt; then
  python -m pip install -r requirements.txt
  cp requirements.txt .venv/installed.txt
fi
python scripts/bootstrap.py
if [ ! -f twiggy_genie_v1/dishes.json ] && grep -q '^DATA_DIR=twiggy_genie_v1$' .env; then
  python -m scripts.official_data
fi
if [ ! -f web/dist/index.html ] || [ "${REBUILD:-0}" = "1" ]; then
  (cd web && npm ci && npm run build)
fi
exec python -m app
