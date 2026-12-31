#!/usr/bin/env bash
# Offline regression test for the three flows (release, cicd, dev) and for older releases: the version
# table in resolve-versions.py, flow detection in jacinto-env.sh and workarea-info.py. Fake trees only;
# no network and no real SDK. Run: bash tests/test_flows.sh
# shellcheck disable=SC2034  # rc and the paths are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
shared="$repo/shared/ti-jacinto-sdk-skills"
rv="$shared/resolve-versions.py"
env_sh="$shared/jacinto-env.sh"
wai="$shared/workarea-info.py"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0

expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
detect() { PSDK_PATH="$1" SOC="${2-j784s4}" JACINTO_TRACK="${3:-}" bash "$env_sh" 2>"$tmp/err.txt"; }

# --- release history ----------------------------------------------------------------------------
all="$(python3 "$rv" releases --soc j784s4 --all)"
for series in 09_00_00 09_02_00 10_01_00 11_02_02; do
    expect "j784s4 lists series $series" 'printf "%s\n" "$all" | grep -q "^j784s4  $series "'
done
expect "every series of a release shares MM_mm_pp across its packages" 'python3 - "$rv" <<PY
import importlib.util, sys
spec = importlib.util.spec_from_file_location("rv", sys.argv[1]); rv = importlib.util.module_from_spec(spec); spec.loader.exec_module(rv)
for soc, series in rv.HISTORY.items():
    for ser, entry in series.items():
        for pkg, builds in entry.items():
            for b in builds:
                assert b[:8] == ser, (soc, ser, pkg, b)
PY'
expect "j742s2 has no series before 10.1.0" '! python3 "$rv" releases --soc j742s2 --all | grep -q " 09_"'
expect "j722s starts at 9.2.0" '[ "$(python3 "$rv" releases --soc j722s --all | sed -n "3p" | cut -c9-16)" = "09_02_00" ]'
expect "newest series is the default" 'python3 "$rv" releases --soc j784s4 | grep -q "11_02_02_04"'
expect "--series accepts dots" 'python3 "$rv" releases --soc j784s4 --series 10.1.0 | grep -q "10_01_00_05"'
expect "an unknown series is refused" '! python3 "$rv" releases --soc j784s4 --series 08_06_00 2>/dev/null'
expect "older docs URL is verified" 'python3 "$rv" docs-url --soc j784s4 --os rtos --version 09_02_00_05 --json 2>/dev/null | grep -q "\"status\": \"verified\""'
expect "J721E older Linux docs use the jacinto7 host" 'python3 "$rv" docs-url --soc j721e --os linux --version 09_01_00_06 2>/dev/null | grep -q "processor-sdk-linux-jacinto7/09_01_00_06/"'
expect "a version never seen is unverified, not invented as verified" 'python3 "$rv" docs-url --soc j784s4 --os rtos --version 09_09_00_09 --json | grep -q "unverified"'

prof="$(python3 "$rv" profile --soc j784s4 --track release --series 09_02_00 --hlos qnx)"
expect "profile for an older series pins every package of it" 'printf "%s\n" "$prof" | grep -q "rtos: \"09_02_00_05\"" && printf "%s\n" "$prof" | grep -q "qnx: \"09_02_00_04\""'
expect "dev profile has no versions and a workarea block" 'python3 "$rv" profile --soc j784s4 --track dev --manifest m.xml --revision R1 | grep -q "manifest: \"m.xml\""'
expect "--manifest is refused outside the dev track" '! python3 "$rv" profile --soc j784s4 --track cicd --manifest m.xml 2>/dev/null'

