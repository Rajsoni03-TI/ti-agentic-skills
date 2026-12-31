"""Core logic for the Jacinto PSDK docs MCP server: URL building, input checks, Sphinx
searchindex.js parsing and ranking, and page-to-text conversion.

Nothing here touches the network. Callers pass a `fetch(url) -> bytes` coroutine, so the same
code runs against the live site, a local directory, or a test stub.
"""
import json
import re
import urllib.parse
from collections import OrderedDict

import snowballstemmer
from bs4 import BeautifulSoup, NavigableString, Tag

HOST = "software-dl.ti.com"
DOCS_BASE = f"https://{HOST}/jacinto7/esd"
DEVICES = ("J721E", "J721S2", "J722S", "J742S2", "J784S4")
OSES = ("rtos", "linux", "qnx")

# Mirrors shared/ti-jacinto-sdk-skills/resolve-versions.py; tests/test_core.py fails on drift.
PINNED_AS_OF = "2026-12-28"
# Releases on ti.com per device and series (MM_mm_pp), with the package builds whose hosted docs answered
# HTTP 200 on PINNED_AS_OF. A series or package that is missing was not found, not proven absent.
HISTORY = {
    "J721E": {
        "09_00_00": {"rtos": ("09_00_00_02",), "linux": ("09_00_00_08",), "qnx": ("09_00_00_03",)},
        "09_00_01": {"rtos": ("09_00_01_01",)},
        "09_01_00": {"rtos": ("09_01_00_06",), "linux": ("09_01_00_06",), "qnx": ("09_01_00_06",)},
        "09_02_00": {"rtos": ("09_02_00_05",), "linux": ("09_02_00_05",), "qnx": ("09_02_00_04",)},
        "10_00_00": {"rtos": ("10_00_00_05",), "linux": ("10_00_00_08",), "qnx": ("10_00_00_04",)},
        "10_01_00": {"rtos": ("10_01_00_04",), "linux": ("10_01_00_04",), "qnx": ("10_01_00_04",)},
        "11_00_00": {"rtos": ("11_00_00_06",), "linux": ("11_00_00_08",), "qnx": ("11_00_00_04",)},
        "11_01_00": {"rtos": ("11_01_00_04",), "linux": ("11_01_00_03",), "qnx": ("11_01_00_04",)},
        "11_02_00": {"rtos": ("11_02_00_06",), "linux": ("11_02_00_04",), "qnx": ("11_02_00_04",)},
        "11_02_01": {"rtos": ("11_02_01_03",), "linux": ("11_02_01_03",), "qnx": ("11_02_01_03",)},
        "11_02_02": {"rtos": ("11_02_02_04",), "linux": ("11_02_02_05",), "qnx": ("11_02_02_03",)},
    },
    "J721S2": {
        "09_00_00": {"rtos": ("09_00_00_02",), "linux": ("09_00_00_08",), "qnx": ("09_00_00_03",)},
        "09_00_01": {"rtos": ("09_00_01_01",), "linux": ("09_00_01_03",)},
        "09_01_00": {"rtos": ("09_01_00_06",), "linux": ("09_01_00_06",), "qnx": ("09_01_00_06",)},
        "09_02_00": {"rtos": ("09_02_00_05",), "linux": ("09_02_00_05",), "qnx": ("09_02_00_04",)},
        "10_00_00": {"rtos": ("10_00_00_05",), "linux": ("10_00_00_08",), "qnx": ("10_00_00_04",)},
        "10_01_00": {"rtos": ("10_01_00_04",), "linux": ("10_01_00_04",), "qnx": ("10_01_00_04",)},
        "11_00_00": {"rtos": ("11_00_00_06",), "linux": ("11_00_00_08",), "qnx": ("11_00_00_04",)},
        "11_01_00": {"rtos": ("11_01_00_04",), "linux": ("11_01_00_03",), "qnx": ("11_01_00_04",)},
        "11_01_01": {"rtos": ("11_01_01_01",)},
        "11_02_00": {"rtos": ("11_02_00_06",), "linux": ("11_02_00_04",), "qnx": ("11_02_00_04",)},
        "11_02_01": {"linux": ("11_02_01_03",), "qnx": ("11_02_01_03",)},
        "11_02_02": {"rtos": ("11_02_02_04",), "linux": ("11_02_02_05",), "qnx": ("11_02_02_03",)},
    },
    "J722S": {
        "09_02_00": {"rtos": ("09_02_00_05",), "linux": ("09_02_00_05",), "qnx": ("09_02_00_04",)},
        "10_00_00": {"rtos": ("10_00_00_05",), "linux": ("10_00_00_08",), "qnx": ("10_00_00_04",)},
        "10_01_00": {"rtos": ("10_01_00_04",), "linux": ("10_01_00_04",), "qnx": ("10_01_00_04",)},
        "11_00_00": {"rtos": ("11_00_00_06",), "linux": ("11_00_00_08",), "qnx": ("11_00_00_04",)},
        "11_01_00": {"rtos": ("11_01_00_04",), "linux": ("11_01_00_03",), "qnx": ("11_01_00_04",)},
        "11_02_00": {"rtos": ("11_02_00_10", "11_02_00_11"), "linux": ("11_02_00_06",), "qnx": ("11_02_00_04",)},
        "11_02_01": {"rtos": ("11_02_01_03",), "linux": ("11_02_01_03",), "qnx": ("11_02_01_03",)},
        "11_02_02": {"rtos": ("11_02_02_04",), "linux": ("11_02_02_05",), "qnx": ("11_02_02_03",)},
    },
    "J742S2": {
        "10_01_00": {"rtos": ("10_01_00_04",), "linux": ("10_01_00_04",), "qnx": ("10_01_00_04",)},
        "11_00_00": {"rtos": ("11_00_00_06",), "linux": ("11_00_00_08",), "qnx": ("11_00_00_04",)},
        "11_01_00": {"rtos": ("11_01_00_04",), "linux": ("11_01_00_03",), "qnx": ("11_01_00_04",)},
        "11_01_01": {"rtos": ("11_01_01_01",)},
        "11_02_00": {"rtos": ("11_02_00_06",), "linux": ("11_02_00_04",), "qnx": ("11_02_00_04",)},
        "11_02_01": {"rtos": ("11_02_01_03",), "linux": ("11_02_01_03",), "qnx": ("11_02_01_03",)},
        "11_02_02": {"rtos": ("11_02_02_04",), "linux": ("11_02_02_05",), "qnx": ("11_02_02_03",)},
    },
    "J784S4": {
        "09_00_00": {"rtos": ("09_00_00_02",), "linux": ("09_00_00_08",), "qnx": ("09_00_00_03",)},
        "09_00_01": {"rtos": ("09_00_01_01",)},
        "09_01_00": {"rtos": ("09_01_00_06",), "linux": ("09_01_00_06",), "qnx": ("09_01_00_06",)},
        "09_02_00": {"rtos": ("09_02_00_05",), "linux": ("09_02_00_05",), "qnx": ("09_02_00_02", "09_02_00_04")},
        "10_00_00": {"rtos": ("10_00_00_05",), "linux": ("10_00_00_08",), "qnx": ("10_00_00_04",)},
        "10_01_00": {"rtos": ("10_01_00_04",), "linux": ("10_01_00_05",), "qnx": ("10_01_00_04",)},
        "11_00_00": {"rtos": ("11_00_00_06",), "linux": ("11_00_00_08",), "qnx": ("11_00_00_04",)},
        "11_01_00": {"rtos": ("11_01_00_04",), "linux": ("11_01_00_03",), "qnx": ("11_01_00_04",)},
        "11_01_01": {"rtos": ("11_01_01_01",)},
        "11_02_00": {"rtos": ("11_02_00_06",), "linux": ("11_02_00_04",), "qnx": ("11_02_00_04",)},
        "11_02_01": {"rtos": ("11_02_01_03",), "linux": ("11_02_01_03",), "qnx": ("11_02_01_03",)},
        "11_02_02": {"rtos": ("11_02_02_04",), "linux": ("11_02_02_05",), "qnx": ("11_02_02_03",)},
    },
}
DOCS_NOT_FOUND = {
    ("J721E", "rtos", "11_02_02_03"), ("J721E", "rtos", "11_02_02_05"),
}
DOCS_VERIFIED = {(dev, pkg, ver) for dev, series in HISTORY.items()
                 for entry in series.values() for pkg, builds in entry.items() for ver in builds}
