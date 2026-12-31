---
name: ti-jacinto-sdk-select
description: >
  Choose the TI Jacinto Processor SDK flow (release published on ti.com, CICD published on github.com, or a dev
  workarea fetched with the repo tool), SoC, HLOS (Linux or QNX) and exact package versions for a new workspace,
  then write target-profile.yaml. Releases can be older ones (9.x, 10.x, 11.x series), so ask which series the
  user needs. Use first in a new workspace, or when the user asks which SDK or which version to use. Not for a
  checkout that already exists with the wrong tag; that is a setup problem for ti-jacinto-sdk-setup-cicd. Covers
  j721e, j721s2, j722s, j742s2 and j784s4 (ADAS image).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Select the Jacinto SDK flow and version

Jacinto software reaches a developer in one of three flows, and the flow is decided by where it was
published, not by the version number: **release** (ti.com), **cicd** (github.com) or **dev** (a workarea
fetched with the repo tool). Pick one per workspace and record it. Every other Jacinto skill reads the result.

## When to use

- A new workspace, or the user says "set up the SDK" without naming a flow or version.
- The user asks "which SDK version should I use", asks for an older release, or mixes release and CICD names.
- Versions in the workspace do not agree (RTOS and Linux from different series).

Not for installing the SDK: use `ti-jacinto-sdk-setup-release`, `ti-jacinto-sdk-setup-cicd` or
`ti-jacinto-sdk-setup-dev` (if not installed, give the steps from the setup docs).

## Inputs

Check `.claude/target-profile.yaml` first. If it exists and is complete, show it, confirm
it is still right, and stop. Otherwise collect, asking only for what is missing:

1. SoC: `j721e`, `j721s2`, `j722s`, `j742s2` or `j784s4`. Part numbers map to a SoC in
   `references/soc-matrix.md` (for example TDA4VM is `j721e`, TDA4VH is `j784s4`).
2. Need: production or customer program, a specific older release, latest features and fixes, or work in an
   existing multi-repository workarea.
3. HLOS: Linux or QNX. The RTOS package is needed either way.
4. Release flow: the series (for example 9.2.0, 10.1.0 or 11.2.2). Never move the user to a newer series on your own.

Refuse EdgeAI (`edgeai` image, SK-TDA4VM and similar boards). This repo covers the ADAS
image only.

## Steps

1. Decide the flow with the rules in `references/version-rules.md`:
   - Production, qualification, QNX, a need for hosted docs, or a named older release: **release** flow.
   - Latest features and fixes, early access, CI or upstream work: **cicd** flow.
   - A folder with `.repo/`, or the user says "workarea": **dev** flow.
   - If the user already has a directory, run `scripts/jacinto-env.sh` from it. It reports
     the flow it sees (`JACINTO_TRACK=release|cicd|dev`) and fails on a mixed or ambiguous tree.
2. Resolve versions. Do not guess them.
   - Release: `python3 scripts/resolve-versions.py releases --soc <soc> --all` lists every series with
     hosted docs (9.x to 11.x) and the RTOS, Linux and QNX versions of each; `--series 10_01_00` shows one.
     The first three fields (`MM_mm_pp`) match across the packages of a series; the last field differs. A
     `-` means no package of that kind was found for the series, so read it from the ti.com tool page for
     the SoC and ask the user to confirm. A SoC can lack a series (j742s2 starts at 10.1.0).
   - CICD: `python3 scripts/resolve-versions.py cicd-tags --live` lists tags newest
     first and falls back to a pinned list if GitHub is unreachable.
   - Dev: nothing to resolve. The manifest and its revision identify the tree; use `ti-jacinto-sdk-setup-dev`.
3. State the result in one short block (flow, SoC, HLOS, each version) and the reason
   for the flow. Ask for confirmation. Do not write any file in this step, even when the
   user gives the SoC and flow directly or asks for the file by name: the confirmation is
   a separate reply from the user.
4. Only after the user has confirmed in reply to step 3, write the profile:
   `mkdir -p .claude && python3 scripts/resolve-versions.py profile --soc <soc> --track <release|cicd|dev> --hlos <linux|qnx> [--series <MM_mm_pp>] [--tag <TAG>] > .claude/target-profile.yaml`
   Do not overwrite an existing profile without asking.
5. Show the docs URLs from the profile and the status notes at the end of the file. Say
   plainly when a URL is unverified or not found.
6. Suggest the next step: `ti-jacinto-sdk-setup-release`, `ti-jacinto-sdk-setup-cicd` or `ti-jacinto-sdk-setup-dev`.

## SoC and flow differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| RTOS base | PDK | PDK | MCU+ SDK | PDK | PDK |
| EVM | J721EXSOMXEVM | J721S2XSOMXEVM | J722SXH01EVM | not on ti.com page | J784S4XEVM |
| ti.com tool page | PROCESSOR-SDK-J721E | PROCESSOR-SDK-J721S2 | PROCESSOR-SDK-J722S | J742S2-PROCESSOR-SDK | PROCESSOR-SDK-J784S4 |
| First series with hosted docs | 9.0.0 | 9.0.0 | 9.2.0 | 10.1.0 | 9.0.0 |

CICD uses one repo for all five SoCs, selected with `SOC=`. A dev workarea is prepared per SoC.

## Verify

- `.claude/target-profile.yaml` parses as YAML and versions are quoted strings.
- Release: the three versions share `MM_mm_pp`. CICD: `cicd_tag` matches
  `CICD.PSDK.ANALYTICS.<MM>.<mm>.<pp>.<bb>`. Dev: `paths.psdk_rtos` is the workarea.
- After the SDK is installed, `bash scripts/jacinto-env.sh` run from the SDK directory
  prints the same flow, version and SoC as the profile.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Docs URL status `not_found` | That package version has no hosted docs at that path | Open the ti.com tool page for the SoC and use the version it lists |
| A package shows `-` for a series | No hosted docs found for that package in that series | Read it from the ti.com tool page and confirm with the user |
| `no hosted release <series> found for <soc>` | The SoC has no such series, or it is before 9.x | Pick a listed series, or check the ti.com tool page |
| User gives a CICD version (12.x) with release packages, or the reverse | Flows mixed | Pick one flow; do not combine packages across flows |
| User asks for EdgeAI or SK board | Out of scope | Explain scope; point to the TI EdgeAI SDK documentation |
| GitHub rate limit on `cicd-tags --live` | Unauthenticated API | Set `GITHUB_TOKEN` or use the pinned list |

## Docs

Hosted docs exist for releases only, for every series in the table above:
`python3 scripts/resolve-versions.py docs-url --soc <soc> --os <rtos|linux|qnx> [--version <ver>]`.
CICD docs are not hosted. Each CICD release attaches docs-only tarballs, and
`make sdk_docs` in `sdk_builder` builds them locally.

To look something up, use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in
`references/mcp-usage.md`; that file also gives the hosted URL patterns for when the MCP is not installed.
