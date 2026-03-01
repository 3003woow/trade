#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8501}"
PYTHON_BIN="${PYTHON_BIN:-}"

if [[ -z "${PYTHON_BIN}" ]]; then
  if [[ -x ".venv/bin/python" ]]; then
    PYTHON_BIN=".venv/bin/python"
  else
    PYTHON_BIN="python3"
  fi
fi

if ! "${PYTHON_BIN}" -c "import streamlit" >/dev/null 2>&1; then
  echo "[ERROR] streamlit 이 설치되어 있지 않습니다."
  echo "        먼저: ${PYTHON_BIN} -m pip install -r requirements.txt"
  exit 1
fi

exec "${PYTHON_BIN}" -m streamlit run app.py --server.address 0.0.0.0 --server.port "${PORT}"
