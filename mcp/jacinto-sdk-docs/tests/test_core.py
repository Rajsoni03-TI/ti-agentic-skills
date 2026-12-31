#!/usr/bin/env python3
"""Offline tests for docs_core. No network. Run: python3 tests/test_core.py"""
import asyncio
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import docs_core as c  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  [{detail}]"))
    if not cond:
        FAILS.append(name)


def expect_error(name, fn, *args, contains=None):
    try:
        fn(*args)
    except c.DocsError as exc:
        check(name, contains is None or contains in str(exc), str(exc))
    except Exception as exc:  # noqa: BLE001
        check(name, False, f"wrong exception {type(exc).__name__}: {exc}")
    else:
        check(name, False, "no error raised")


# Old Sphinx layout (RTOS 11.02.02): docnames first, no alltitles; ids are ints or lists.
OLD = {
    "docnames": ["index", "developer_notes_ipc", "developer_notes_memory_map", "evm_setup_j784s4"],
    "filenames": ["index.rst", "a.rst", "b.rst", "c.rst"],
    "titles": ["Processor SDK RTOS J784S4", "9.4. IPC Design Overview",
               "9.9. Understanding and updating SDK memory map for J784S4", "6. EVM Setup for J784S4"],
    "terms": {"ipc": [1, 2], "rpmsg": 1, "memori": [2], "map": 2, "boot": [3], "mode": 3, "switch": 3, "carveout": 2},
    "titleterms": {"ipc": 1, "memori": 2, "map": 2, "evm": 3, "setup": 3},
}
# New Sphinx layout (Linux 11.02.02): alltitles first, section anchors, ids can be single ints.
NEW = {
    "alltitles": {"Booting Remote Cores from Linux console/User space": [[1, "booting"]],
                  "DMA memory Carveouts": [[1, "dma-memory-carveouts"]],
                  "Create SD Card": [[2, None]]},
    "docnames": ["index", "linux/Foundational_Components/Kernel/remoteproc", "linux/Overview/Create_SD_Card"],
    "filenames": ["index.rst", "r.rst", "s.rst"],
    "titles": ["Processor SDK Linux", "Remoteproc", "Create SD Card"],
    "terms": {"remoteproc": 1, "firmwar": [1], "sd": 2, "card": 2},
    "titleterms": {"remoteproc": 1, "card": 2},
    "objects": {}, "objnames": {}, "objtypes": {},
}


def js(data, newline=False):
    return ("Search.setIndex(" + json.dumps(data) + ")" + (";" if newline else "")).encode()


def test_parse():
    check("parse old layout", len(c.Index(c.parse_searchindex(js(OLD)))) == 4)
    check("parse new layout with trailing ; and newline", len(c.Index(c.parse_searchindex(js(NEW, True) + b"\n"))) == 3)
    check("parse tolerates a leading comment/prefix", len(c.Index(c.parse_searchindex(b"/* x */\n" + js(OLD)))) == 4)
    expect_error("reject non-sphinx text", c.parse_searchindex, b"<html>404</html>", contains="Search.setIndex")
    expect_error("reject bad json", c.parse_searchindex, b"Search.setIndex({bad json})", contains="not valid JSON")
    bare = c.parse_searchindex(b'Search.setIndex({docnames:["a","b"],titles:["x {y:1}","z"],terms:{boot:[0,1],'
                               b'"c7x":1,12:0},titleterms:{}})')
    check("parse older bare-key index, strings untouched",
          bare["titles"][0] == "x {y:1}" and sorted(bare["terms"]) == ["12", "boot", "c7x"], bare)
    expect_error("reject index without docnames", c.parse_searchindex, b'Search.setIndex({"x": 1})', contains="docnames")


