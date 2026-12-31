---
name: ti-jacinto-tiovx-kernel
description: >
  Add or debug a TIOVX user kernel in the Jacinto Processor SDK: the host and target source pair, the
  name macro and parameter indices, node creation, target registration, and the build, app_init and link
  entries that wire it in for a SoC. Includes a read-only wiring checker that names the missing link. Use
  when the user wants a custom OpenVX kernel on C7x, C6x or an R5F, or a kernel is not found at run time.
  Covers j721e, j721s2, j722s, j742s2 and j784s4 (ADAS image).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# TIOVX user kernel

A kernel in this SDK is a **host** half (declares the OpenVX user kernel, validates its parameters, creates
the node) and a **target** half (runs on a remote core and is registered there). Both are wired through
makefiles and `app_init.c`. Verified here: the layout and wiring of the existing `img_add` kernel in the
CICD 12.01.00.00 checkout, and `scripts/kernel-wiring.py` on that kernel for all five SoCs and on fake trees
with each link removed in turn. No new kernel was built or run, and the OpenVX and TIOVX API itself is not
documented here; use the docs MCP for that.

## When to use

- The user wants a new OpenVX kernel that runs on C7x, C6x or an R5F.
- A kernel fails at run time with "kernel not found" or the node never executes.
- The user asks how `img_add` (or another kernel) is put together.

Not for TIDL models (`ti-jacinto-tidl-deploy`), for changing the memory map (`ti-jacinto-memory-map`) or for
building the whole SDK (`ti-jacinto-sdk-build`).

## Inputs

The module the kernel belongs to (`img_proc`, `stereo`, `srv`, `sample`, `common`, `fileio` under
`app_kernels/kernels/`), the target core, the kernel's parameters, and the SoCs it must run on.

## Steps

1. **Read a working example first.** `python3 scripts/kernel-wiring.py --list --psdk-path <sdk> --soc <soc>`
   lists the kernel names per module. `img_add` is the smallest complete C7x example:
   `include/TI/tivx_img_proc_kernels.h` (name macro and parameter indices), `host/tivx_img_add.c` and `.h`
   (register, validate, node), `host/tivx_img_proc_node_api.c` (node creation helper),
   `target/c7x/add_img/vx_img_add_target.c` (the process function), and the register function in
   `target/c7x/add_img/vx_kernels_img_proc_target.c`.
2. **Check the wiring of that example,** then of yours as you add files:
   `python3 scripts/kernel-wiring.py <kernel> --psdk-path <sdk> --soc <soc>`
   It checks nine links and names the missing one: name macro, host source, target source, host `concerto.mak`,
   target `concerto.mak` (library name), node creation function, target register function, the SoC's
   `app_init.c` call, and the `SYS_STATIC_LIBS` entry in `platform/rtos/<soc>/concerto_c7x_inc.mak`. It searches
   text only, so a pass means the references exist, not that the kernel builds.
3. **Add the files in the same shape.** Name macro `TIVX_<CORE>_KERNEL_<NAME>_NAME "com.ti.<module>.<core>.<name>"`
   and the parameter index and count macros in the module's `include/TI/*kernels.h`; host source with the
   validate callback and `vxAddUserKernel`; the target source with create, process, delete and control callbacks and
   the register and unregister functions; a `concerto.mak` beside each (`TARGET := <library>`,
   `TARGETTYPE := library`, `include $(PRELUDE)` ... `include $(FINALE)`). The host side of `img_add` pins the
   kernel to a core with `tivxAddKernelTarget(kernel, TIVX_TARGET_DSP_C7_1)`.
4. **Register it.** The host's load function (`tivxImgProcLoadKernels`) calls `vxLoadKernels`; the target's
   register function is called from each platform's `app_init.c` under the right core guard. For `img_add` that is
   `tivxRegisterImgProcTargetAddImageC7xKernels()` inside `#ifdef CPU_c7x_1` for the SoCs that have it. A kernel
   that is registered on the wrong core, or on a core that is not enabled, is "not found" at run time.
5. **Link it** by adding the library to `SYS_STATIC_LIBS` in the SoC's `concerto_c7x_inc.mak` (or the equivalent
   file for the core) for every SoC that needs it. In this tree, `tda54` has that line commented out; check each
   SoC you support instead of assuming.
6. **Build and test** only after the user confirms (`ti-jacinto-sdk-build`; `make app_kernels` builds the host
   side; the target side needs the RTOS build). To exercise a kernel, a graph needs a node-creation call and an
   application; `vision_apps/apps/basic_demos/app_c7x_kernel/main.c` loads the img_proc kernels with
   `tivxImgProcLoadKernels` and builds a small graph around `img_add`.
7. **Report** the checker output, what you added, what you did not build, and which SoCs you checked.

## What can go wrong

| Symptom | Likely cause | Fix |
|---|---|---|
| Node creation returns an error or the kernel name is not found | Host not loaded, or target not registered on that core | Check steps 4 and the checker's `app_init` line |
| Link error for the register function | Library not in `SYS_STATIC_LIBS` for that SoC | Add it to that SoC's `concerto_c7x_inc.mak` |
| Builds on one SoC, "not found" on another | Wiring done for one platform only | Run the checker per SoC |
| Graph verifies but the node never runs | Target core not enabled (`BUILD_CPU_*`) or kernel pinned to another core | `ti-jacinto-generate-kb` shows enabled cores |
| Mismatch between host parameter count and target | Index or count macro disagrees | Compare the macros in the include header with both sides |
| Works in PC emulation, fails on target | x86 build uses a different path (`app_init_vdk.c`) | Wire the target path separately; the checker covers the target path |

## SoC differences

The checker reports per SoC. `img_add` is in `SYS_STATIC_LIBS` for j721e, j721s2, j722s, j742s2 and j784s4 in the
CICD checkout, and is registered on `c7x_1` in those SoCs' `app_init.c`. Only j721e has C66x cores in `platform/rtos/*/cores`,
yet j721s2 and j722s also link `vx_target_kernels_img_proc_c6x` into their C7x image, so a library name in
`SYS_STATIC_LIBS` does not by itself mean a core of that type exists. A kernel for a core that a SoC does not
have cannot run there.

## Verify

- `kernel-wiring.py` prints `All links found` for every SoC the kernel is meant for.
- The build succeeds and the demo or test graph verifies and runs (not covered here).

## Docs

Use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md` for the
TIOVX user guide, kernel and node API pages and the "how to add a kernel" tutorial for your release; that file also
gives the hosted URL patterns for when the MCP is not installed.
