#!/bin/bash
# Remove the ClipEngine launchd services. Stops them and deletes the plists
# from ~/Library/LaunchAgents. Use dev.sh afterwards for manual runs.
#
# Usage: ./scripts/uninstall-services.sh
set -e
LA="$HOME/Library/LaunchAgents"
DOMAIN="gui/$(id -u)"

for svc in web worker; do
  label="com.clipengine.$svc"
  launchctl bootout "$DOMAIN/$label" 2>/dev/null && echo "Stopped $label" || true
  rm -f "$LA/$label.plist" && echo "Removed $label.plist"
done

echo "ClipEngine services uninstalled."
