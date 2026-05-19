#!/bin/bash
# Durable launcher for the ClipEngine web UI — Next.js dev server on port 3007.
# Invoked by launchd (com.clipengine.web); also runnable by hand.
# `exec` so this script's PID becomes the server, letting launchd KeepAlive
# track and restart the real process.
set -e
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/daniel./Projects/clipengine/apps/web
exec ./node_modules/.bin/next dev --port 3007 --hostname 127.0.0.1
