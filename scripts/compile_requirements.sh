#!/usr/bin/env bash
# Regenerates requirements.txt and requirements-dev.txt from the .in files.
# Extra arguments go to both `uv pip compile` calls, e.g. --upgrade to bump
# every package within the ranges in the .in files.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Shown in the header of the generated files
export UV_CUSTOM_COMPILE_COMMAND="scripts/compile_requirements.sh"

flags=(--python-platform linux --python-version 3.13)

# The runtime lock goes first: requirements-dev.in constrains itself to it.
uv pip compile requirements.in -o requirements.txt "${flags[@]}" "$@" > /dev/null
uv pip compile requirements-dev.in -o requirements-dev.txt "${flags[@]}" "$@" > /dev/null
