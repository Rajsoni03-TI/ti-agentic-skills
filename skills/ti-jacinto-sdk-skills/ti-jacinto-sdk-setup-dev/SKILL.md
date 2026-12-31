---
name: ti-jacinto-sdk-setup-dev
description: >
  Work in a Jacinto Processor SDK dev workarea: an existing folder, or a new one, fetched with the repo tool from
  a manifest into many component repositories (a .repo/ folder, sdk_builder/ and the components side by side).
  Reads the manifest, revision, repositories with local changes and the SoCs prepared, marks the workspace as the
  dev flow in the target profile, and explains which repo commands are safe. Use when the user has such a workarea,
  says "workarea", "repo sync" or "manifest", or a tree has .repo/ and no setup.sh. Not for TI.com packages (use
  ti-jacinto-sdk-setup-release) or a Processor-SDK-TDA git checkout (use ti-jacinto-sdk-setup-cicd). Covers j721e,
  j721s2, j722s, j742s2 and j784s4 (ADAS image).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "dev"
  hlos: "linux,qnx"
---

# Work in a Jacinto dev workarea

A dev workarea is not a release and not a CICD checkout. Many component repositories (the SDK builder,
PDK, TIOVX, vision apps, the TIDL pieces and others) sit in one folder, and the `repo` tool put them there
from a manifest. Nobody runs `setup.sh` or `setup_psdk_rtos.sh` to create it, and the version is the manifest's
revision, not a package number or a tag. The skills call this the **dev flow**.

## When to use

- The user has a workarea with a `.repo/` folder, or wants one created with the repo tool.
- The user installs these skills into an existing workarea. Mark that workspace as `track: dev`.
- `jacinto-env.sh` reports `JACINTO_TRACK=dev`.

A `ti-processor-sdk-rtos-<soc>-evm-<ver>` tree is a release; a `Processor-SDK-TDA` checkout with `CICD_TAG=` in
`setup.sh` is CICD. Do not use this skill on either. If `.repo/` and one of those markers are both present, the
workarea wins.

## Inputs

The workarea path (the folder that contains `.repo/`). A `soc` is optional: the workarea records the SoCs it was
prepared for in `.component_versions_<soc>_env`, and the skill takes the SoC from there when there is only one.
Ask when there are several. The ADAS image is the only supported image.

## Steps

1. **Read the workarea** (read-only, runs only `git`; add `--no-status` on a very large one):
   `python3 scripts/workarea-info.py <workarea>`
   It prints the manifest file and what it includes, the manifest branch and `git describe` revision, the
   number of component repositories, which repositories have local changes, the SoCs prepared, whether
   `sdk_builder/` is there, and whether anything has been built. Quote it; do not guess. If it exits with
   status 2 there is no `.repo/` above the path: this is not a dev workarea.
2. **Mark the flow.** If `.claude/target-profile.yaml` is missing, or says another track, and the user agrees:
   `python3 scripts/resolve-versions.py profile --soc <soc> --track dev --psdk-path <workarea>`
   Put the manifest and revision from step 1 into `workarea.manifest` and `workarea.revision`. Never switch a
   profile that says `release` or `cicd` to `dev` without asking: the tree is the thing that decides.
3. **Report local changes before anything that touches the tree.** Repositories listed under "Local changes" hold
   uncommitted work. Say so before a sync, a rebuild that cleans, or a checkout in those repositories.
4. **Pick the next skill from what the workarea can do.** Build: `ti-jacinto-sdk-build`. Firmware: 
   `ti-jacinto-firmware-build`. SD card: `ti-jacinto-deploy-sd`. Resolved configuration:
   `ti-jacinto-generate-kb`. If a skill is not installed, say what it would have done and use `sdk_builder/`
   documentation or ask.
5. **Fetching or updating repositories is the user's call.** `references/repo-commands.md` sorts the `repo`
   commands into read-only, changes-the-tree and never-run. Show the command, say what it changes (which
   repositories, network use) and wait for a yes. To create a new workarea you need the manifest URL, the
   branch and the manifest file from the user; never guess a URL.

## What differs from the other flows

| | Release | CICD | Dev workarea |
|---|---|---|---|
| Identity | directory name `ti-processor-sdk-rtos-<soc>-evm-<ver>` | `CICD_TAG=` in `setup.sh` | `.repo/` and the manifest revision |
| Created by | extracting packages, `setup_psdk_rtos.sh` | clone, checkout, `setup.sh` | `repo init` and `repo sync`, then the team's own preparation |
| Check with | `verify-setup.sh` | `verify-setup.sh` | `workarea-info.py`; `verify-setup.sh` may be used, but it expects the layout `setup.sh` produces |
| Code | read-only packages | one repository | many repositories; edit in place, commit per repository |
| Docs | hosted | docs-only tarballs | nearest release docs, or `make sdk_docs` |

## Verify

`workarea-info.py` shows a manifest, a revision and at least one SoC prepared, and `bash scripts/jacinto-env.sh`
run from the workarea prints `JACINTO_TRACK=dev` with `JACINTO_VERSION` equal to the revision.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `no .repo/ folder in or above` | The path is not inside a repo-tool workarea, or `.repo/` was removed | Check the path; a copied tree without `.repo/` is not detected as dev (set `JACINTO_TRACK=dev` only if the user confirms it is one) |
| `no .component_versions_<soc>_env` | The workarea was fetched but not prepared for a SoC | Ask how the team prepares it; do not run `setup.sh` here |
| Several SoCs prepared | One workarea serves more than one SoC | Ask which, and set `SOC` |
| `jacinto-env.sh` says the revision is `unknown` | `.repo/manifests` is not a git repository or has no commits | Report it; the tree is still usable |
| `make sdk_show_config` fails with `psdkqa/qnx/psdk_qnx_build.mk: No such file` | This workarea's flags default to `BUILD_QNX_MPU=yes` but the QNX package is not in it | Pass the override: `bash scripts/show-config.sh BUILD_QNX_MPU=no` (or the team's own setting); ask before changing any file |
| A repository is missing on disk | A sync did not finish, or a project was removed locally | Name it, and let the user decide whether to sync |

## Docs

The docs for a dev workarea are the nearest release's. Find out which release the manifest follows from its
branch or revision (ask the user if it does not say), state which release you used, and use the docs MCP as
set out in `references/mcp-usage.md`. `references/version-rules.md` has the three flows side by side.
