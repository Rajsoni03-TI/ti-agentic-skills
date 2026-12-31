---
name: ti-jacinto-sdk-quick-start
description: >
  Identify and orient in an existing Jacinto Processor SDK tree: its flow (release from ti.com, CICD from
  github.com, or a dev workarea fetched with the repo tool), version and SoC, then point to the next skill. Use
  when the user asks what this SDK or tree is, what flow or version it is, or where to start, and before any task
  on a tree you have not seen. Not for checking that setup finished; use ti-jacinto-sdk-setup-cicd,
  ti-jacinto-sdk-setup-release or ti-jacinto-sdk-setup-dev for that. For a repo-tool workarea's manifest details, repositories with local changes or
  repo commands, use ti-jacinto-sdk-setup-dev. Read-only. Covers j721e, j721s2, j722s,
  j742s2 and j784s4 (ADAS image).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Orient in a Jacinto PSDK tree

Read-only. This skill reports what is on disk and what to do next; it changes nothing.

## When to use

- An SDK is already on disk and you do not know its track, version or state.
- The user asks what the SDK contains or where a component lives.
- Another skill needs the track and SoC and `.claude/target-profile.yaml` is missing.

No SDK on disk yet: use `ti-jacinto-sdk-select`, then a setup skill (if not installed, ask
the user for the SoC, track and versions).

## Inputs

An SDK root, meaning the directory that contains `sdk_builder/`. `SOC` must be set unless
the directory name carries it (`ti-processor-sdk-rtos-<soc>-evm-<ver>`). The ADAS image is
the only supported image.

## Steps

1. Run `SOC=<soc> bash scripts/sdk-summary.sh [<sdk-root>]` from the root or pass the path.
   It prints identity, components, setup state, build state, default build flags and one
   suggested next step.
2. Report the result in a few lines: track, version, SoC, setup done or not, built or not.
   Quote the tool's output rather than guessing. Call out any warning, for example a
   CICD checkout that is not at the tag `setup.sh` names.
3. If `.claude/target-profile.yaml` is missing and the user agrees, write it from the facts
   found, using `python3 scripts/resolve-versions.py profile --soc <soc> --track <track> --hlos <linux|qnx> [--tag <TAG>]`
   and fill in `paths`. For a release tree, confirm the Linux and QNX versions with the user,
   because the summary only sees the RTOS package.
4. Name the next skill from the "Next" line, and say which are not installed.
5. For component questions use `references/components.md`.

## SoC and track differences

| | Release tree (ti.com, any series) | CICD checkout (github.com) | Dev workarea (repo tool) |
|---|---|---|---|
| Directory | `ti-processor-sdk-rtos-<soc>-evm-<ver>` | `Processor-SDK-TDA`, a git checkout | any name, with a `.repo/` folder |
| Version source | directory name | `CICD_TAG=` in `setup.sh` and the git tag | manifest revision (`git describe` in `.repo/manifests`) |
| RTOS base | `pdk_<soc>_*` (j722s: `mcu_plus_sdk`) | `pdk/` or `mcu_plus_sdk/` | `pdk/` or `mcu_plus_sdk/` |
| Docs | hosted per version | not hosted; docs-only tarballs on the release | nearest release; `make sdk_docs` |

The version series does not decide the flow: a release can be 9.x, 10.x or 11.x today and 12.x later.
`.repo/` makes it a dev workarea, a `setup.sh` with `CICD_TAG=` makes it CICD, and a versioned
directory name makes it a release.

## Verify

The summary names a track that matches how the tree was obtained, the SoC matches the board
the user means, and "Setup state" matches what you can see with `ls`.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `no PSDK found` | Not inside an SDK tree | Pass the SDK root, or set `PSDK_PATH` |
| `SOC is not set` | CICD trees and workareas with several SoCs do not carry the SoC | `export SOC=<soc>`; ask the user if unclear |
| `cannot tell the flow` | Renamed directory, no `.repo/`, no `CICD_TAG=` | Set `JACINTO_TRACK=release`, `cicd` or `dev` after checking the tree with the user |
| Default flags show several lines | The flag depends on SoC | Read the conditional block in `sdk_builder/build_flags.mak` for the user's SoC |
| `checkout is not at tag` | HEAD differs from the tag `setup.sh` names | See `ti-jacinto-sdk-setup-cicd`; do not run `setup.sh` as is |

## Docs

Get the hosted docs URL for a release: `python3 scripts/resolve-versions.py docs-url --soc <soc> --os rtos`.
Release docs (RTOS, Linux and QNX) are the reference for any flow; label any use of
them for a CICD tree or a dev workarea as the nearest release, not an exact match.

To look something up, use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in
`references/mcp-usage.md`; that file also gives the hosted URL patterns for when the MCP is not installed.
