---
name: ti-jacinto-deploy-sd
description: >
  Put a built Jacinto PSDK on an SD card and boot the EVM: partition and format the card,
  install the Linux boot and root file systems, copy the vision apps build and the test data,
  verify the card and describe the boot switches and serial console. DESTRUCTIVE: erases the
  card and rewrites files on it and in the local targetfs. Use when the user wants to flash or
  update an SD card for j721e, j721s2, j722s, j742s2 or j784s4 (ADAS image, Linux+RTOS).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux"
---

# Deploy the PSDK to an SD card

Everything here that writes is gated. The rules for every destructive step:

- Show the exact command and what it will change before running it.
- Wait for the user to type the device path back. Never choose the device for them.
- Never answer a script's prompt for the user, and never pipe `y` into it.
- Refuse a device that holds a mounted system or home file system, an internal disk, or an
  NVMe drive. A passing check is not consent.
- Do not flip boot switches or power the board. Describe the setting; the user does it.

Verified while writing this: the scripts were read in full; `make -n` dry runs of
`linux_fs_install_sd` on all five SoCs; the device checks against this host's block devices
(no SD card was inserted). Not done: formatting or writing any card, and booting an EVM.

## When to use

- First-time card, or the user wants to reflash it completely.
- Updating an already prepared card after a rebuild: skip section B (steps 3 to 7) and C, but still
  do steps 1, 2 and 8.

Not for QNX cards (`mk-qnx-card.sh` and `qnx_fs_install_sd` are separate; this skill is Linux
only), NFS boot, or eMMC/OSPI flashing. Build first with `ti-jacinto-sdk-build`.

## Inputs

`.claude/target-profile.yaml` for SoC and SDK path. `SOC` exported in lowercase,
`TISDK_IMAGE=adas`. Ask the user: which SoC board, and whether the silicon is HS (high
security). Do not guess HS; it decides whether `linux_fs_install_sd` copies the boot partition
(see "HS and the boot partition").

## Steps

### A. Prepare (read-only)

1. Confirm a build exists: `ls <sdk>/vision_apps/out`. If not, stop and use the build skill.
   Otherwise the install copies nothing and does not fail (its copy lines end in `|| true`).
2. Ask the user to insert the card and name the device. Show them `lsblk -d -o NAME,SIZE,MODEL,TRAN,RM,HOTPLUG`
   and let them pick. A card reader with no card shows `0B`. Never choose for them.

### B. Format the card (erases it; first time only)

3. `python3 scripts/sd-check.py <device> --for format` must end with `RESULT: checks passed`.
   It refuses partitions, NVMe, internal disks, anything mounted at `/`, `/home` and other
   system paths, 0-byte readers and read-only cards. Never override a FAIL. A warning on size
   or "cannot be confirmed" (an `mmcblk` device) means ask the user to confirm the model and size.
4. Unmount the card's partitions (`umount` each; `mk-linux-card.sh` refuses a mounted card).
5. State what `mk-linux-card.sh` does, from its source: writes 1 MiB of zeros to the start of
   the device, makes a new MBR with a 128 MiB FAT32 partition labelled `boot` (type `c`, bootable)
   and an ext4 partition labelled `root` taking the rest, and formats both. **All data on the
   card is lost.** Ask the user to type the device path back.
6. Ask the user to run it themselves, because it needs sudo and prompts for `y`:
   `sudo ./sdk_builder/scripts/mk-linux-card.sh <device>` (in Claude Code: type `! sudo ...`).
   Do not run it for them and never pipe `y` into it. The script's own default answer is `N`.
7. Ask the user to remove and reinsert the card so the partitions mount at `/media/$USER/boot`
   and `/media/$USER/root`.

### C. Install the Linux file systems (first time, or to reset a card)

8. `python3 scripts/sd-check.py <device> --for install` must pass: two partitions, `vfat`
   `boot` and `ext4` `root`, mounted at those paths.
9. Make sure `boot-adas-<soc>-evm.tar.gz` and `tisdk-adas-image-<soc>-evm.tar.xz` are in the SDK
   root (setup puts them there). Show the user what runs and ask:
   `cd <sdk-root> && bash ./sdk_builder/scripts/install_to_sd_card.sh`
   Run it as a normal user; it exits if run as root and calls sudo itself. It extracts the boot
   tarball into `boot`, extracts the root tarball with `sudo tar --same-owner` into `root`, then
   `chmod 777` on many directories on the card (a development convenience, not a hardened image).
   It reports a missing tarball or mount point with an `ERROR:` line and keeps going, so read
   its output instead of trusting the exit status.

### D. Install the build and the data

10. **Plan the copy** (dry run, changes nothing):
    `SOC=<soc> python3 scripts/sd-install-plan.py [HS=1]`
    Show the user its four groups. Point out three things it makes visible: it also deletes
    and refills `<sdk>/targetfs` on the host, it replaces `/tmp/tivision_apps_*` stage
    directories, and it lists any build output that is missing.
