#!/usr/bin/env python3
"""Start the MCP server over stdio and call its tools. Uses a local docs directory, no network.

Run from this folder:  python3 tests/test_stdio.py
Or through uv:         python3 tests/test_stdio.py uv run --no-project --with-requirements requirements.txt
Add --live to also run one search and one read against software-dl.ti.com.
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
SERVER = HERE.parent / "server.py"
FAILS = []

INDEX = {
    "docnames": ["index", "developer_notes_ipc", "evm_setup_j784s4"],
    "filenames": ["index.rst", "a.rst", "b.rst"],
    "titles": ["Processor SDK RTOS J784S4", "9.4. IPC Design Overview", "6. EVM Setup for J784S4"],
    "terms": {"ipc": [1], "rpmsg": 1, "boot": 2, "switch": 2},
    "titleterms": {"ipc": 1, "evm": 2, "setup": 2},
}
PAGE = ("<html><body><div role='main'><h1>9.4. IPC Design Overview</h1>"
        "<p>Linux and the remote cores exchange RPMsg messages.</p>"
        "<table><tr><th>Core</th><th>Role</th></tr><tr><td>MCU2_0</td><td>ETHFW</td></tr></table>"
        "</div></body></html>")


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  [{detail}]"))
    if not cond:
        FAILS.append(name)


def payload(result):
    """Return the JSON object a tool produced, or the error text."""
    if result.isError:
        return None, " ".join(getattr(c, "text", "") for c in result.content)
    if getattr(result, "structuredContent", None):
        sc = result.structuredContent
        return (sc.get("result", sc) if isinstance(sc, dict) else sc), ""
    text = "".join(getattr(c, "text", "") for c in result.content)
    return json.loads(text), ""


async def run(command, args, env, live):
    params = StdioServerParameters(command=command, args=args, env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            want = {"jacinto_docs_list_variants", "jacinto_docs_list_versions",
                    "jacinto_docs_search", "jacinto_docs_read"}
            check("four tools are listed", tools == want, sorted(tools))

            data, err = payload(await session.call_tool("jacinto_docs_list_variants", {}))
            check("list_variants returns 15 variants", data and len(data["variants"]) == 15, err or data)

            data, err = payload(await session.call_tool("jacinto_docs_list_versions", {"device": "j784s4"}))
            check("list_versions pins rtos 11_02_02_04", data and data["pinned"]["rtos"] == "11_02_02_04", err or data)

            _, err = payload(await session.call_tool("jacinto_docs_list_versions", {"device": "AM62X"}))
            check("list_versions rejects an unsupported device", "unsupported" in err, err)

            if not live:
                data, err = payload(await session.call_tool(
                    "jacinto_docs_search", {"query": "IPC", "device": "J784S4", "os": "rtos"}))
                check("search finds the IPC page", data and data["results"][0]["path"] == "developer_notes_ipc", err or data)
                check("search result carries a hosted URL",
                      data and data["results"][0]["url"].startswith("https://software-dl.ti.com/jacinto7/esd/processor-sdk-rtos-j784s4/11_02_02_04/"), data)

                data, err = payload(await session.call_tool(
                    "jacinto_docs_read", {"path": "developer_notes_ipc", "device": "J784S4", "os": "rtos"}))
                check("read returns text with the table as rows",
                      data and "MCU2_0 | ETHFW" in data["text"] and "RPMsg" in data["text"], err or data)

                _, err = payload(await session.call_tool(
                    "jacinto_docs_read", {"path": "../../etc/passwd", "device": "J784S4", "os": "rtos"}))
                check("read rejects path traversal", "invalid path" in err, err)

                _, err = payload(await session.call_tool(
                    "jacinto_docs_read", {"path": "nope", "device": "J784S4", "os": "rtos"}))
                check("read reports a page that is not there", "not found" in err, err)

                _, err = payload(await session.call_tool(
                    "jacinto_docs_search", {"query": "x", "device": "J721E", "os": "rtos", "version": "09_02_00_05"}))
                check("an older J721E RTOS release is looked up under the jacinto7 host",
                      "processor-sdk-rtos-jacinto7/09_02_00_05/" in err, err)
            else:
                data, err = payload(await session.call_tool(
                    "jacinto_docs_search", {"query": "memory map", "device": "J784S4", "os": "rtos", "max_results": 3}))
                check("LIVE search returns results", data and data["results"], err or data)
                if data and data["results"]:
                    top = data["results"][0]["path"]
                    page, err = payload(await session.call_tool(
                        "jacinto_docs_read", {"path": top, "device": "J784S4", "os": "rtos", "max_chars": 2000}))
                    check("LIVE read returns text", page and len(page["text"]) > 200, err or (page or {}).get("title"))


def main():
    argv = sys.argv[1:]
    live = "--live" in argv
    argv = [a for a in argv if a != "--live"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        base = tmp / "processor-sdk-rtos-j784s4" / "11_02_02_04" / "exports" / "docs" / "psdk_rtos" / "docs" / "user_guide"
        base.mkdir(parents=True)
        (base / "searchindex.js").write_text("Search.setIndex(" + json.dumps(INDEX) + ")")
        (base / "developer_notes_ipc.html").write_text(PAGE)
        env = dict(os.environ)
        if not live:
            env["JACINTO_DOCS_OFFLINE_DIR"] = str(tmp)
        if argv:
            command, args = argv[0], argv[1:] + [str(SERVER)]
        else:
            command, args = sys.executable, [str(SERVER)]
        asyncio.run(run(command, args, env, live))
    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
