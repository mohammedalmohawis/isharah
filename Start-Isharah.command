#!/bin/zsh
set -eu
cd -- "${0:A:h}"
if command -v python3.12 >/dev/null 2>&1; then
    isharah_python=python3.12
elif command -v python3 >/dev/null 2>&1; then
    isharah_python=python3
else
    print 'Install Python 3.12, then reopen this file.'
    exit 1
fi
"$isharah_python" -c 'import sys; assert sys.version_info[:2] == (3,12), "Please use Python 3.12 for this edition."'
if [[ ! -d .venv ]]; then
    "$isharah_python" -m venv .venv
fi
if [[ ! -f .venv/isharah-runtime-v2 ]]; then
    .venv/bin/python -m pip install -r requirements-runtime.txt
    touch .venv/isharah-runtime-v2
fi
.venv/bin/python scripts/download_assets.py
if [[ ! -f .env ]]; then
    cp .env.example .env
fi
print '\nIsharah is starting. Open http://127.0.0.1:8000\nPress Control+C here to stop.\n'
export USE_CPU=1 LOCAL_DEV=1 PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
exec .venv/bin/python -m api.run
