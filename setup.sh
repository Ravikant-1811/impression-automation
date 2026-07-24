#!/bin/bash
# macOS / Linux wrapper. See setup.py for the real logic.
cd "$(dirname "$0")" && exec python3 setup.py "$@"