11. Ask, then run from `<sdk>/sdk_builder`: `make linux_fs_install_sd [HS=1] [PSDK_LINUX_PATH=<dir>]`
    - Pass `HS=1` on the command line if the silicon is HS. An environment `HS=1` is ignored
      (checked on this makefile).
    - Never pass an empty or computed `LINUX_SD_FS_ROOT_PATH`; the recipe runs `rm -rf` under it.
      The recipe also runs `mkdir -p` and `cp` under those paths, so with the card not mounted it
      would try to write to the host instead; run step 8 first.
    - `PSDK_LINUX_PATH` only matters with `BUILD_CPU_MCU1_0=yes`, which copies `tispl.bin` and
      `u-boot.img` from the Linux SDK. Its default points at a hardcoded version directory in
      `$HOME`; pass the real path.
12. Install the test data once (needed by most demos). The script has no shebang, so use bash;
    it accepts only names matching `*_data_set_*.tar.gz`:
    `bash ./sdk_builder/scripts/install_data_set_to_sd_card.sh <file>.tar.gz`
    Do the common set and the SoC set. Release names: `psdk_rtos_ti_data_set_<MM_mm_pp>.tar.gz`
    and `..._<soc>.tar.gz`. CICD ships the common set split in parts; see
    `references/version-rules.md`, rule 7, for joining and renaming. For the common set the script
    may also download an SRV car model from GitHub.
13. **Verify the card:** `bash scripts/sd-verify.sh`. It fails on a missing boot file, no demo
    executables, an empty firmware directory, or a path that is a plain directory instead of a
    mounted card. Missing test data is a warning.
14. `sync`, then ask the user to unmount both partitions and remove the card.

### E. Boot (the user does the hardware steps)

15. Give the user the SD boot switch settings for their SoC from `references/evm-boot.md` and let
    them set the switches, insert the card and power on. Do not claim to have set anything.
16. Serial: 115200 8N1 on the port listed in the same file. Log in as `root` (no password), then
    `cd /opt/vision_apps && source ./vision_apps_init.sh && ./run_app_tidl.sh` (needs a display).
    A demo that needs no display: `./run_app_c7x.sh`.

## HS and the boot partition

For SoCs where the makefile sets `HS=1`, and whenever `HS=1` is passed, `linux_fs_install_sd`
does not copy the boot partition. Checked with `make -n`: j722s and j742s2 derive `HS=1`
for the adas image, the other three derive `HS=0`. Boot files then come only from
`install_to_sd_card.sh` (step 9). The 11.02.02 docs tell HS users to add `HS=1`. Do not touch or
read signing keys; ask the user for the device type.

## SoC and track differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| `HS` the makefile derives (adas) | 0 | 0 | 1 | 1 | 0 |
| Boot partition copied by `linux_fs_install_sd` | yes | yes | no | no | yes |
| Linux serial port | port 0 | port 0 | port 2 | port 0 | port 0 |

The release and CICD scripts are the same files; only the data set naming differs.

## Verify

`sd-check.py` passes before each destructive step; `sd-verify.sh` ends with `sd-verify passed`;
on the board the login prompt reads `<soc>-evm login:` and a demo runs.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `sd-check`: size 0 | Reader with no card | Reinsert the card and rerun |
| `sd-check`: not removable | Internal disk selected | Stop; choose again with `lsblk` |
| `mk-linux-card.sh`: `Umount any partition` | Auto-mounted partitions | `umount` each partition |
| `mk-linux-card.sh`: `seems to be current main drive` | Wrong device | Stop; never retry with another guess |
| `install_to_sd_card.sh`: `/media/<user>/boot not found` | Card not auto-mounted | Reinsert, or mount the partitions at those paths |
| `Please run without sudo` | Ran as root | Run as a normal user |
| `ERROR: ... tar.xz not found` | Linux tarball not in the current directory | Run from the SDK root with the files present |
| `sd-verify`: no `*.out` executables | Build not copied (`|| true`) | Build, then repeat step 11 |
| Boot partition lacks new `tiboot3` after `make` | `HS=1` skips the boot copy | Use `install_to_sd_card.sh` for boot files |
| Board shows nothing on serial | Wrong port or switches | Check `references/evm-boot.md`, then try the other ports |
| j721e or j742s2 boot switches | Not in the docs checked here | Use the board guide; do not guess |

## Docs

Vision apps "Run Instructions" (`vision_apps/docs/user_guide/RUN_INSTRUCTIONS.html`) is the
reference for this flow; `evm_setup_<soc>.html` has the switches. Both are release docs; use
them as the nearest match for a CICD tree.

To look something up, use the docs MCP (`jacinto_docs_search`, then `jacinto_docs_read`) as set out in
`references/mcp-usage.md`; that file also gives the hosted URL patterns for when the MCP is not installed.
