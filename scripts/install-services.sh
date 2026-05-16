#!/bin/bash
# Install the ClipEngine launchd services for durable, always-on operation.
# Copies the plists into ~/Library/LaunchAgents and (re)loads them. Services
# start immediately, restart on crash, and come back at login + reboot.
#
# Usage: ./scripts/install-services.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LA="$HOME/Library/LaunchAgents"
DOMAIN="gui/$(id -u)"

mkdir -p "$LA" "$ROOT/.logs"

# Stop any dev.sh-managed instances first so they don't hold port 3007.
if [ -d "$ROOT/.pids" ]; then
  for pidfile in "$ROOT/.pids"/*.pid; do
    [ -f "$pidfile" ] || continue
    pid=$(cat "$pidfile")
    kill "$pid" 2>/dev/null && echo "Stopped dev.sh process $pid"
    rm -f "$pidfile"
  done
fi

for svc in web worker; do
  label="com.clipengine.$svc"
  src="$ROOT/scripts/$label.plist"
  dst="$LA/$label.plist"
  cp "$src" "$dst"
  launchctl bootout "$DOMAIN/$label" 2>/dev/null || true
  launchctl bootstrap "$DOMAIN" "$dst"
  launchctl enable "$DOMAIN/$label"
  echo "Loaded $label"
done

echo ""
echo "ClipEngine services installed."
echo "  Web    → http://localhost:3007"
echo "  Logs   → $ROOT/.logs/{web,worker}.log"
echo "  Status → launchctl print $DOMAIN/com.clipengine.web | grep state"
echo "  Remove → ./scripts/uninstall-services.sh"
