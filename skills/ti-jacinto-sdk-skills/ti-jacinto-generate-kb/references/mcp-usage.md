# Using the Jacinto SDK docs MCP

Use the `ti-jacinto-sdk-docs` MCP server when it is installed. Its tools are named
`jacinto_docs_list_variants`, `jacinto_docs_list_versions`, `jacinto_docs_search` and
`jacinto_docs_read`. If the tools are not available, fall back to the hosted URLs below, or ask
the user to paste the page. Do not guess documentation content from memory.

## Arguments

| Argument | Values | Take it from |
|---|---|---|
| `device` | `J721E`, `J721S2`, `J722S`, `J742S2`, `J784S4` | `soc` in `.claude/target-profile.yaml`, upper-cased |
| `os` | `rtos`, `linux`, `qnx` | The component the question is about, not the user's HLOS |
| `version` | four fields, such as `11_02_02_04` or `09_02_00_05`, or `latest` | `versions.rtos`, `versions.linux` or `versions.qnx` for that `os` |

The three packages of one release have different last fields (j784s4 at 11.02.02: RTOS
`11_02_02_04`, Linux `11_02_02_05`, QNX `11_02_02_03`). Pass the version that belongs to the `os`
you are searching. For an older release pass that release's version; do not rely on `latest`, which
means the newest pinned version and may be older than what ti.com lists now.

## Which doc set answers which question

| Question | `os` | Typical pages |
|---|---|---|
| Build flags, vision apps, TIOVX, TIDL, memory map, IPC design, ETHFW, bootloaders, EVM switches | `rtos` | `developer_notes_*`, `evm_setup_<soc>`, `getting_started_<soc>` |
| Kernel, device tree, U-Boot, remoteproc, SD card, Yocto, drivers | `linux` | `linux/Foundational_Components/...`, `linux/Overview/...` |
| QNX BSP, resource managers, QNX build steps | `qnx` | `getting_started_<soc>`, `build_steps_<soc>`, `developer_notes_*` |

Release notes are in the RTOS and QNX sets as `release_notes_<MM_mm_pp>_<soc>`, and for Linux under
`devices/J7_Family/linux/Release_Specific_Release_Notes`.

## How to ask

1. Search with a few specific words, not a sentence: `memory map`, `remoteproc boot`, `sd card`.
2. Read the top one or two results with the same `device`, `os` and `version`. A long page comes
   back in parts; pass `next_offset` as `offset` for the next part.
3. Quote or paraphrase what you read, and name the page (its `url`). If two pages disagree, say so.
4. If search returns nothing, change the words once, then say the docs were not found. Do not fill
   the gap from memory.

## Limits to keep in mind

- Hosted docs exist for ti.com releases only (any series from 9.x). For a CICD or dev tree, the docs
  you find are the nearest release, so say that.
- `docs_status` in a result tells you whether that URL was checked: `verified`, `unverified` or
  `not_found`. Every package build listed by `list_versions` is verified. J721E and J742S2 use
  different host folders from the other SoCs; the server handles that.
- Search covers titles and indexed words, not every sentence. A page can exist without matching.

## Without the MCP

Hosted page URL pattern (`resolve-versions.py docs-url --soc <soc> --os <os>`, in the select and setup
skills, prints it):

```
RTOS : https://software-dl.ti.com/jacinto7/esd/processor-sdk-rtos-<soc>/<ver>/exports/docs/psdk_rtos/docs/user_guide/<page>.html
Linux: https://software-dl.ti.com/jacinto7/esd/processor-sdk-linux-<soc>/<ver>/exports/docs/<path>.html
QNX  : https://software-dl.ti.com/jacinto7/esd/processor-sdk-qnx-<soc>/<ver>/exports/docs/<page>.html
```
