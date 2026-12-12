#!/usr/bin/env bash
# Local development launcher, compatible with macOS Bash 3.2.
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
PYTHON="$BACKEND/.venv/bin/python"
CLI="$BACKEND/.venv/bin/karaoke"
RUNTIME="$ROOT/.local"
PIDS=()
NAMES=()

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
case "${1:-}" in
  --help|-h)
    printf '%s\n' 'Usage: bash start.sh [--check]' \
      'Starts Redis (if needed), API, worker, and frontend. Ctrl+C stops owned services.' \
      'Logs: .local/logs/{redis,api,worker,frontend}.log' \
      'Optional: LYRISYNC_API_PORT=8000 LYRISYNC_WEB_PORT=5173' \
      '--check validates dependencies and ports without starting services.'
    exit 0 ;;
  ''|--check) ;;
  *) die 'Unknown argument. Use --help.' ;;
esac
[[ $# -le 1 ]] || die 'Use --help for supported arguments.'

# Prefer the Homebrew build that includes subtitle rendering.
for ffmpeg_bin in /opt/homebrew/opt/ffmpeg-full/bin /usr/local/opt/ffmpeg-full/bin; do
  if [[ -x "$ffmpeg_bin/ffmpeg" ]]; then
    export PATH="$ffmpeg_bin:$PATH"
    break
  fi
done
[[ -x "$PYTHON" && -x "$CLI" ]] || die "Backend environment missing. In backend/, create .venv and run: pip install -e '.[cpu,asr]'"
command -v npm >/dev/null || die 'Install Node.js and npm first.'
command -v curl >/dev/null || die 'curl is required for readiness checks.'
[[ -x "$FRONTEND/node_modules/.bin/vite" ]] || die 'Run npm ci in frontend/ first.'
cd "$BACKEND"
export KARAOKE_API_PORT="${LYRISYNC_API_PORT:-$("$PYTHON" -c 'from karaoke.config import get_settings; print(get_settings().api_port)')}"
WEB_PORT="${LYRISYNC_WEB_PORT:-5173}"
export KARAOKE_API_URL="http://127.0.0.1:$KARAOKE_API_PORT"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"

"$PYTHON" - "$KARAOKE_API_PORT" "$WEB_PORT" <<'PY'
import socket
import sys
ports = sys.argv[1:]
if len(set(ports)) != len(ports):
    sys.exit('API and frontend ports must be different.')
for value in ports:
    if not value.isdecimal() or not 1 <= int(value) <= 65535:
        sys.exit(f'Invalid port: {value}')
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1', int(value)))
        except OSError:
            sys.exit(f'Port {value} is already occupied. Stop the old server or choose LYRISYNC_API_PORT / LYRISYNC_WEB_PORT.')
PY
"$CLI" check

redis_ready() {
  "$PYTHON" -c 'from karaoke.config import get_settings; from redis import Redis; r = Redis.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=1); r.ping()' >/dev/null 2>&1
}
START_REDIS=0
if ! redis_ready; then
  "$PYTHON" -c 'from karaoke.config import get_settings; import sys; sys.exit(0 if get_settings().redis_url in ("redis://localhost:6379/0", "redis://127.0.0.1:6379/0") else 1)' \
    || die 'Configured Redis is unavailable. Start it or correct KARAOKE_REDIS_URL.'
  command -v redis-server >/dev/null || die 'Install Redis first: brew install redis'
  START_REDIS=1
fi
if [[ "${1:-}" == --check ]]; then
  printf 'Checks passed. Redis will be %s.\n' "$(if [[ $START_REDIS == 1 ]]; then printf started; else printf reused; fi)"
  exit 0
fi

mkdir -p "$RUNTIME/logs" "$RUNTIME/redis"
# Each owned service gets a process group so cleanup also reaches its children.
set -m
cleanup() {
  local code=$? pid remaining attempt
  trap - EXIT INT TERM
  printf '\nStopping services started by this launcher…\n'
  if [[ ${#PIDS[@]} -gt 0 ]]; then
    for pid in "${PIDS[@]}"; do kill -INT -- "-$pid" 2>/dev/null || true; done
    for attempt in {1..10}; do
      remaining=0
      for pid in "${PIDS[@]}"; do kill -0 -- "-$pid" 2>/dev/null && remaining=1; done
      [[ $remaining == 0 ]] && break
      sleep 1
    done
    for pid in "${PIDS[@]}"; do kill -TERM -- "-$pid" 2>/dev/null || true; done
  fi
  exit "$code"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
start_service() {
  local name=$1 directory=$2
  shift 2
  (cd "$directory" && exec "$@") >>"$RUNTIME/logs/$name.log" 2>&1 &
  PIDS+=("$!")
  NAMES+=("$name")
}
if [[ $START_REDIS == 1 ]]; then
  start_service redis "$RUNTIME/redis" redis-server --bind 127.0.0.1 --port 6379 --appendonly yes --daemonize no
  for attempt in {1..15}; do redis_ready && break; sleep 1; done
  redis_ready || die "Redis failed to start. See $RUNTIME/logs/redis.log"
else
  printf 'Using existing Redis; it will remain running on exit.\n'
fi
start_service api "$BACKEND" "$CLI" serve --host 127.0.0.1 --port "$KARAOKE_API_PORT"
for attempt in {1..30}; do
  curl --fail --silent --max-time 1 "$KARAOKE_API_URL/health" >/dev/null && break
  kill -0 "${PIDS[${#PIDS[@]}-1]}" 2>/dev/null || die "API exited. See $RUNTIME/logs/api.log"
  sleep 1
done
curl --fail --silent --max-time 2 "$KARAOKE_API_URL/health" >/dev/null || die "API not ready. See $RUNTIME/logs/api.log"
start_service worker "$BACKEND" "$CLI" worker
start_service frontend "$FRONTEND" npm run dev -- --host 127.0.0.1 --port "$WEB_PORT" --strictPort
for attempt in {1..30}; do
  curl --fail --silent --max-time 1 "http://127.0.0.1:$WEB_PORT" >/dev/null && break
  kill -0 "${PIDS[${#PIDS[@]}-1]}" 2>/dev/null || die "Frontend exited. See $RUNTIME/logs/frontend.log"
  sleep 1
done
curl --fail --silent --max-time 2 "http://127.0.0.1:$WEB_PORT" >/dev/null || die "Frontend not ready. See $RUNTIME/logs/frontend.log"
printf '\nLyriSync: http://127.0.0.1:%s\nAPI: %s\nLogs: %s/logs\nPress Ctrl+C to stop.\n' "$WEB_PORT" "$KARAOKE_API_URL" "$RUNTIME"
while true; do
  for ((index=0; index<${#PIDS[@]}; index++)); do
    kill -0 "${PIDS[index]}" 2>/dev/null || die "${NAMES[index]} exited. See $RUNTIME/logs/${NAMES[index]}.log"
  done
  sleep 2
done
