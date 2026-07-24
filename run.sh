#!/bin/bash
# macOS / Linux wrapper. See run.py for the real logic.
cd "$(dirname "$0")" && exec python3 run.py "$@"
