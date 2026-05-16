#!/bin/bash
# ClipEngine — start all services with one command
# Usage: ./dev.sh        (start)
#        ./dev.sh stop   (stop all)
#        ./dev.sh logs   (tail all logs)

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="$ROOT/.logs"
PID_DIR="$ROOT/.pids"

mkdir -p "$LOG_DIR" "$PID_DIR"

stop_all() {
  echo "Stopping ClipEngine..."
  for pidfile in "$PID_DIR"/*.pid; do
    [ -f "$pidfile" ] || continue
    pid=$(cat "$pidfile")
    name=$(basename "$pidfile" .pid)
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null && echo "  Stopped $name (pid $pid)"
    fi
    rm -f "$pidfile"
  done
  echo "Done."
}

show_logs() {
  tail -f "$LOG_DIR"/*.log
}

start_all() {
  # Kill any existing instances first
  stop_all 2>/dev/null || true

  echo "Starting ClipEngine..."

  # 1. Next.js dev server
  cd "$ROOT/apps/web"
  npx next dev --port 3007 > "$LOG_DIR/web.log" 2>&1 &
  echo $! > "$PID_DIR/web.pid"
  echo "  Next.js dev server → http://localhost:3007  (pid $!)"

  # 2. Python worker
  cd "$ROOT/worker"
  source venv/bin/activate
  python main.py > "$LOG_DIR/worker.log" 2>&1 &
  echo $! > "$PID_DIR/worker.pid"
  echo "  Worker polling for jobs  (pid $!)"

  echo ""
  echo "All services running in background."
  echo "  Logs:  ./dev.sh logs"
  echo "  Stop:  ./dev.sh stop"
}

case "${1:-start}" in
  stop)  stop_all ;;
  logs)  show_logs ;;
  start) start_all ;;
  *)     echo "Usage: ./dev.sh [start|stop|logs]" ;;
esac