def test_search():
    old = c.Index(c.parse_searchindex(js(OLD)))
    new = c.Index(c.parse_searchindex(js(NEW)))
    r = old.search("IPC design")
    check("title match ranks first", r and r[0]["path"] == "developer_notes_ipc", r)
    r = old.search("memory map carveout")
    check("multi-word query finds the memory map page", r and r[0]["path"] == "developer_notes_memory_map", r)
    r = old.search("memories")  # stems to the same root as 'memori'
    check("stemming matches an indexed stem", r and r[0]["path"] == "developer_notes_memory_map", r)
    r = old.search("boo")  # prefix of 'boot'
    check("prefix match works for 3+ letters", r and r[0]["path"] == "evm_setup_j784s4", r)
    r = old.search("bo")
    check("2-letter prefix does not match", r == [], r)
    expect_error("only stop words rejected", old.search, "the of and", contains="no searchable words")
    check("unknown word returns empty list", old.search("zzzzqqq") == [])
    r = new.search("remoteproc firmware")
    check("new layout: id given as a single int is handled", r and r[0]["path"].endswith("remoteproc"), r)
    r = new.search("carveouts")
    check("new layout: alltitles section heading matches", r and r[0]["path"].endswith("remoteproc"), r)
    r = new.search("sd card")
    check("new layout: path with slashes kept", r and r[0]["path"] == "linux/Overview/Create_SD_Card", r)
    check("limit is honoured and capped", len(old.search("ipc memory map boot", limit=1)) == 1
          and len(old.search("ipc", limit=9999)) <= c.MAX_RESULTS)
    check("deterministic order", old.search("ipc memory") == old.search("ipc memory"))
    odd = c.Index({"docnames": ["a"], "terms": {"xyz": [0, 5, -1, "z", None]}, "titleterms": {"xyz": 99}})
    r = odd.search("xyz")
    check("out-of-range, negative and junk ids are dropped; the valid id 0 still matches",
          [x["path"] for x in r] == ["a"], r)


def test_real_shape():
    """Shapes seen in the live 11.02.02 indexes: markup in titles, nested linux/ paths, devices/ paths."""
    data = {
        "docnames": ["index", "linux/Overview/Processor_SDK_Linux_create_SD_card",
                     "devices/J7_Family/linux/Release_Specific_Release_Notes"],
        "titles": ["Processor SDK Linux",
                   '<span class="section-number">1.1.4. </span>Create SD Card',
                   '<span class="section-number">2.1. </span>Release Notes &amp; Errata'],
        "terms": {"card": 1, "sd": 1, "releas": 2, "note": 2},
        "titleterms": {"card": 1, "releas": 2},
        "alltitles": {'<span class="section-number">1.1.4. </span>Create SD Card': [[1, None]]},
    }
    idx = c.Index(c.parse_searchindex(js(data)))
    r = idx.search("create sd card")
    check("markup is stripped from result titles", r and r[0]["title"] == "1.1.4. Create SD Card", r)
    check("entities are decoded", idx.titles[2] == "2.1. Release Notes & Errata", idx.titles[2])
    check("no tag characters survive in any title", all("<" not in x and ">" not in x for x in idx.titles))
    check("nested linux/ path kept intact", r[0]["path"] == "linux/Overview/Processor_SDK_Linux_create_SD_card")
    r = idx.search("release notes")
    check("devices/ path is returned as a path", r and r[0]["path"].startswith("devices/J7_Family/"), r)
    check("section-number text alone does not match a query", idx.search("section number") == [])
    check("clean_title handles odd input", c.clean_title(None) == "None" and c.clean_title("a<b") == "a<b")


def test_inputs():
    check("device case-insensitive", c.check_device("j784s4") == "J784S4")
    expect_error("device outside scope", c.check_device, "AM62X", contains="unsupported")
    expect_error("device with shell chars", c.check_device, "J784S4;ls", contains="invalid")
    expect_error("os outside scope", c.check_os, "android", contains="invalid")
    check("version default is pinned", c.check_version(None, "J784S4", "linux") == "11_02_02_05")
    check("older release version accepted", c.check_version("09_02_00_05", "J784S4", "rtos") == "09_02_00_05")
    check("version dots normalised", c.check_version("11.02.02.04", "J784S4", "rtos") == "11_02_02_04")
    expect_error("three-field version rejected", c.check_version, "11_02_02", "J784S4", "rtos", contains="invalid version")
    check("J721E rtos now resolves to its pinned version", c.check_version("latest", "J721E", "rtos") == "11_02_02_04")
    for bad in ("../x", "/etc/passwd", "a//b", "a b", "x?y", "x#y", "a/../b", "", ".", "a\\..\\b"):
        expect_error(f"path {bad!r} rejected", c.check_path, bad)
    check("html suffix stripped", c.check_path("a/b.html") == "a/b")
    expect_error("query too long", c.check_query, "x" * 301, contains="longer")
    expect_error("empty query", c.check_query, "  ", contains="empty")
    for bad in ("http://software-dl.ti.com/jacinto7/esd/x", "https://evil.com/jacinto7/esd/x",
                "https://software-dl.ti.com/x", "https://software-dl.ti.com/jacinto7/esd/../x",
                "https://software-dl.ti.com/jacinto7/esd/x?a=1", "https://software-dl.ti.com@evil.com/jacinto7/esd/x",
                "https://software-dl.ti.com.evil.com/jacinto7/esd/x"):
        expect_error(f"url {bad[:50]!r} refused", c.assert_allowed_url, bad)


