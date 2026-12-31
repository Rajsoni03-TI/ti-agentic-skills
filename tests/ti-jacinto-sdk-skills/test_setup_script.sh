#!/usr/bin/env bash
# Offline regression test for setup-jacinto-sdk.sh. Uses fake SDK trees and temp workspaces,
# never the network and never a real SDK. Run: bash tests/ti-jacinto-sdk-skills/test_setup_script.sh
# shellcheck disable=SC2034  # rc and the paths are read by the condition strings passed to expect
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
script="$repo/setup-jacinto-sdk.sh"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0

# expect NAME CONDITION: run CONDITION (a shell test string) and report its own status.
expect() {
    if eval "$2"; then printf 'PASS %s\n' "$1"; else printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); fi
}
run() { "$script" "$@" >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }
yget() { python3 -c "import sys,yaml; d=yaml.safe_load(open(sys.argv[1])); print(eval(sys.argv[2]))" "$@"; }

# Fake trees: a release RTOS tree and a CICD checkout.
rel="$tmp/it's \$x/ti-processor-sdk-rtos-j784s4-evm-11_02_02_04"
mkdir -p "$rel/sdk_builder"
touch "$rel/sdk_builder/Makefile"
cicd="$tmp/Processor-SDK-TDA"
mkdir -p "$cicd/sdk_builder"
touch "$cicd/sdk_builder/Makefile"
printf 'CICD_TAG="CICD.PSDK.ANALYTICS.12.01.00.01"\n' >"$cicd/setup.sh"

for bad in "" "--workspace $tmp/a" "--workspace $tmp/a --soc am62x" "--workspace $tmp/a --soc j784s4" \
    "--workspace $tmp/a --soc j784s4 --track foo" "--workspace $tmp/a --soc j784s4 --track release --tag CICD.PSDK.ANALYTICS.12.01.00.01" \
    "--workspace --soc j784s4" "--workspace $tmp/a --soc j784s4 --track release --hlos windows"; do
    # shellcheck disable=SC2086
    rc="$(run $bad)"
    expect "bad arguments exit 2 and write nothing: ${bad:-none}" '[ "$rc" = "2" ] && [ ! -e "$tmp/a" ]'
done

rc="$(run --workspace "$tmp/w1" --soc j784s4 --track release --no-mcp)"
expect "release workspace is created" '[ "$rc" = "0" ]'
expect "every skill is installed" '[ "$(ls "$tmp/w1/.claude/skills" | wc -l)" = "$(ls "$repo/skills/ti-jacinto-sdk-skills" | wc -l)" ]'
expect "release profile keeps the version a string" '[ "$(yget "$tmp/w1/.claude/target-profile.yaml" "d[\"versions\"][\"rtos\"]")" = "11_02_02_04" ]'
expect "--no-mcp writes no .mcp.json" '[ ! -e "$tmp/w1/.mcp.json" ]'

echo "# edited" >>"$tmp/w1/.claude/target-profile.yaml"
rc="$(run --workspace "$tmp/w1" --soc j784s4 --track release --no-mcp)"
expect "second run exits 0 and keeps the user's edited profile" '[ "$rc" = "0" ] && grep -q "# edited" "$tmp/w1/.claude/target-profile.yaml"'
rc="$(run --workspace "$tmp/w1" --soc j722s --track release --no-mcp --force)"
expect "--force replaces the profile" '[ "$rc" = "0" ] && [ "$(yget "$tmp/w1/.claude/target-profile.yaml" "d[\"soc\"]")" = "j722s" ]'
expect "--force backs up the old profile" 'grep -q "# edited" "$tmp/w1/.claude/target-profile.yaml.bak"'

# The regression: the SDK path must reach the profile, even with quotes and a dollar sign in it.
rc="$(run --workspace "$tmp/w2" --soc j784s4 --sdk "$rel" --no-mcp)"
expect "release SDK path with quotes and \$ lands in the profile" '[ "$rc" = "0" ] && [ "$(yget "$tmp/w2/.claude/target-profile.yaml" "d[\"paths\"][\"psdk_rtos\"]")" = "$rel" ]'
expect "track detected as release from the directory name" '[ "$(yget "$tmp/w2/.claude/target-profile.yaml" "d[\"track\"]")" = "release" ]'

rc="$(run --workspace "$tmp/w3" --soc j784s4 --sdk "$cicd" --no-mcp)"
expect "CICD path lands in the profile" '[ "$rc" = "0" ] && [ "$(yget "$tmp/w3/.claude/target-profile.yaml" "d[\"paths\"][\"psdk_rtos\"]")" = "$cicd" ]'
expect "CICD tag from setup.sh lands in the profile" '[ "$(yget "$tmp/w3/.claude/target-profile.yaml" "d[\"versions\"][\"cicd_tag\"]")" = "CICD.PSDK.ANALYTICS.12.01.00.01" ]'

