---
name: ti-jacinto-serial-console
description: >
  Find the right host serial port for a Jacinto EVM, check that it can be opened and is not already
  in use, and capture boot or run output to a file without sending anything to the board. Use when the
  user asks which /dev/ttyUSB is the console, sees no output on boot, wants a boot log for diagnosis,
  or needs the console settings. Covers j721e, j721s2, j722s, j742s2 and j784s4 (ADAS image).
license: BSD-3-Clause
metadata:
  socs: "j721e,j721s2,j722s,j742s2,j784s4"
  tracks: "release,cicd,dev"
  hlos: "linux,qnx"
---

# Serial console for a Jacinto EVM

The EVM's main UART connector exposes a USB-UART bridge that shows up as **four** ports on the host.
Settings are 115200 baud, 8 data bits, no parity, 1 stop bit. The agent finds and reads ports. It does not
type into a console, change boot switches or power the board. Verified here: both scripts on this
host's real adapters (read-only listing) and on a pseudo-terminal in an offline test. No EVM was connected, so
capturing real boot output from a board was not exercised.

## When to use

- "Which /dev/ttyUSB is the EVM console?"
- No output on boot, or output on the wrong port.
- The user wants a boot log to give to `ti-jacinto-diagnostic` or `ti-jacinto-boot-flow`.

Not for logging in or running commands on the board; that is the user's terminal.

## Inputs

The SoC (the console port differs). Whether the board is powered and the USB cable is on the main UART
connector. Ask before the first capture on a board that is running something the user cares about.

## Steps

1. **List the ports** (never opens them):
   `python3 scripts/serial-ports.py --soc <soc>`
   It groups `/dev/serial/by-id` entries by USB serial number, orders each group by interface number, and
   marks the console port of a four-port group for the SoC. "Port N" is that order, **not** the
   `/dev/ttyUSBn` number, which depends on what else is plugged in. It also shows whether you can open each port
   and whether another process on this host already has it open. A group of four is an EVM bridge; a single
   or two-port device (a debug probe, an ESP, an XDS110) is something else. If two four-port groups
   exist, ask the user which cable goes to the EVM, or unplug and replug it and list again.
2. **Pick the port with the user**, and say which port of the four it is. If the user already named a port
   path (a `/dev` node, a udev link or a port from a terminal server), use it as given, even when step 1 lists
   nothing, and go to step 4. The Linux and RTOS A-core console
   is port 0 for j721e, j721s2, j742s2 and j784s4, and port 2 for j722s (EVM setup pages). The MCU-domain
   ports (port 0 is the Cortex-M4F on j784s4, j721s2 and j742s2, or the DMSC on j721e; port 1 is the MCU R5F)
   carry remote-core output; see `references/evm-boot.md`.
3. **If a port is in use**, name the program and let the user close it. Do not kill it and do not use
   `--force-busy` unless the user says to.
4. **Capture** a bounded time to a new file:
   `python3 scripts/serial-capture.py <port> <seconds> <new-file> [--baud 115200]`
   It opens the port read-only, never writes to it, refuses to overwrite a file, and creates the file mode 0600.
   Opening a USB-UART port can toggle the modem-control lines on some adapters; tell the user first if that could
   matter for their board. For a boot log, start the capture, then have the user power-cycle or reset the
   board, and use a time long enough for Linux to reach the login prompt.
5. **Read the file** and report what it shows. Quote the lines. A boot log that stops at the ROM, at SPL, at
   U-Boot or in the kernel points to different causes; see `ti-jacinto-boot-flow` and
   `ti-jacinto-diagnostic`. An empty file means nothing was printed: check the cable, the port number, the
   boot-mode switches (`references/evm-boot.md`) and the power.
6. **For an interactive session** the user runs their own terminal, for example `picocom -b 115200 <port>` or
   `minicom -D <port>`. Say which port and that the program must be closed before the next capture. Log in as
   `root` (no password) on the SDK Linux image (`references/evm-boot.md`).

## Remote-core logs

On the Linux image, `vision_apps_init.sh` starts `vx_app_arm_remote_log.out` in the background, which prints
remote-core log output on the Linux console. Remote cores that have their own UART also print on the MCU-domain
ports above; which core uses which port is per SoC and per build, so check the docs for your version before
telling the user to expect output there.

## SoC differences

| | j721e | j721s2 | j722s | j742s2 | j784s4 |
|---|---|---|---|---|---|
| A-core console | port 0 | port 0 | port 2 | port 0 | port 0 |
| MCU-domain port 0 | DMSC | Cortex-M4F | see docs | Cortex-M4F | Cortex-M4F |

## Verify

- `serial-ports.py` marks one port as the console and shows `read/write ok; free`.
- The capture file has bytes and shows a prompt or boot messages.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `no permission (join the 'dialout' group ...)` | User not in `dialout` | `sudo usermod -aG dialout $USER`, then log in again; ask first |
| `in use by <program>` | A terminal or script has the port open | Close it; only the user decides |
| No `/dev/serial/by-id` | No adapter, bad cable, or the main UART connector is not used | Check the cable, `lsusb`, `dmesg | tail` |
| Two four-port groups | Two boards or two bridges | Ask which; unplug and re-list |
| Output is garbage | Wrong baud rate | 115200 8N1 |
| Empty capture | Board off, wrong port, wrong boot mode, or output only at boot | Capture across a reset; check switches |
| Port numbers move between runs | `/dev/ttyUSBn` is assigned in plug order | Use the `by-id` path |

## Docs

EVM setup pages in the RTOS docs list the UART ports per EVM. Use the docs MCP
(`jacinto_docs_search`, then `jacinto_docs_read`) as set out in `references/mcp-usage.md`; that file also gives
the hosted URL patterns for when the MCP is not installed.