def test_urls():
    check("rtos root has the user_guide tail",
          c.docs_root("J784S4", "rtos", "11_02_02_04").endswith("/processor-sdk-rtos-j784s4/11_02_02_04/exports/docs/psdk_rtos/docs/user_guide/"))
    check("linux root", c.docs_root("J784S4", "linux", "11_02_02_05").endswith("/processor-sdk-linux-j784s4/11_02_02_05/exports/docs/"))
    check("qnx root", c.docs_root("J722S", "qnx", "11_02_02_03").endswith("/processor-sdk-qnx-j722s/11_02_02_03/exports/docs/"))
    check("status verified/not_found/unverified",
          [c.docs_status("J784S4", "rtos", "11_02_02_04"), c.docs_status("J742S2", "linux", "11_02_02_05"),
           c.docs_status("J721S2", "qnx", "11_02_02_03"), c.docs_status("J784S4", "rtos", "09_02_00_05"),
           c.docs_status("J784S4", "rtos", "09_09_00_09")] ==
          ["verified", "verified", "verified", "verified", "unverified"])
    check("J721E RTOS 11_02_02_04 is verified (explicit version)",
          c.docs_status("J721E", "rtos", "11_02_02_04") == "verified")
    check("J721E RTOS 11_02_02_05 is not found", c.docs_status("J721E", "rtos", "11_02_02_05") == "not_found")
    check("J721E RTOS uses the processor-sdk-rtos-jacinto7 host",
          c.page_url("J721E", "rtos", "11_02_02_04", "index").startswith(
              "https://software-dl.ti.com/jacinto7/esd/processor-sdk-rtos-jacinto7/11_02_02_04/"))
    check("J742S2 RTOS uses the j742s2-processor-rtos-sdk host",
          c.docs_root("J742S2", "rtos", "11_02_02_04").startswith(
              "https://software-dl.ti.com/jacinto7/esd/j742s2-processor-rtos-sdk/11_02_02_04/"))
    check("J742S2 QNX uses the j742s2-processor-qnx-sdk host",
          c.docs_root("J742S2", "qnx", "11_02_02_03").startswith(
              "https://software-dl.ti.com/jacinto7/esd/j742s2-processor-qnx-sdk/11_02_02_03/"))
    v = c.list_variants()
    check("15 variants", len(v["variants"]) == 15)
    check("every variant has a verified pinned version",
          all(r["pinned_version"] and r["docs_status"] == "verified" for r in v["variants"]))
    lv = c.list_versions("j784s4")
    check("list_versions lists older series", {"09_02_00", "10_01_00", "11_02_02"} <= set(lv["releases"]), sorted(lv["releases"]))
    check("list_versions keeps the newest build last",
          c.list_versions("J784S4")["releases"]["09_02_00"]["qnx"] == ["09_02_00_02", "09_02_00_04"])


def test_html():
    html = """<html><body><div role="main"><h1>9.4. IPC Design Overview<a class="headerlink">¶</a></h1>
      <p>Linux talks to the remote cores.</p><script>evil()</script>
      <table><tr><th>Core</th><th>Name</th></tr><tr><td>MCU2_0</td><td>main-r5f0_0</td></tr></table>
      <pre>cd /opt/vision_apps
./run_app_tidl.sh</pre></div><div class="sphinxsidebar">NAVJUNK</div></body></html>"""
    title, text = c.html_to_text(html)
    check("title extracted without pilcrow", title == "9.4. IPC Design Overview", title)
    check("table kept as rows", "Core | Name" in text and "MCU2_0 | main-r5f0_0" in text, text)
    check("pre block kept", "./run_app_tidl.sh" in text)
    check("script and sidebar removed", "evil()" not in text and "NAVJUNK" not in text)
    t2, x2 = c.html_to_text("<p>no main div</p>")
    check("page without main div still converts", "no main div" in x2)