# Newest series that has hosted docs for each package.
RELEASE = {
    dev: {pkg: next((HISTORY[dev][ser][pkg][-1] for ser in sorted(HISTORY[dev], reverse=True)
                     if pkg in HISTORY[dev][ser]), None) for pkg in OSES}
    for dev in HISTORY
}

MAX_QUERY_CHARS = 300
MAX_RESULTS = 25
MAX_INDEX_BYTES = 40 * 1024 * 1024
MAX_PAGE_BYTES = 4 * 1024 * 1024
DEFAULT_PAGE_CHARS = 20000
MAX_PAGE_CHARS = 60000

_DEVICE_RE = re.compile(r"^[A-Za-z0-9]{4,10}$")
_VERSION_RE = re.compile(r"^\d{2}[_.]\d{2}[_.]\d{2}[_.]\d{2}$")
_PATH_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./\-]*$")
_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_TAG_RE = re.compile(r"<[^>]+>")
_ENTITIES = {"&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&nbsp;": " "}
_STOP = frozenset("a an and are as at be by for from how i in is it of on or the to what when where with".split())
_STEM = snowballstemmer.stemmer("english")


def clean_title(raw):
    """Titles in searchindex.js can carry markup, such as a span around the section number."""
    text = _TAG_RE.sub("", str(raw))
    for ent, ch in _ENTITIES.items():
        text = text.replace(ent, ch)
    return " ".join(text.split())