rc="$(run --workspace "$tmp/w4" --soc j784s4 --track release --sdk "$cicd" --no-mcp)"
expect "release track on a CICD tree is refused before anything is written" '[ "$rc" = "2" ] && [ ! -e "$tmp/w4" ]'
rc="$(run --workspace "$tmp/w5" --soc j721e --sdk "$rel" --no-mcp)"
expect "SoC that disagrees with the SDK directory is refused, with a reason" '[ "$rc" = "2" ] && [ ! -e "$tmp/w5" ] && grep -q "do not mix SoCs" "$tmp/err.txt"'
rc="$(run --workspace "$tmp/w6" --soc j784s4 --sdk /tmp --no-mcp)"
expect "a directory that is not an SDK is refused" '[ "$rc" = "2" ]'
rc="$(run --workspace / --soc j784s4 --track release --no-mcp)"
expect "refuses / as a workspace" '[ "$rc" = "2" ]'
rc="$(run --workspace "$HOME" --soc j784s4 --track release --no-mcp)"
expect "refuses \$HOME as a workspace" '[ "$rc" = "2" ]'
expect "no temp files left behind" '[ -z "$(find "$tmp/w2/.claude" -maxdepth 1 -name ".profile.*")" ]'

# Workarea menu (no --workspace). Answers come on stdin, one per line.
menu() { printf '%s\n' "$@" | "$script" --no-mcp >"$tmp/out.txt" 2>"$tmp/err.txt"; echo $?; }
mk_cicd() { mkdir -p "$1/sdk_builder" && touch "$1/sdk_builder/Makefile" && printf 'CICD_TAG="CICD.PSDK.ANALYTICS.12.01.00.01"\n' >"$1/setup.sh"; }

# A repo-tool workarea: .repo/ with a manifest that includes a file, a git-tracked manifests repo, sdk_builder.
mk_wa() {
    mkdir -p "$1/.repo/manifests" "$1/sdk_builder" && touch "$1/sdk_builder/Makefile"
    printf '<manifest>\n  <include name="vision_apps_next.xml" />\n</manifest>\n' >"$1/.repo/manifest.xml"
    printf '<manifest/>\n' >"$1/.repo/manifests/vision_apps_next.xml"
    printf 'sdk_builder\n' >"$1/.repo/project.list"
    git -C "$1/.repo/manifests" init -q . && git -C "$1/.repo/manifests" add . &&
        git -C "$1/.repo/manifests" -c user.name=t -c user.email=t@example.com commit -q -m m &&
        git -C "$1/.repo/manifests" tag REV.1.2.3
    touch "$1/.component_versions_j784s4_env"
}

mk_wa "$tmp/dev1/wa"
mkdir -p "$tmp/dev1/.claude" && echo "# mine" >"$tmp/dev1/.claude/target-profile.yaml"
rc="$(menu 2 "$tmp/dev1" j784s4)"
expect "dev workarea finds the SDK in a subfolder and keeps its existing profile" '[ "$rc" = "0" ] && grep -q "found SDK tree $tmp/dev1/wa" "$tmp/err.txt" && grep -q "# mine" "$tmp/dev1/.claude/target-profile.yaml" && [ "$(ls "$tmp/dev1/.claude/skills" | wc -l)" -gt 0 ]'

mkdir -p "$tmp/dev2"
rc="$(menu 2 "$tmp/dev2" j784s4)"
expect "dev workarea with no SDK is marked as the dev flow without asking for a track" '[ "$rc" = "0" ] && [ "$(yget "$tmp/dev2/.claude/target-profile.yaml" "d[\"track\"]")" = "dev" ]'

rc="$(menu 2 "$tmp/nope" j784s4)"
expect "dev workarea that does not exist is refused and not created" '[ "$rc" = "2" ] && [ ! -e "$tmp/nope" ]'

mk_wa "$tmp/dev3/wa1"; mk_wa "$tmp/dev3/wa2"
rc="$(menu 2 "$tmp/dev3" 2 j784s4)"
expect "dev workarea with two SDK trees uses the one the user picks" '[ "$rc" = "0" ] && [ "$(yget "$tmp/dev3/.claude/target-profile.yaml" "d[\"paths\"][\"psdk_rtos\"]")" = "$tmp/dev3/wa2" ]'
expect "dev profile records the track, manifest and revision" '[ "$(yget "$tmp/dev3/.claude/target-profile.yaml" "d[\"track\"]")" = "dev" ] && [ "$(yget "$tmp/dev3/.claude/target-profile.yaml" "d[\"workarea\"][\"manifest\"]")" = "vision_apps_next.xml" ] && [ "$(yget "$tmp/dev3/.claude/target-profile.yaml" "d[\"workarea\"][\"revision\"]")" = "REV.1.2.3" ]'

