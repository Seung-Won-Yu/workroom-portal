#!/usr/bin/env bash
# 포털과 작업 처리기를 함께 켠다. Ctrl+C 를 누르면 둘 다 꺼진다.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi
PYTHON="${PYTHON:-python3}"

if ! "$PYTHON" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
  echo "Python 3.10 이상이 필요합니다. 지금 쓰는 것: $("$PYTHON" --version 2>&1)" >&2
  echo "다른 버전이 있으면 이렇게 실행하세요: PYTHON=python3.13 ./scripts/start.sh" >&2
  exit 1
fi

if [[ ! -d static/app ]]; then
  echo "화면을 먼저 빌드하세요: cd frontend && npm ci && npm run build" >&2
  exit 1
fi

if ! "$PYTHON" -c 'from scripts.setup_workspaces import CONFIG_PATH; raise SystemExit(not CONFIG_PATH.exists())'; then
  "$PYTHON" -m scripts.setup_workspaces
fi

"$PYTHON" -m workroom.agent.worker &
worker=$!
"$PYTHON" -m workroom &
portal=$!
trap 'kill "$worker" "$portal" 2>/dev/null || true' EXIT
trap 'exit 0' INT TERM
wait "$portal"
