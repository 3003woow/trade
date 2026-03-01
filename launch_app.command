#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "${SCRIPT_DIR}"

PORT="${PORT:-8501}"

if [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
else
  PYTHON_BIN="python3"
fi

if ! "${PYTHON_BIN}" -c "import streamlit" >/dev/null 2>&1; then
  echo "[ERROR] streamlit 이 설치되어 있지 않습니다."
  echo "       먼저 아래 명령으로 설치하세요."
  echo "       ${PYTHON_BIN} -m pip install -r requirements.txt"
  read -r -p "엔터를 누르면 종료합니다..."
  exit 1
fi

echo "[INFO] 앱을 시작합니다..."
"${PYTHON_BIN}" -m streamlit run app.py --server.address 0.0.0.0 --server.port "${PORT}" &
APP_PID=$!

sleep 2
if command -v open >/dev/null 2>&1; then
  open "http://localhost:${PORT}" >/dev/null 2>&1 || true
fi

echo "[INFO] 브라우저가 자동으로 열리지 않으면 아래 주소를 열어주세요."
echo "       http://localhost:${PORT}"
echo "[INFO] 종료하려면 이 창에서 Ctrl+C"

wait "${APP_PID}"

