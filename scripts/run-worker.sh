#!/bin/bash
# Durable launcher for the ClipEngine Python worker (job poller + pipeline).
# Invoked by launchd (com.clipengine.worker); also runnable by hand.
# `exec` so this script's PID becomes the worker, letting launchd KeepAlive
# track and restart the real process.
set -e
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/daniel./Projects/clipengine/worker
source venv/bin/activate
exec python main.py
