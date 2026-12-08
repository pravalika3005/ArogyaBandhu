#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "ERROR: .venv not found. Run ./run_local.sh once while internet is available." >&2
  exit 1
fi
if ! .venv/bin/python -c 'import streamlit, sqlalchemy' >/dev/null 2>&1; then
  echo "ERROR: Core packages missing. Run ./run_local.sh once while internet is available." >&2
  exit 1
fi
export AROGYA_OFFLINE_MODE=1
exec .venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
