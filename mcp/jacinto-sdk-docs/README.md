# Jacinto PSDK docs MCP server

Lets an AI agent search and read the hosted TI Jacinto Processor SDK documentation (RTOS, Linux
and QNX) without loading whole pages into context. It runs on your machine over stdio, started on
demand by the agent: no port, no daemon, no container.

Covers J721E, J721S2, J722S, J742S2 and J784S4 for the releases published on ti.com, from the
9.x series on (see `list_versions`). GitHub CICD builds and dev workareas have no hosted docs, so this
server cannot serve them; it serves the nearest release.

## Set up

```
D=/path/to/ti-agentic-skills/mcp/jacinto-sdk-docs
claude mcp add ti-jacinto-sdk-docs -- python3 $D/server.py
```

It needs Python 3.10+ and `pip install -r $D/requirements.txt` (versions pinned there; they match
what the server was tested with). With `uv` installed, this runs it without a manual install:

```
claude mcp add ti-jacinto-sdk-docs -- uv run --no-project --with-requirements $D/requirements.txt $D/server.py
```

Behind a proxy, set `HTTPS_PROXY` in the server's environment. Access is limited to
`https://software-dl.ti.com/jacinto7/esd/`.

## Tools

| Tool | Purpose |
|---|---|
| `jacinto_docs_list_variants` | The 15 (device, os) combinations with the pinned version and whether its docs were found |
| `jacinto_docs_list_versions(device)` | Newest pinned package versions for one device, and every release series (9.x to 11.x) with its package versions |
| `jacinto_docs_search(query, device, os, version, max_results)` | Ranked pages from one doc set |
| `jacinto_docs_read(path, device, os, version, offset, max_chars)` | One page as text, with paging |

`os` is `rtos`, `linux` or `qnx`. `version` is a four-field package version such as `11_02_02_04` or
`09_02_00_05` for an older release, or `latest` (the newest pinned one). The RTOS, Linux and QNX versions of one release differ in the last
field, so pass them separately. Use the `path` from a search result as `path` for read, with the
same device, os and version.

## What it does and does not know

- The version table is pinned (see `PINNED_AS_OF` in `docs_core.py`), not live. A test compares it
  with `shared/ti-jacinto-sdk-skills/resolve-versions.py` so the two cannot drift.
- Every version in the table had hosted docs (HTTP 200) on 2026-12-28. J721E uses the shared
  `processor-sdk-<os>-jacinto7` folders and J742S2 uses `j742s2-processor-<os>-sdk`; the server handles both.
- Some older releases host docs without `searchindex.js` (seen for QNX 9.2.0). Search then returns a clear
  error; `jacinto_docs_read` still works for a page you name.
- Search uses each doc set's own `searchindex.js` (keyword and stem matching with prefix matches),
  not full text. It ranks title and section matches higher.

## Test

```
python3 tests/test_core.py        # offline, no network
python3 tests/test_stdio.py       # starts the server over stdio against a local docs folder
python3 tests/test_stdio.py --live   # also searches and reads the real site
```

## Environment

| Variable | Default | Purpose |
|---|---|---|
| `JACINTO_DOCS_TIMEOUT` | 30 | Request timeout in seconds |
| `JACINTO_DOCS_OFFLINE_DIR` | unset | Serve pages from a local folder instead (used by tests) |
