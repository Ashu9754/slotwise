#!/usr/bin/env bash
# Exit code 2 sends the agent back to work. On a server there is no linter.
python -m ruff --version >/dev/null 2>&1 || exit 0
python -m ruff check . 1>&2 || exit 2
