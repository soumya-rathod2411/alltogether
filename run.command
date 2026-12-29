#!/bin/bash
cd "$(dirname "$0")" || exit 1
set -e
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
.venv/bin/python run.py