class DocsError(ValueError):
    """A user-facing problem: bad input, unknown variant, or a page that is not there."""


def check_device(device):
    if not isinstance(device, str) or not _DEVICE_RE.match(device):
        raise DocsError(f"invalid device {device!r}; use one of {', '.join(DEVICES)}")
    device = device.upper()
    if device not in DEVICES:
        raise DocsError(f"unsupported device {device!r}; use one of {', '.join(DEVICES)}")
    return device


def check_os(os_name):
    if not isinstance(os_name, str) or os_name.lower() not in OSES:
        raise DocsError(f"invalid os {os_name!r}; use one of {', '.join(OSES)}")
    return os_name.lower()


def check_version(version, device, os_name):
    """Return a 4-field version with underscores. None, '' or 'latest' mean the pinned one."""
    if version is None or str(version).strip().lower() in ("", "latest"):
        pinned = RELEASE[device][os_name]
        if pinned is None:
            raise DocsError(f"no pinned {os_name} version for {device}; pass version explicitly "
                            f"(see list_versions)")
        return pinned
    v = str(version).strip()
    if not _VERSION_RE.match(v):
        raise DocsError(f"invalid version {version!r}; use four fields such as 11_02_02_04")
    return v.replace(".", "_")


def check_query(query):
    if not isinstance(query, str) or not query.strip():
        raise DocsError("query is empty")
    if len(query) > MAX_QUERY_CHARS:
        raise DocsError(f"query is longer than {MAX_QUERY_CHARS} characters")
    return query.strip()


