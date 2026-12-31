#!/usr/bin/env python3
"""Resolve Jacinto PSDK versions and documentation URLs. Standard library only.

  releases   [--soc SOC] [--series S] [--all] [--json]   TI.com release versions (pinned table; --all = every series)
  cicd-tags  [--live] [--json]               Processor-SDK-TDA CICD tags, newest first
  cicd-assets --tag TAG [--soc SOC] [--json] assets of a CICD release, grouped, with sizes
  cicd-assets --tag TAG --soc SOC --plan DIR  print (never run) wget + SHA-256 commands
  docs-url   --soc SOC --os OS [--version V] hosted docs URL plus its known status
  profile    --soc SOC --track T --hlos H [--series S] [--tag TAG] [--psdk-path DIR]   target-profile.yaml

A release is a package set published on ti.com (any version series: 9.x, 10.x, 11.x and later ones).
CICD is the same software published as GitHub tags, and a dev workarea is a tree fetched with the repo
tool. The flow, not the version number, tells them apart.

The release table is pinned from the hosted docs found on HISTORY_AS_OF. Versions move, so
confirm against the ti.com tool page before relying on a value. Only 'cicd-tags --live' and
'cicd-assets' touch the network. cicd-tags falls back to the pinned list when GitHub cannot be
reached; cicd-assets has no offline fallback and says so.
"""
import argparse
import json
import os
import re
import shlex
import sys
import urllib.error
import urllib.request

SOCS = ("j721e", "j721s2", "j722s", "j742s2", "j784s4")
OSES = ("rtos", "linux", "qnx")
PINNED_AS_OF = "2026-12-05"
DOCS_BASE = "https://software-dl.ti.com/jacinto7/esd"
DOCS_TAIL = {
    "rtos": "exports/docs/psdk_rtos/docs/user_guide/index.html",
    "linux": "exports/docs/index.html",
    "qnx": "exports/docs/index.html",
}
# The docs host folder is not always processor-sdk-<os>-<soc>. These are the folders checked
# by hand; J721E uses the shared processor-sdk-<os>-jacinto7 folders and J742S2 uses j742s2-<...>.
DOCS_HOST = {
    ("j721e", "rtos"): "processor-sdk-rtos-jacinto7",
    ("j721e", "linux"): "processor-sdk-linux-jacinto7",
    ("j721e", "qnx"): "processor-sdk-qnx-jacinto7",
    ("j742s2", "rtos"): "j742s2-processor-rtos-sdk",
    ("j742s2", "linux"): "j742s2-processor-linux-sdk",
    ("j742s2", "qnx"): "j742s2-processor-qnx-sdk",
}
CICD_RELEASES_API = "https://api.github.com/repos/TexasInstruments/Processor-SDK-TDA/releases?per_page=100"
CICD_TAG_RE = re.compile(r"^CICD\.PSDK\.ANALYTICS\.\d+\.\d+\.\d+\.\d+$")
VERSION_RE = re.compile(r"^\d{2}_\d{2}_\d{2}_\d{2}$")

TOOL_PAGES = {
    "j721e": "https://www.ti.com/tool/PROCESSOR-SDK-J721E",
    "j721s2": "https://www.ti.com/tool/PROCESSOR-SDK-J721S2",
    "j722s": "https://www.ti.com/tool/PROCESSOR-SDK-J722S",
    "j742s2": "https://www.ti.com/tool/J742S2-PROCESSOR-SDK",
    "j784s4": "https://www.ti.com/tool/PROCESSOR-SDK-J784S4",
}
EVM = {
    "j721e": "J721EXSOMXEVM",
    "j721s2": "J721S2XSOMXEVM",
    "j722s": "J722SXH01EVM",
    "j742s2": None,
    "j784s4": "J784S4XEVM",
}

# C7x library variant per SoC, from CICD setup.sh (selects the mmalib_obj_<variant> asset).
C7X_VARIANT = {"j721e": "C7100", "j721s2": "C7120", "j742s2": "C7120", "j784s4": "C7120", "j722s": "C7524"}
CICD_API = "https://api.github.com/repos/TexasInstruments/Processor-SDK-TDA/releases/tags"
GROUP_ORDER = ("linux", "toolchain", "libs", "data", "docs", "linux-installer", "other")