mk_cicd "$tmp/dev4/psdk"
rc="$(menu 2 "$tmp/dev4" j784s4)"
expect "a CICD checkout inside a dev workarea folder is not marked dev" '[ "$rc" = "2" ] && grep -q "do not mix flows" "$tmp/err.txt" && [ ! -e "$tmp/dev4/.claude/target-profile.yaml" ]'

# Not the menu: running the script on an existing repo-tool workarea marks it dev too.
mk_wa "$tmp/wa5"
rc="$(run --workspace "$tmp/wa5" --soc j784s4 --no-mcp)"
expect "an existing repo-tool workarea is detected as the dev flow without --track or --sdk" '[ "$rc" = "0" ] && [ "$(yget "$tmp/wa5/.claude/target-profile.yaml" "d[\"track\"]")" = "dev" ] && [ "$(yget "$tmp/wa5/.claude/target-profile.yaml" "d[\"paths\"][\"psdk_rtos\"]")" = "$tmp/wa5" ]'
rc="$(run --workspace "$tmp/wa6" --soc j784s4 --sdk "$tmp/wa5" --no-mcp)"
expect "--sdk on a repo-tool workarea gives the dev flow" '[ "$rc" = "0" ] && [ "$(yget "$tmp/wa6/.claude/target-profile.yaml" "d[\"track\"]")" = "dev" ]'
rc="$(run --workspace "$tmp/wa7" --soc j784s4 --track release --sdk "$tmp/wa5" --no-mcp)"
expect "--track release on a repo-tool workarea is refused" '[ "$rc" = "2" ] && [ ! -e "$tmp/wa7" ] && grep -q "do not mix flows" "$tmp/err.txt"'
rc="$(run --workspace "$tmp/wa8" --soc j784s4 --track dev --sdk "$cicd" --no-mcp)"
expect "--track dev on a CICD checkout is refused" '[ "$rc" = "2" ] && [ ! -e "$tmp/wa8" ]'

# Older releases: the series is chosen with --series and every package keeps the series' MM_mm_pp.
rc="$(run --workspace "$tmp/old1" --soc j784s4 --track release --series 10_01_00 --no-mcp)"
expect "--series pins an older release" '[ "$rc" = "0" ] && [ "$(yget "$tmp/old1/.claude/target-profile.yaml" "d[\"versions\"][\"rtos\"]")" = "10_01_00_04" ] && [ "$(yget "$tmp/old1/.claude/target-profile.yaml" "d[\"versions\"][\"linux\"]")" = "10_01_00_05" ]'
rc="$(run --workspace "$tmp/old2" --soc j742s2 --track release --series 9.0.0 --no-mcp)"
expect "a series the SoC does not have is refused and writes no profile" '[ "$rc" = "2" ] && [ ! -e "$tmp/old2/.claude/target-profile.yaml" ]'
rc="$(run --workspace "$tmp/old3" --soc j784s4 --track cicd --series 10_01_00 --no-mcp)"
expect "--series on the cicd track is refused" '[ "$rc" = "2" ]'

printf '%s\n' 2 | "$script" --no-mcp --force >"$tmp/out.txt" 2>"$tmp/err.txt"; rc=$?
expect "--force is refused for a dev workarea" '[ "$rc" = "2" ] && grep -q "does not apply to a dev workarea" "$tmp/err.txt"'

rc="$(menu 1 "$tmp/fresh1" j784s4 release)"
expect "fresh workarea from the menu is created with the release track" '[ "$rc" = "0" ] && [ "$(yget "$tmp/fresh1/.claude/target-profile.yaml" "d[\"track\"]")" = "release" ]'
rc="$(menu 3)"
expect "an unknown menu choice is refused" '[ "$rc" = "2" ]'

if python3 -c 'import mcp, httpx, bs4, snowballstemmer' 2>/dev/null; then
    rc="$(HTTPS_PROXY=http://user:secret@proxy.example:80 run --workspace "$tmp/m1" --soc j784s4 --track release)"
    expect ".mcp.json is valid and points at server.py" '[ "$rc" = "0" ] && python3 -c "import json,sys; e=json.load(open(sys.argv[1]))[\"mcpServers\"][\"ti-jacinto-sdk-docs\"]; assert e[\"args\"][-1].endswith(\"server.py\")" "$tmp/m1/.mcp.json"'
    expect "proxy credentials are never written" '! grep -q secret "$tmp/m1/.mcp.json"'
    echo '{"mine": true}' >"$tmp/m1/.mcp.json"
    run --workspace "$tmp/m1" --soc j784s4 --track release >/dev/null
    expect "existing .mcp.json is left alone" 'grep -q "\"mine\"" "$tmp/m1/.mcp.json"'
else
    echo "SKIP MCP registration tests: python3 lacks the docs MCP dependencies"
fi

echo
echo "$fails failure(s)"
[ "$fails" -eq 0 ]
