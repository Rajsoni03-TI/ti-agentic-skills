"""Helpers shared by gen-sdk-facts.py and fw-plan.py; not a command.

Reads the SDK identity (jacinto-env.sh), the resolved build flags (show-config.sh) and the Linux
firmware link names (makefile_linux_arm.mak). Runs no build and writes nothing.
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEY_VALUE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
CPU_FLAG = re.compile(r"^BUILD_CPU_(\w+)=(\w*)$")

COPY_BLOCK = re.compile(r"#\s*copy remote firmware files for (\w+)")
FW_LINK = re.compile(r"\$\(LINUX_FIRMWARE_PREFIX\)-([A-Za-z0-9_-]+-fw)\s*$")
IMAGE_NAME = re.compile(r"\$\(eval IMAGE_NAME\s*:=\s*([^\s)]+)\)")


MEM_DEF = re.compile(r"^#define\s+(\w+)_(ADDR|SIZE)\s+\((0x[0-9A-Fa-f]+)u?\)")
MEM_MAP_CANDIDATES = [
    "platform/memory_map/{soc}/app_mem_map.h",
    "platform/rtos/{soc}/cores/mcu2_0/src/generated/app_mem_map.h",
    "vision_apps/platform/{soc}/rtos/app_mem_map.h",
    "targetfs/usr/include/processor_sdk/vision_apps/platform/{soc}/rtos/app_mem_map.h",
    "targetfs/usr/include/processor_sdk/platform/memory_map/{soc}/app_mem_map.h",
]


def parse_mem_header(path):
    """Return {NAME: {"ADDR": int, "SIZE": int}} from an app_mem_map.h."""
    regions = {}
    for line in Path(path).read_text(errors="replace").splitlines():
        match = MEM_DEF.match(line)
        if match:
            name, kind, value = match.groups()
            regions.setdefault(name, {})[kind] = int(value, 16)
    return regions


def find_mem_header(psdk, soc):
    """Return (path, dangling): the first existing header, else the first dangling link, else (None, None)."""
    psdk = Path(psdk)
    for pattern in MEM_MAP_CANDIDATES:
        path = psdk / pattern.format(soc=soc)
        if path.is_file():
            return path, None
    for pattern in MEM_MAP_CANDIDATES:
        path = psdk / pattern.format(soc=soc)
        if path.is_symlink():
            return None, path
    return None, None


def run(cmd, env):
    res = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    return res.returncode, res.stdout, res.stderr


def identity(env, tool="jacinto-sdk"):
    """Return (values, warning) from jacinto-env.sh, or exit with its message."""
    code, out, err = run(["bash", str(HERE / "jacinto-env.sh")], env)
    if code != 0:
        sys.exit(f"{tool}: " + (err.strip() or "jacinto-env.sh failed"))
    values = {}
    for line in out.splitlines():
        match = KEY_VALUE.match(line)
        if match:
            values[match.group(1)] = match.group(2)
    return values, err.strip()


def build_flags(env):
    """Return ({name: value}, "") from 'make sdk_show_config', or (None, reason)."""
    code, out, err = run(["bash", str(HERE / "show-config.sh")], env)
    if code != 0:
        return None, err.strip() or out.strip()
    flags = {}
    for line in out.splitlines():
        match = KEY_VALUE.match(line)
        if match:
            flags[match.group(1)] = match.group(2)
    return flags, ""


def firmware_prefix(soc):
    return "j7" if soc == "j721e" else soc


def firmware_links(psdk, soc):
    """Return ({core: (link name, image name)}, prefix); ({}, None) if the makefile is missing.

    The signed '-fw-sec' links are skipped. A core with no image line gets '-'.
    """
    path = Path(psdk) / "sdk_builder/makerules/makefile_linux_arm.mak"
    if not path.is_file():
        return {}, None
    prefix = firmware_prefix(soc)
    links = {}
    core = None
    image = None
    for line in path.read_text(errors="replace").splitlines():
        block = COPY_BLOCK.search(line)
        if block:
            core, image = block.group(1), None
            continue
        if core is None:
            continue
        name = IMAGE_NAME.search(line)
        if name:
            image = name.group(1)
            continue
        link = FW_LINK.search(line)
        if link and not link.group(1).endswith("-sec"):
            links.setdefault(core, (f"{prefix}-{link.group(1)}", image or "-"))
            core = None
    return links, prefix
