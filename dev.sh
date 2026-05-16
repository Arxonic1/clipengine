#!/bin/bash
# ClipEngine — manual/ad-hoc service runner.
# Usage: ./dev.sh        (start)
#        ./dev.sh stop   (stop all)
#        ./dev.sh logs   (tail all logs)
#
# For a durable always-on setup (launchd, auto-restart, survives reboot) use
# ./scripts/install-services.sh instead. This script is the ad-hoc escape
# hatch: `start` pauses the launchd services so port 3007 is free, and `stop`
# hands control back to them.

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="$ROOT/.logs"
PID_DIR="$ROOT/.pids"
LA="$HOME/Library/LaunchAgents"
DOMAIN="gui/$(id -u)"

mkdir -p "$LOG_DIR" "$PID_DIR"

# Stop launchd-managed services (if loaded) so they don't hold port 3007.
launchd_down() {
  for svc in web worker; do
    label="com.clipengine.$svc"
    if launchctl print "$DOMAIN/$label" >/dev/null 2>&1; then
      launchctl bootout "$DOMAIN/$label" 2>/dev/null \
        && echo "  Paused launchd service $label"
    fi
  done
}

# Re-load launchd-managed services (if their plists are installed).
launchd_up() {
  for svc in web worker; do
    label="com.clipengine.$svc"
    plist="$LA/$label.plist"
    [ -f "$plist" ] || continue
    if ! launchctl print "$DOMAIN/$label" >/dev/null 2>&1; then
      launchctl bootstrap "$DOMAIN" "$plist" 2>/dev/null \
        && echo "  Resumed launchd service $label"
    fi
  done
}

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
  # Free port 3007 from launchd, then kill any existing dev.sh instances.
  launchd_down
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
  stop)  stop_all; launchd_up ;;
  logs)  show_logs ;;
  start) start_all ;;
  *)     echo "Usage: ./dev.sh [start|stop|logs]" ;;
esac