def check_path(path):
    """Validate a docs page path (a Sphinx docname, with or without .html)."""
    if not isinstance(path, str) or not path:
        raise DocsError("path is empty")
    if len(path) > 300:
        raise DocsError("path is longer than 300 characters")
    p = path.replace("\\", "/")
    if p.startswith("/") or not _PATH_RE.match(p) or ".." in p.split("/") or "//" in p:
        raise DocsError(f"invalid path {path!r}: use a relative docname such as "
                        "'developer_notes_ipc' or 'linux/Foundational_Components/...'")
    if p.endswith(".html"):
        p = p[:-5]
    if not p or p.endswith("/"):
        raise DocsError(f"invalid path {path!r}")
    return p


# The host folder is not always processor-sdk-<os>-<soc>; these are the folders checked by hand.
# Mirrors shared/ti-jacinto-sdk-skills/resolve-versions.py; tests/test_core.py checks both.
DOCS_HOST = {
    ("J721E", "rtos"): "processor-sdk-rtos-jacinto7",
    ("J721E", "linux"): "processor-sdk-linux-jacinto7",
    ("J721E", "qnx"): "processor-sdk-qnx-jacinto7",
    ("J742S2", "rtos"): "j742s2-processor-rtos-sdk",
    ("J742S2", "linux"): "j742s2-processor-linux-sdk",
    ("J742S2", "qnx"): "j742s2-processor-qnx-sdk",
}


def docs_root(device, os_name, version):
    """Directory URL that holds index.html and searchindex.js for one doc set."""
    soc = device.lower()
    folder = DOCS_HOST.get((device, os_name), f"processor-sdk-{os_name}-{soc}")
    base = f"{DOCS_BASE}/{folder}/{version}/exports/docs/"
    if os_name == "rtos":
        base += "psdk_rtos/docs/user_guide/"
    return base


def page_url(device, os_name, version, docname):
    return docs_root(device, os_name, version) + docname + ".html"


def index_url(device, os_name, version):
    return docs_root(device, os_name, version) + "searchindex.js"


