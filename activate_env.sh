#!/usr/bin/env bash

# This file must be sourced so the activated environment remains in the
# current terminal: source ./activate_env.sh
if ! (return 0 2>/dev/null); then
    echo "Please source this script instead of executing it:" >&2
    echo "  source ./activate_env.sh" >&2
    exit 1
fi

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
if [[ -z "${REPO_ROOT}" || ! -f "${REPO_ROOT}/.venv/bin/activate" ]]; then
    echo "Could not find .venv/bin/activate from the current repository." >&2
    return 1
fi

source "${REPO_ROOT}/.venv/bin/activate"
echo "Activated LaVIRa virtual environment: ${VIRTUAL_ENV}"
