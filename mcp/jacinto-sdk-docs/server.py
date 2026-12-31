#!/usr/bin/env python3
"""TI Jacinto Processor SDK documentation MCP server.

Search and read the hosted PSDK RTOS, Linux and QNX docs on software-dl.ti.com for J721E,
J721S2, J722S, J742S2 and J784S4 (TI.com release track only; CICD builds have no hosted docs).
Runs over stdio by default, so the agent starts it on demand: no port, no daemon.

Tools:
  jacinto_docs_list_variants   device and OS combinations with the pinned version and docs status
  jacinto_docs_list_versions   newest and older release package versions for one device
  jacinto_docs_search          ranked keyword search in one doc set
  jacinto_docs_read            one page as clean text, with paging

Run:
  uv run --no-project --with-requirements requirements.txt server.py
  python3 server.py               (after: pip install -r requirements.txt)

Environment (all optional):
  HTTPS_PROXY / HTTP_PROXY        used for requests (httpx reads them)
  JACINTO_DOCS_OFFLINE_DIR        serve pages from a local directory instead of the network
                                  (layout: <dir>/<soc>/<os>/<version>/..., for tests)
  JACINTO_DOCS_TIMEOUT            request timeout in seconds (default 30)
"""
import logging
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docs_core as core  # noqa: E402

try:
    from mcp.server.fastmcp import FastMCP
except ImportError:  # newer SDKs moved the class
    from mcp.server.mcpserver import MCPServer as FastMCP  # type: ignore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    handlers=[logging.StreamHandler(sys.stderr)])
log = logging.getLogger("ti-jacinto-docs-mcp")

OFFLINE_DIR = os.environ.get("JACINTO_DOCS_OFFLINE_DIR")
try:
    TIMEOUT = float(os.environ.get("JACINTO_DOCS_TIMEOUT", "30"))
except ValueError:
    TIMEOUT = 30.0

CACHE = core.IndexCache()
mcp = FastMCP("ti-jacinto-sdk-docs")


async def fetch(url, max_bytes):
    """GET one allowed URL and return its bytes. Redirects are not followed."""
    core.assert_allowed_url(url)
    if OFFLINE_DIR:
        rel = url.split("/jacinto7/esd/", 1)[1]
        local = (Path(OFFLINE_DIR) / rel).resolve()
        if Path(OFFLINE_DIR).resolve() not in local.parents:
            raise core.DocsError("offline path escapes JACINTO_DOCS_OFFLINE_DIR")
        if not local.is_file():
            raise core.DocsError(f"not found in offline dir: {rel}")
        data = local.read_bytes()
        if len(data) > max_bytes:
            raise core.DocsError(f"{rel} is larger than {max_bytes} bytes")
        return data
    headers = {"User-Agent": "ti-agentic-skills jacinto-docs-mcp"}
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False, headers=headers) as client:
        try:
            async with client.stream("GET", url) as resp:
                if resp.status_code == 404:
                    raise core.DocsError(f"HTTP 404 for {url}: that version or page is not hosted")
                if 300 <= resp.status_code < 400:
                    raise core.DocsError(f"HTTP {resp.status_code} redirect from {url}; not followed")
                if resp.status_code != 200:
                    raise core.DocsError(f"HTTP {resp.status_code} for {url}")
                buf = bytearray()
                async for chunk in resp.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > max_bytes:
                        raise core.DocsError(f"{url} is larger than {max_bytes} bytes")
                return bytes(buf)
        except httpx.HTTPError as exc:
            raise core.DocsError(f"network error for {url}: {type(exc).__name__}: {exc}") from exc


@mcp.tool()
async def jacinto_docs_list_variants() -> dict:
    """List the supported (device, os) combinations, the pinned package version for each and
    whether its hosted docs were found. os is one of rtos, linux, qnx."""
    return core.list_variants()


@mcp.tool()
async def jacinto_docs_list_versions(device: str) -> dict:
    """Package versions for one device (J721E, J721S2, J722S, J742S2, J784S4): the newest per
    package ('pinned') and every release series from 9.x to 11.x ('releases'). A pinned table, not a
    live list; the result says where to confirm."""
    return core.list_versions(device)


@mcp.tool()
async def jacinto_docs_search(query: str, device: str, os: str, version: str = "latest",
                              max_results: int = 10) -> dict:
    """Keyword search in one doc set. device: J721E, J721S2, J722S, J742S2 or J784S4. os: rtos,
    linux or qnx. version: a four-field package version such as 11_02_02_04 or 09_02_00_05, or
    'latest' for the newest pinned one. RTOS, Linux and QNX versions differ in the last field. Returns paths to pass to
    jacinto_docs_read with the same device, os and version."""
    return await core.search(CACHE, fetch, query, device, os, version, max_results)


@mcp.tool()
async def jacinto_docs_read(path: str, device: str, os: str, version: str = "latest",
                            offset: int = 0, max_chars: int = core.DEFAULT_PAGE_CHARS) -> dict:
    """Read one doc page as text. path is a result path from jacinto_docs_search. Long pages are
    paged: pass next_offset from the previous result as offset."""
    return await core.read(fetch, path, device, os, version, offset, max_chars)


def main():
    if "--check" in sys.argv:
        tools = ["jacinto_docs_list_variants", "jacinto_docs_list_versions",
                 "jacinto_docs_search", "jacinto_docs_read"]
        print("ok: " + ", ".join(tools))
        return 0
    mcp.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