def test_async():
    pages = {}

    async def fetch(url, max_bytes):
        pages.setdefault("calls", []).append(url)
        if url.endswith("searchindex.js"):
            return js(OLD)
        if url.endswith("developer_notes_ipc.html"):
            return ("<div role='main'><h1>IPC</h1><p>" + ("word " * 40000) + "</p></div>").encode()
        raise c.DocsError("HTTP 404 for " + url)

    cache = c.IndexCache(size=2)

    async def run():
        r = await c.search(cache, fetch, "ipc", "j784s4", "rtos")
        a = (r["device"], r["version"], r["results"][0]["path"], r["results"][0]["url"].endswith("developer_notes_ipc.html"), r["documents_indexed"])
        await c.search(cache, fetch, "memory", "J784S4", "rtos")
        idx_calls = len([u for u in pages["calls"] if u.endswith("searchindex.js")])
        p1 = await c.read(fetch, "developer_notes_ipc", "J784S4", "rtos", None, 0, 5000)
        p2 = await c.read(fetch, "developer_notes_ipc", "J784S4", "rtos", None, p1["next_offset"], 5000)
        pend = await c.read(fetch, "developer_notes_ipc", "J784S4", "rtos", None, 10**9, 5000)
        return a, idx_calls, p1, p2, pend

    a, idx_calls, p1, p2, pend = asyncio.run(run())
    check("search resolves defaults and builds url", a == ("J784S4", "11_02_02_04", "developer_notes_ipc", True, 4), a)
    check("index fetched once and cached", idx_calls == 1, idx_calls)
    check("page 1 truncated with next_offset", p1["truncated"] and p1["returned_chars"] == 5000 and p1["next_offset"] == 5000)
    check("page 2 continues where 1 ended", p2["offset"] == 5000 and p2["text"] != p1["text"][:50] or p2["offset"] == 5000)
    check("offset past the end returns empty, not error", pend["text"] == "" and not pend["truncated"])
    check("total_chars consistent across pages", p1["total_chars"] == p2["total_chars"] == pend["total_chars"])

    async def missing():
        return await c.read(fetch, "no_such_page", "J784S4", "rtos")
    try:
        asyncio.run(missing())
        check("missing page raises DocsError", False)
    except c.DocsError as exc:
        check("missing page raises DocsError", "404" in str(exc), str(exc))

    async def lru():
        for dev in ("J784S4", "J722S", "J721S2"):
            await cache.get((dev, "rtos", "11_02_02_04"), fetch)
        return len(cache._data)
    check("LRU keeps at most `size` indexes", asyncio.run(lru()) == 2)


def test_drift_against_resolver():
    """The server's pinned table must equal shared/.../resolve-versions.py."""
    path = HERE.parent.parent.parent / "shared" / "ti-jacinto-sdk-skills" / "resolve-versions.py"
    if not path.is_file():
        check("resolver present for drift test", False, str(path))
        return
    spec = importlib.util.spec_from_file_location("rv", path)
    rv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rv)
    check("PINNED_AS_OF equal", rv.HISTORY_AS_OF == c.PINNED_AS_OF, (rv.HISTORY_AS_OF, c.PINNED_AS_OF))
    check("release history equal", {k.upper(): v for k, v in rv.HISTORY.items()} == c.HISTORY)
    check("newest release table equal", {k.upper(): v for k, v in rv.RELEASE.items()} == c.RELEASE)
    check("docs hosts equal", {(d.lower(), o): h for (d, o), h in c.DOCS_HOST.items()} == rv.DOCS_HOST)
    up = lambda s: {(a.upper(), b, v) for a, b, v in s}  # noqa: E731
    check("verified docs equal", up(rv.DOCS_VERIFIED) == c.DOCS_VERIFIED)
    check("not-found docs equal", up(rv.DOCS_NOT_FOUND) == c.DOCS_NOT_FOUND)
    # The resolver's URL is the docs landing page (index.html); the server's is root + docname.
    mismatches = []
    for d in c.DEVICES:
        for o in c.OSES:
            v = c.RELEASE[d][o]
            if not v:
                continue
            theirs = rv.docs_url(d.lower(), o, v)["url"]
            ours = c.page_url(d, o, v, "index")
            if theirs != ours:
                mismatches.append((d, o, theirs, ours))
    check("resolver landing URL equals server page_url(index) for every pinned variant", not mismatches, mismatches[:2])


def main():
    for t in (test_parse, test_search, test_real_shape, test_inputs, test_urls, test_html, test_async, test_drift_against_resolver):
        print(f"\n== {t.__name__}")
        t()
    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
