#!/bin/zsh
# launchd entry point: ./run.sh <command> [args]
export PATH="/Users/omerfarukiris/.local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export LANG=tr_TR.UTF-8
cd "$(dirname "$0")"
exec caffeinate -i .venv/bin/python huzur.py "$@" >> runs/launchd.log 2>&1