def assert_allowed_url(url):
    """Refuse any URL that is not https on the docs host under the jacinto7 path."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.netloc != HOST or not u.path.startswith("/jacinto7/esd/"):
        raise DocsError(f"refusing to fetch {url!r}: only https://{HOST}/jacinto7/esd/ is allowed")
    if ".." in u.path.split("/") or u.query or u.fragment:
        raise DocsError(f"refusing to fetch {url!r}")
    return url


def docs_status(device, os_name, version):
    key = (device, os_name, version)
    if key in DOCS_VERIFIED:
        return "verified"
    if key in DOCS_NOT_FOUND:
        return "not_found"
    return "unverified"


def list_variants():
    rows = []
    for dev in DEVICES:
        for os_name in OSES:
            ver = RELEASE[dev][os_name]
            rows.append({
                "device": dev,
                "os": os_name,
                "pinned_version": ver,
                "docs_status": docs_status(dev, os_name, ver) if ver else "no_pinned_version",
                "root": docs_root(dev, os_name, ver) if ver else None,
            })
    return {"pinned_as_of": PINNED_AS_OF, "variants": rows}


def list_versions(device):
    device = check_device(device)
    tool = ("J742S2-PROCESSOR-SDK" if device == "J742S2" else f"PROCESSOR-SDK-{device}")
    return {
        "device": device,
        "pinned_as_of": PINNED_AS_OF,
        "pinned": RELEASE[device],
        "releases": {ser: {pkg: list(builds) for pkg, builds in entry.items()}
                     for ser, entry in sorted(HISTORY[device].items())},
        "note": ("'pinned' is the newest version seen per package; 'releases' lists every series with "
                 "hosted docs (9.x to 11.x), so an older release can be asked for by its version. "
                 f"Neither is a live list: confirm on https://www.ti.com/tool/{tool}. The RTOS, Linux and "
                 "QNX packages of a series share the first three fields; the last differs per package."),
    }


# --- searchindex.js -------------------------------------------------------------------------

_JS_KEY_RE = re.compile(r'("(?:[^"\\]|\\.)*")|([{,])\s*([A-Za-z0-9_$]+)\s*(?=:)')


def parse_searchindex(raw):
    """Parse the text of a Sphinx searchindex.js into the dict it passes to Search.setIndex."""
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else raw
    start = text.find("Search.setIndex(")
    if start < 0:
        raise DocsError("not a Sphinx searchindex.js (no Search.setIndex call)")
    body = text[start + len("Search.setIndex("):].rstrip()
    if body.endswith(";"):
        body = body[:-1].rstrip()
    if body.endswith(")"):
        body = body[:-1]
    try:
        data = json.loads(body)
    except ValueError:
        # Older Sphinx releases write a JavaScript object with bare keys. Strings are matched
        # first so that nothing inside them is rewritten.
        try:
            data = json.loads(_JS_KEY_RE.sub(lambda m: m[1] or f'{m[2]}"{m[3]}"', body))
        except ValueError as exc:
            raise DocsError(f"searchindex.js is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or "docnames" not in data:
        raise DocsError("searchindex.js has no docnames")
    return data


class Index:
    """A parsed doc set index with ranked keyword search."""

    def __init__(self, data):
        self.docnames = list(data["docnames"])
        self.titles = [clean_title(x) for x in (data.get("titles") or [""] * len(self.docnames))]
        self.terms = data.get("terms") or {}
        self.titleterms = data.get("titleterms") or {}
        self.alltitles = data.get("alltitles") or {}
        self._section_titles = {}
        for title, refs in self.alltitles.items():
            for ref in refs:
                if isinstance(ref, (list, tuple)) and ref and isinstance(ref[0], int):
                    self._section_titles.setdefault(ref[0], []).append(clean_title(title).lower())

    def __len__(self):
        return len(self.docnames)

    @staticmethod
    def _ids(value):
        if value is None:
            return ()
        if isinstance(value, int):
            return (value,)
        return tuple(v for v in value if isinstance(v, int))

    def _lookup(self, table, word, stem):
        """Doc ids for a word: exact or stem match, then prefix matches for longer words."""
        hits = {}
        for key in {word, stem}:
            for i in self._ids(table.get(key)):
                hits[i] = max(hits.get(i, 0.0), 1.0)
        if len(word) >= 3:
            for key, value in table.items():
                if key in (word, stem):
                    continue
                if key.startswith(word) or (stem and len(stem) >= 3 and key.startswith(stem)):
                    for i in self._ids(value):
                        hits[i] = max(hits.get(i, 0.0), 0.4)
        return hits

    def search(self, query, limit=10):
        words = [w for w in _TOKEN_RE.findall(query.lower()) if w not in _STOP]
        if not words:
            raise DocsError("query has no searchable words (only stop words or symbols)")
        limit = max(1, min(int(limit), MAX_RESULTS))
        scores = {}
        matched = {}
        for word in words:
            stem = _STEM.stemWord(word)
            per_doc = {}
            for i, w in self._lookup(self.titleterms, word, stem).items():
                per_doc[i] = per_doc.get(i, 0.0) + 6.0 * w
            for i, w in self._lookup(self.terms, word, stem).items():
                per_doc[i] = per_doc.get(i, 0.0) + 1.0 * w
            for i, titles in self._section_titles.items():
                if any(word in t for t in titles):
                    per_doc[i] = per_doc.get(i, 0.0) + 2.0
            for i, s in per_doc.items():
                if 0 <= i < len(self.docnames):
                    scores[i] = scores.get(i, 0.0) + s
                    matched.setdefault(i, set()).add(word)
        if len(set(words)) > 1:
            for i, got in matched.items():
                if len(got) == len(set(words)):
                    scores[i] += 8.0
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], self.docnames[kv[0]]))[:limit]
        return [{
            "path": self.docnames[i],
            "title": self.titles[i] if i < len(self.titles) else "",
            "score": round(s, 2),
            "matched": sorted(matched[i]),
        } for i, s in ranked]


class IndexCache:
    """Small in-memory LRU of parsed indexes, keyed by (device, os, version)."""

    def __init__(self, size=6):
        self.size = size
        self._data = OrderedDict()

    async def get(self, key, fetch):
        if key in self._data:
            self._data.move_to_end(key)
            return self._data[key]
        raw = await fetch(assert_allowed_url(index_url(*key)), MAX_INDEX_BYTES)
        index = Index(parse_searchindex(raw))
        self._data[key] = index
        while len(self._data) > self.size:
            self._data.popitem(last=False)
        return index


async def search(cache, fetch, query, device, os_name, version=None, max_results=10):
    query = check_query(query)
    device = check_device(device)
    os_name = check_os(os_name)
    version = check_version(version, device, os_name)
    try:
        index = await cache.get((device, os_name, version), fetch)
    except DocsError as exc:
        if "HTTP 404" in str(exc) and docs_status(device, os_name, version) == "verified":
            raise DocsError(f"{device} {os_name} {version} is hosted but has no search index (some older "
                            "releases do not); use jacinto_docs_read with a page name from the release "
                            "notes or the docs index instead") from exc
        raise
    results = index.search(query, max_results)
    for r in results:
        r["url"] = page_url(device, os_name, version, r["path"])
    return {
        "device": device, "os": os_name, "version": version,
        "docs_status": docs_status(device, os_name, version),
        "documents_indexed": len(index),
        "query": query,
        "results": results,
    }


# --- page text ------------------------------------------------------------------------------

def html_to_text(html):
    """Readable text of the main content of a Sphinx page, with tables kept as 'a | b' rows."""
    soup = BeautifulSoup(html, "html.parser")
    title = ""
    h1 = soup.find("h1")
    if h1:
        title = h1.get_text(" ", strip=True).replace("¶", "").strip()
    root = (soup.select_one('div[role="main"]') or soup.select_one("div.body")
            or soup.select_one("div.document") or soup.body or soup)
    for tag in root.select("script, style, nav, .headerlink, .sphinxsidebar"):
        tag.decompose()
    for table in root.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(" | ".join(cells))
        table.replace_with(NavigableString("\n" + "\n".join(rows) + "\n"))
    for pre in root.find_all("pre"):
        pre.replace_with(NavigableString("\n" + pre.get_text() + "\n"))
    text = root.get_text("\n")
    text = text.replace("¶", "")
    lines = [ln.rstrip() for ln in text.splitlines()]
    out, blank = [], 0
    for ln in lines:
        if ln.strip():
            out.append(ln.strip() if not ln.startswith(("    ", "\t")) else ln)
            blank = 0
        else:
            blank += 1
            if blank == 1 and out:
                out.append("")
    return title, "\n".join(out).strip()


async def read(fetch, path, device, os_name, version=None, offset=0, max_chars=DEFAULT_PAGE_CHARS):
    device = check_device(device)
    os_name = check_os(os_name)
    version = check_version(version, device, os_name)
    docname = check_path(path)
    offset = max(0, int(offset))
    max_chars = max(1000, min(int(max_chars), MAX_PAGE_CHARS))
    url = assert_allowed_url(page_url(device, os_name, version, docname))
    raw = await fetch(url, MAX_PAGE_BYTES)
    title, text = html_to_text(raw.decode("utf-8", errors="replace"))
    total = len(text)
    chunk = text[offset:offset + max_chars]
    end = offset + len(chunk)
    return {
        "device": device, "os": os_name, "version": version,
        "docs_status": docs_status(device, os_name, version),
        "path": docname, "url": url, "title": title,
        "offset": offset, "returned_chars": len(chunk), "total_chars": total,
        "truncated": end < total,
        "next_offset": end if end < total else None,
        "text": chunk,
    }
