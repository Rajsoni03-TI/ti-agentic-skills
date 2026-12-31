#!/usr/bin/env bash
# Start the Jacinto SDK docs MCP server with a Python that has its dependencies.
# Used by the Jacinto plugin's mcpServers entry. It never installs anything: if the packages are
# missing it says how to install them and exits.
set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
server="$here/server.py"
reqs="$here/requirements.txt"
check='import mcp, httpx, bs4, snowballstemmer'

if command -v uv >/dev/null 2>&1; then
    exec uv run --no-project --with-requirements "$reqs" "$server"
fi
if python3 -c "$check" >/dev/null 2>&1; then
    exec python3 "$server"
fi
venv="${XDG_CACHE_HOME:-$HOME/.cache}/ti-agentic-skills/jacinto-docs-mcp-venv"
if [ -x "$venv/bin/python" ] && "$venv/bin/python" -c "$check" >/dev/null 2>&1; then
    exec "$venv/bin/python" "$server"
fi

echo "ti-jacinto-sdk-docs MCP: Python packages are missing. Install uv, or run:" >&2
echo "  python3 -m pip install -r $reqs" >&2
exit 1