# --- flow detection -------------------------------------------------------------------------------
rel="$tmp/ti-processor-sdk-rtos-j784s4-evm-09_02_00_05"
mkdir -p "$rel/sdk_builder" && touch "$rel/sdk_builder/Makefile"
cicd="$tmp/Processor-SDK-TDA"
mkdir -p "$cicd/sdk_builder" && touch "$cicd/sdk_builder/Makefile"
printf 'CICD_TAG="CICD.PSDK.ANALYTICS.13.00.00.01"\n' >"$cicd/setup.sh"
wa="$tmp/wa"
mkdir -p "$wa/.repo/manifests" "$wa/sdk_builder" "$wa/pdk"
touch "$wa/sdk_builder/Makefile" "$wa/.component_versions_j721s2_env"
printf '<manifest>\n  <include name="top.xml" />\n</manifest>\n' >"$wa/.repo/manifest.xml"
printf '<manifest>\n  <include name="base.xml" />\n</manifest>\n' >"$wa/.repo/manifests/top.xml"
printf '<manifest/>\n' >"$wa/.repo/manifests/base.xml"
printf 'sdk_builder\npdk\ngone\n' >"$wa/.repo/project.list"
git -C "$wa/.repo/manifests" init -q . && git -C "$wa/.repo/manifests" add . &&
    git -C "$wa/.repo/manifests" -c user.name=t -c user.email=t@example.com commit -q -m m &&
    git -C "$wa/.repo/manifests" tag BUILD.9.8.7

expect "an old release directory is a release whatever its series" '[ "$(detect "$rel" | sed -n "s/^JACINTO_TRACK=//p")" = "release" ] && detect "$rel" | grep -q "JACINTO_VERSION=09_02_00_05"'
expect "setup.sh with CICD_TAG is cicd whatever its series" 'detect "$cicd" | grep -q "JACINTO_TRACK=cicd"'
expect "a .repo folder is dev, and the manifest revision is the version" 'detect "$wa" | grep -q "JACINTO_TRACK=dev" && detect "$wa" | grep -q "JACINTO_VERSION=BUILD.9.8.7"'
expect "dev takes the SoC from the one .component_versions file" 'SOC="" detect "$wa" "" | grep -q "SOC=j721s2"'
expect "dev refuses to be called cicd" '! detect "$wa" j721s2 cicd && grep -q "do not mix flows" "$tmp/err.txt"'
expect "a cicd checkout refuses to be called dev" '! detect "$cicd" j784s4 dev && grep -q "do not mix flows" "$tmp/err.txt"'
cp -r "$cicd" "$tmp/both" && mkdir "$tmp/both/.repo"
expect ".repo wins over setup.sh" 'detect "$tmp/both" | grep -q "JACINTO_TRACK=dev"'
printf 'x\n' >"$wa/.component_versions_j784s4_env"
expect "two prepared SoCs are not guessed" '! SOC="" detect "$wa" "" && grep -q "SOC is not set" "$tmp/err.txt"'
rm "$wa/.component_versions_j784s4_env"

# --- workarea-info.py -----------------------------------------------------------------------------
mkdir -p "$wa/pdk" && git -C "$wa/pdk" init -q . && echo a >"$wa/pdk/f" && echo b >"$wa/pdk/g"
json="$(python3 "$wai" "$wa/pdk" --json)"
j() { printf '%s' "$json" | python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1]))" "$1"; }
expect "finds the root from a folder inside the workarea" '[ "$(j "d[\"root\"]")" = "$wa" ]'
expect "reads the top manifest and what it includes" '[ "$(j "d[\"manifest\"]")" = "top.xml" ] && [ "$(j "d[\"manifest_includes\"]")" = "[$(printf "'"'"'base.xml'"'"'")]" ]'
expect "reads the revision" '[ "$(j "d[\"revision\"]")" = "BUILD.9.8.7" ]'
expect "counts the repositories and names one missing on disk" '[ "$(j "d[\"projects\"]")" = "3" ] && [ "$(j "d[\"projects_missing_on_disk\"]")" = "[$(printf "'"'"'gone'"'"'")]" ]'
expect "reports a repository with local changes" '[ "$(j "d[\"local_changes\"][0][\"path\"]")" = "pdk" ] && [ "$(j "d[\"local_changes\"][0][\"entries\"]")" = "2" ]'
expect "lists the prepared SoC" '[ "$(j "d[\"socs_prepared\"]")" = "[$(printf "'"'"'j721s2'"'"'")]" ]'
expect "--no-status skips the per-repository check" '! python3 "$wai" "$wa" --no-status --json | grep -q local_changes'
expect "outside a workarea it exits 2 with a reason" 'python3 "$wai" "$tmp" 2>"$tmp/err.txt"; [ $? = 2 ] && grep -q "not a repo-tool workarea" "$tmp/err.txt"'
expect "it did not touch the repositories" '[ -z "$(find "$wa" -name "*.lock")" ]'

echo
echo "$fails failure(s)"
[ "$fails" -eq 0 ]
