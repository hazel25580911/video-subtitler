#!/bin/bash
# Video Subtitler - double-click to start (macOS). First run sets everything up.
cd "$(dirname "$0")" || exit 1
exec ./start-linux.sh "$@"