# Releases published on ti.com, per SoC and series (MM_mm_pp), each with the package builds whose
# hosted docs answered HTTP 200 on HISTORY_AS_OF. All packages of a series share MM_mm_pp; the last
# field differs per package. Several builds of one package are listed oldest first. A missing entry means
# no hosted docs were found, not that the release never existed: confirm on the ti.com tool page.
# J721E docs live under the shared "jacinto7" host folders (see DOCS_HOST).
HISTORY_AS_OF = "2026-12-28"
HISTORY = {
    "j721e": {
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
    "j721s2": {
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
    "j722s": {
        "09_02_00": {"rtos": ("09_02_00_05",), "linux": ("09_02_00_05",), "qnx": ("09_02_00_04",)},
        "10_00_00": {"rtos": ("10_00_00_05",), "linux": ("10_00_00_08",), "qnx": ("10_00_00_04",)},
        "10_01_00": {"rtos": ("10_01_00_04",), "linux": ("10_01_00_04",), "qnx": ("10_01_00_04",)},
        "11_00_00": {"rtos": ("11_00_00_06",), "linux": ("11_00_00_08",), "qnx": ("11_00_00_04",)},
        "11_01_00": {"rtos": ("11_01_00_04",), "linux": ("11_01_00_03",), "qnx": ("11_01_00_04",)},
        "11_02_00": {"rtos": ("11_02_00_10", "11_02_00_11"), "linux": ("11_02_00_06",), "qnx": ("11_02_00_04",)},
        "11_02_01": {"rtos": ("11_02_01_03",), "linux": ("11_02_01_03",), "qnx": ("11_02_01_03",)},
        "11_02_02": {"rtos": ("11_02_02_04",), "linux": ("11_02_02_05",), "qnx": ("11_02_02_03",)},
    },
    "j742s2": {
        "10_01_00": {"rtos": ("10_01_00_04",), "linux": ("10_01_00_04",), "qnx": ("10_01_00_04",)},
        "11_00_00": {"rtos": ("11_00_00_06",), "linux": ("11_00_00_08",), "qnx": ("11_00_00_04",)},
        "11_01_00": {"rtos": ("11_01_00_04",), "linux": ("11_01_00_03",), "qnx": ("11_01_00_04",)},
        "11_01_01": {"rtos": ("11_01_01_01",)},
        "11_02_00": {"rtos": ("11_02_00_06",), "linux": ("11_02_00_04",), "qnx": ("11_02_00_04",)},
        "11_02_01": {"rtos": ("11_02_01_03",), "linux": ("11_02_01_03",), "qnx": ("11_02_01_03",)},
        "11_02_02": {"rtos": ("11_02_02_04",), "linux": ("11_02_02_05",), "qnx": ("11_02_02_03",)},
    },
    "j784s4": {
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


def latest_series(soc):
    return max(HISTORY[soc])


def pins_for(soc, series=None):
    """Package versions of one series, newest build of each; None for a package not found."""
    series = series or latest_series(soc)
    entry = HISTORY[soc].get(series, {})
    return {pkg: (entry[pkg][-1] if pkg in entry else None) for pkg in OSES}


# Newest series that has hosted docs for each package, so a package missing from the newest
# series (for example an RTOS-only patch release) still resolves.
RELEASE = {
    soc: {pkg: next((HISTORY[soc][ser][pkg][-1] for ser in sorted(HISTORY[soc], reverse=True)
                     if pkg in HISTORY[soc][ser]), None) for pkg in OSES}
    for soc in HISTORY
}

# (tag, date) newest first, from the Processor-SDK-TDA tags page.
CICD_TAGS = [
    ("CICD.PSDK.ANALYTICS.12.01.00.01", "2026-11-26"),
    ("CICD.PSDK.ANALYTICS.12.01.00.00", "2026-10-23"),
    ("CICD.PSDK.ANALYTICS.12.00.00.06", "2026-10-07"),
    ("CICD.PSDK.ANALYTICS.12.00.00.05", "2026-09-18"),
    ("CICD.PSDK.ANALYTICS.12.00.00.04", "2026-09-02"),
    ("CICD.PSDK.ANALYTICS.12.00.00.03", "2026-07-08"),
    ("CICD.PSDK.ANALYTICS.12.00.00.02", "2026-06-24"),
    ("CICD.PSDK.ANALYTICS.12.00.00.01", "2026-06-24"),
    ("CICD.PSDK.ANALYTICS.12.00.00.00", "2026-05-13"),
]

# Docs pages found (HTTP 200) are every build listed in HISTORY. Pages checked and not found (404):
DOCS_NOT_FOUND = {
    ("j721e", "rtos", "11_02_02_03"), ("j721e", "rtos", "11_02_02_05"),
}
DOCS_VERIFIED = {(soc, pkg, ver) for soc, series in HISTORY.items()
                 for entry in series.values() for pkg, builds in entry.items() for ver in builds}


def die(msg, code=2):
    print(f"resolve-versions: {msg}", file=sys.stderr)
    raise SystemExit(code)


def norm_series(value):
    """Return MM_mm_pp from '10_01_00', '10.1.0' or a four-field version."""
    parts = re.split(r"[._]", value.strip())
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        parts = parts[:3]
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return "_".join(f"{int(p):02d}" for p in parts)
    die(f"invalid series {value!r}; expected three fields such as 10_01_00 or 10.1.0")


def norm_version(value):
    version = value.strip().replace(".", "_")
    if not VERSION_RE.match(version):
        die(f"invalid version {value!r}; expected four fields such as 11_02_02_04")
    return version


def check_soc(soc):
    if soc not in SOCS:
        die(f"unsupported soc {soc!r}; choose one of: {', '.join(SOCS)}")
    return soc


def docs_url(soc, os_name, version=None):
    """Return a dict with url, version and status (verified, not_found or unverified)."""
    check_soc(soc)
    if os_name not in OSES:
        die(f"unsupported os {os_name!r}; choose one of: {', '.join(OSES)}")
    if version is None:
        version = RELEASE[soc][os_name]
        if version is None:
            die(f"no pinned {os_name} version for {soc}; pass --version (see {TOOL_PAGES[soc]})")
    version = norm_version(version)
    key = (soc, os_name, version)
    status = "verified" if key in DOCS_VERIFIED else "not_found" if key in DOCS_NOT_FOUND else "unverified"
    folder = DOCS_HOST.get((soc, os_name), f"processor-sdk-{os_name}-{soc}")
    url = f"{DOCS_BASE}/{folder}/{version}/{DOCS_TAIL[os_name]}"
    return {"soc": soc, "os": os_name, "version": version, "url": url, "status": status}


def fetch_json(url):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "ti-agentic-skills"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as resp:
        return json.load(resp)


def cicd_tags(live=False):
    """Return (source, [(tag, date)]) newest first."""
    if live:
        try:
            tags = []
            for rel in fetch_json(CICD_RELEASES_API):
                tag = rel.get("tag_name", "")
                if CICD_TAG_RE.match(tag) and not rel.get("draft"):
                    tags.append((tag, (rel.get("published_at") or "")[:10]))
            if tags:
                return "github", sorted(tags, key=lambda t: t[1], reverse=True)
            print("resolve-versions: GitHub returned no CICD releases; using pinned list", file=sys.stderr)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            print(f"resolve-versions: GitHub unreachable ({exc}); using pinned list", file=sys.stderr)
    return "pinned", list(CICD_TAGS)


def classify_asset(name, soc=None):
    """Return (group, relevant, fetched_by_setup_sh) for a CICD release asset name.

    With soc=None every asset is relevant and fetched_by_setup_sh is None (unknown).
    """
    def pick(group, applies, by_setup):
        if soc is None:
            return group, True, None
        return group, applies, by_setup and applies

    mentions_soc = soc is not None and soc in name
    mentions_other = soc is not None and any(s in name for s in SOCS if s != soc)
    if name.startswith(("tisdk-adas-image-", "boot-adas-")):
        return pick("linux", mentions_soc, True)
    if name.startswith("linux-devkit-"):
        return pick("toolchain", mentions_soc, True)
    if name.startswith("mmalib_obj_"):
        return pick("libs", soc is not None and f"_{C7X_VARIANT[soc]}_" in name, True)
    if name.startswith(("dsplib_c66x", "mathlib_c66x")):
        return pick("libs", soc == "j721e", True)
    if name.startswith("tidl_libs"):
        return pick("libs", True, True)
    if name.startswith("vhwa_c_models"):
        return pick("libs", True, False)
    if name.startswith("psdk_rtos_tidl_models_data_set_"):
        return pick("data", mentions_soc, False)
    if name.startswith("psdk_rtos_ti_data_set"):
        return pick("data", True, False)
    if name.startswith("processor-sdk-linux-") and "-docs" in name:
        return pick("docs", mentions_soc, False)
    if name.startswith("ti-processor-sdk-rtos-") and "docs_only" in name:
        return pick("docs", mentions_soc, False)
    if name.startswith("ti-processor-sdk-linux-adas-"):
        return pick("linux-installer", mentions_soc, False)
    return pick("other", not mentions_other, False)


def human_size(size):
    if size is None:
        return "?"
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GiB"


def normalize_assets(raw):
    out = []
    for item in raw:
        digest = item.get("digest") or ""
        out.append({
            "name": item["name"],
            "size": item.get("size"),
            "sha256": digest[len("sha256:"):] if digest.startswith("sha256:") else None,
            "url": item.get("browser_download_url"),
        })
    return out


def fetch_release_assets(tag):
    """Return the normalized assets of a CICD release. Network access; raises on failure."""
    if not CICD_TAG_RE.match(tag):
        die(f"invalid CICD tag {tag!r}")
    release = fetch_json(f"{CICD_API}/{tag}")
    assets, page = [], 1
    while True:
        chunk = fetch_json(f"{release['assets_url']}?per_page=100&page={page}")
        assets.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    return normalize_assets(assets)


def group_assets(assets, soc=None):
    """Annotate assets and return them ordered by group. With soc, drop other SoCs' assets."""
    rows = []
    for a in assets:
        group, relevant, by_setup = classify_asset(a["name"], soc)
        if relevant:
            rows.append({**a, "group": group, "fetched_by_setup_sh": by_setup})
    return sorted(rows, key=lambda r: (GROUP_ORDER.index(r["group"]), r["name"]))


def yaml_value(value):
    return "null" if value is None else str(value)


def yaml_path(value):
    """A JSON string is a valid YAML double-quoted scalar, so quotes and backslashes are safe."""
    if value is None:
        return "null"
    if "\n" in value or "\r" in value or "\0" in value:
        die("path contains a newline or NUL")
    return json.dumps(value, ensure_ascii=False)


def yaml_version(value):
    # Unquoted 11_02_02_04 is read as the integer 11020204 by YAML 1.1 parsers.
    return "null" if value is None else f'"{value}"'


def render_profile(soc, track, hlos, tag=None, psdk_path=None, series=None, manifest=None, revision=None):
    check_soc(soc)
    if track not in ("release", "cicd", "dev"):
        die("track must be release, cicd or dev")
    if series is not None and track != "release":
        die("--series applies to the release track only")
    if (manifest or revision) and track != "dev":
        die("--manifest and --revision apply to the dev track only")
    if hlos not in ("linux", "qnx"):
        die("hlos must be linux or qnx")
    notes = []
    versions = {"rtos": None, "linux": None, "qnx": None, "cicd_tag": None}
    docs = {"rtos": None, "linux": None, "qnx": None}
    if track == "release":
        if series is not None:
            series = norm_series(series)
            if series not in HISTORY[soc]:
                die(f"no hosted release {series} found for {soc}; known series: {', '.join(sorted(HISTORY[soc]))}")
        pins = pins_for(soc, series)
        notes.append(f"release series {series or latest_series(soc)}")
        # A QNX build still needs the Linux package for the rootfs and bootfs.
        wanted = ("rtos", "linux") if hlos == "linux" else ("rtos", "linux", "qnx")
        for pkg in wanted:
            versions[pkg] = pins[pkg]
            if pins[pkg] is None:
                notes.append(f"{pkg} version for {soc} is not pinned; read it from {TOOL_PAGES[soc]}")
                continue
            info = docs_url(soc, pkg, pins[pkg])
            docs[pkg] = info["url"]
            if info["status"] != "verified":
                notes.append(f"{pkg} docs URL status is {info['status']}")
    elif track == "cicd":
        if tag is not None and not CICD_TAG_RE.match(tag):
            die(f"invalid CICD tag {tag!r}")
        versions["cicd_tag"] = tag or CICD_TAGS[0][0]
        notes.append("CICD docs are not hosted; use the release's docs-only tarballs or 'make sdk_docs'")
    else:
        notes.append("dev flow: a workarea fetched with the repo tool; no package or tag is pinned")
        notes.append("read the manifest and revision with workarea-info.py in ti-jacinto-sdk-setup-dev")
    lines = [
        f"# Generated by resolve-versions.py from tables pinned on {HISTORY_AS_OF}. Confirm before use.",
        f"soc: {soc}",
        f"track: {track}",
        f"hlos: {hlos}",
        "image: adas",
        "versions:",
        *(f"  {k}: {yaml_version(v)}" for k, v in versions.items()),
        "paths:",
        *(f"  {k}: {yaml_path(psdk_path) if k == 'psdk_rtos' else 'null'}"
          for k in ("psdk_rtos", "psdk_linux", "psdk_qnx", "qnx_sdp")),
        "workarea:",
        f"  manifest: {yaml_path(manifest)}",
        f"  revision: {yaml_path(revision)}",
        "board:",
        f"  evm: {yaml_value(EVM[soc])}",
        "  serial:",
        "    main: null",
        "    mcu: null",
        "docs:",
        *(f"  {k}: {yaml_value(v)}" for k, v in docs.items()),
    ]
    lines += [f"# note: {n}" for n in notes]
    return "\n".join(lines) + "\n"


def cmd_releases(args):
    socs = [check_soc(args.soc)] if args.soc else list(SOCS)
    series = norm_series(args.series) if args.series else None
    rows = {}
    for s in socs:
        if series:
            if series not in HISTORY[s]:
                if args.soc:
                    die(f"no hosted release {series} found for {s}; known series: {', '.join(sorted(HISTORY[s]))}")
                continue
            rows[s] = {ser: {p: list(v) for p, v in e.items()} for ser, e in HISTORY[s].items() if ser == series}
        elif args.all:
            rows[s] = {ser: {p: list(v) for p, v in e.items()} for ser, e in sorted(HISTORY[s].items())}
        else:
            rows[s] = {latest_series(s): {p: [v] for p, v in pins_for(s).items() if v}}
    if args.json:
        print(json.dumps({"pinned_as_of": HISTORY_AS_OF, "releases": rows,
                          "tool_pages": {s: TOOL_PAGES[s] for s in rows}}, indent=2))
        return 0
    print(f"# TI.com releases with hosted docs, found {HISTORY_AS_OF}; '-' = none found")
    print(f"{'SoC':<8}{'Series':<10}{'RTOS':<24}{'Linux':<24}{'QNX':<24}")
    for s, by_series in rows.items():
        for ser, e in by_series.items():
            cells = ["/".join(e[p]) if p in e else "-" for p in OSES]
            print(f"{s:<8}{ser:<10}{cells[0]:<24}{cells[1]:<24}{cells[2]:<24}")
    return 0


def cmd_cicd_tags(args):
    source, tags = cicd_tags(args.live)
    if args.json:
        print(json.dumps({"source": source, "tags": [{"tag": t, "date": d} for t, d in tags]}, indent=2))
    else:
        print(f"# source: {source}")
        for tag, date in tags:
            print(f"{tag}  {date}")
    return 0


def fetch_plan(rows, dest):
    """Return shell lines that stage the assets setup.sh would fetch, with checksum checks.

    setup.sh skips a download when the file already exists, so staging a verified copy first
    means the executed devkit and the root filesystem are checked before use. The lines are
    printed for review; nothing is run here.
    """
    verify = shlex.quote(os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify-sha256.sh"))
    lines = ["# Review, then run from the Processor-SDK-TDA root. wget -c resumes a partial file.",
             f"mkdir -p {shlex.quote(os.path.join(dest, 'toolchain'))}"]
    skipped = []
    for r in rows:
        if not r["fetched_by_setup_sh"]:
            continue
        name = r["name"]
        stageable = r["group"] in ("linux", "toolchain") or name == "tidl_libs.tar.gz"
        if not stageable or not r.get("url"):
            skipped.append(name)
            continue
        folder = os.path.join(dest, "toolchain") if r["group"] == "toolchain" else dest
        path = os.path.join(folder, name)
        lines.append(f"wget -c -P {shlex.quote(folder)} {shlex.quote(r['url'])}")
        if r.get("sha256"):
            lines.append(f"{verify} {shlex.quote(path)} {r['sha256']}")
        else:
            lines.append(f"# no SHA-256 published for {name}; cannot verify")
    for name in skipped:
        lines.append(f"# setup.sh fetches {name} itself; it cannot be staged and checked first")
    return lines


def cmd_cicd_assets(args):
    if args.soc:
        check_soc(args.soc)
    try:
        assets = fetch_release_assets(args.tag)
    except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
        die(f"cannot list assets for {args.tag} ({exc}); there is no offline fallback, "
            "retry on a network that can reach api.github.com", code=1)
    rows = group_assets(assets, args.soc)
    if args.plan:
        if not args.soc:
            die("--plan needs --soc")
        print("\n".join(fetch_plan(rows, args.plan)))
        return 0
    if args.json:
        print(json.dumps({"tag": args.tag, "soc": args.soc, "assets": rows}, indent=2))
        return 0
    scope = args.soc or "all SoCs"
    print(f"# {args.tag} ({scope}); 'setup' = downloaded by setup.sh")
    group = None
    for r in rows:
        if r["group"] != group:
            group = r["group"]
            print(f"\n[{group}]")
        mark = {True: "setup", False: "", None: ""}[r["fetched_by_setup_sh"]]
        print(f"  {r['name']:<70} {human_size(r['size']):>10}  {mark}")
    parts = [r["name"] for r in rows if "_part_" in r["name"]]
    if parts:
        print("\nSplit files: download every *_part_NN of a name, then join in order with "
              "'cat <name>_part_* > <name>'.")
    return 0


def cmd_docs_url(args):
    info = docs_url(args.soc, args.os, args.version)
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        print(info["url"])
        print(f"status: {info['status']}", file=sys.stderr)
    return 0


def cmd_profile(args):
    sys.stdout.write(render_profile(args.soc, args.track, args.hlos, args.tag, args.psdk_path, args.series,
                                 args.manifest, args.revision))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("releases", help="pinned TI.com release versions (newest series unless --all or --series)")
    p.add_argument("--soc")
    p.add_argument("--series", help="one series such as 10_01_00 or 10.1.0")
    p.add_argument("--all", action="store_true", help="every series found, oldest first")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_releases)

    p = sub.add_parser("cicd-tags", help="Processor-SDK-TDA CICD tags")
    p.add_argument("--live", action="store_true", help="ask GitHub, fall back to the pinned list")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_cicd_tags)

    p = sub.add_parser("cicd-assets", help="assets of a CICD release (needs network)")
    p.add_argument("--tag", required=True)
    p.add_argument("--soc", help="only assets that apply to this SoC")
    p.add_argument("--json", action="store_true")
    p.add_argument("--plan", metavar="DIR", help="print wget and SHA-256 commands that stage the "
                   "setup.sh downloads into DIR (needs --soc)")
    p.set_defaults(func=cmd_cicd_assets)

    p = sub.add_parser("docs-url", help="hosted docs URL for a release package")
    p.add_argument("--soc", required=True)
    p.add_argument("--os", required=True, choices=OSES)
    p.add_argument("--version")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_docs_url)

    p = sub.add_parser("profile", help="print a target-profile.yaml")
    p.add_argument("--soc", required=True)
    p.add_argument("--track", required=True, choices=("release", "cicd", "dev"))
    p.add_argument("--hlos", default="linux", choices=("linux", "qnx"))
    p.add_argument("--series", help="release track: series such as 10_01_00 (default: the newest)")
    p.add_argument("--tag", help="CICD tag; defaults to the newest pinned tag")
    p.add_argument("--psdk-path", help="SDK root to record as paths.psdk_rtos")
    p.add_argument("--manifest", help="dev flow: manifest file of the workarea (workarea.manifest)")
    p.add_argument("--revision", help="dev flow: manifest revision, a tag or branch (workarea.revision)")
    p.set_defaults(func=cmd_profile)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
