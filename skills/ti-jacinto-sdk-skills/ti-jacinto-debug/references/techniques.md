# Debugging toolbox

General Linux and Jacinto techniques. Commands were not all run on a board by this skill; check each tool's
`--help` and the SoC's documentation before relying on an output. Reads are free; anything marked (write)
needs `permissions.target_write`.

## Where does it fail?

| Stage | Seen on | Look at |
|---|---|---|
| ROM, R5 SPL (`tiboot3.bin`), system firmware | UART only | Boot switches, the boot files and GP or HS variant (`ti-jacinto-boot-flow` if installed) |
| A-core SPL, TF-A, OP-TEE (`tispl.bin`), U-Boot | UART only | `debug-power.py ... cycle --capture`, `--stop-autoboot` to reach the U-Boot prompt |
| Kernel | UART, later `dmesg` | `cat /proc/cmdline`, `dmesg`, early console messages |
| Userspace, vision apps | SSH | Service logs, `./vx_app_arm_ipc.out`, `./vx_app_heap_stats.out` |
| Remote cores (R5F, C6x, C7x) | remote log, `/sys/class/remoteproc` | state, firmware link, trace buffer |

## Remote cores

- `grep . /sys/class/remoteproc/*/name /sys/class/remoteproc/*/state /sys/class/remoteproc/*/firmware`
- `ls -l /lib/firmware` and `readlink -f` the link: that is the file the core really runs. Secure devices may
  load a `.signed` copy; updating the unsigned file then changes nothing.
- Who started the core: a core started by U-Boot shows `attached`; one started by Linux shows `running`. The
  loader that loads a core is also who zero-fills and flushes its memory.
- Trace buffer, when the firmware has one: `cat /sys/kernel/debug/remoteproc/remoteproc0/trace0`.
- Remote core prints do not appear on the Linux UART. Start `vx_app_arm_remote_log.out` detached **before**
  the workload, into a file; it dies with the SSH session otherwise and old entries are overwritten.
- An exception dump can be cut off if the core dies inside its handler; keep the whole log, not the tail.
- Unmatched core sets: compare `BUILD_CPU_*`, IPC enable macros and the firmware links.

## Memory: map, coherency, corruption

- Compare the RTOS memory map (`app_mem_map.h`), the device tree reserved-memory that Linux booted
  (`/proc/device-tree/reserved-memory`, overlays in `uEnv.txt`) and `/proc/iomem`. A mismatch means Linux may
  use memory a core owns. Confirm which DTB and overlays the running kernel used.
- `devmem <addr> [width]` reads; with a value it writes (write). Read peripheral registers only after
  checking the module is powered and clocked (`k3conf show device`, `k3conf show clock`): an access to a dead
  module can hang the bus and the board. Take addresses from the TRM, memory map, `/proc/iomem` or symbols.
- Dumps: push `target-mem.py`, then `target-mem.py dump /tmp/jdebug/mem name:ADDR:SIZE`, pull the files.
- "When does it change?": `target-mem.py watch 60 0.25 name:ADDR:SIZE` prints each change with the uptime.
  Run it from the first SSH, before the application, to learn whether damage exists before any workload.
- `memdiff.py good.bin bad.bin --base ADDR` shows the differing 64-byte lines. Whole zeroed or stale lines
  suggest another writer or cache maintenance (for example a loader that zero-fills memory but does not
  write it back), not a wrong store by the owner core.
- Translation faults: `target-mem.py walk TABLE_BASE VA` (4 KB granule long descriptors: A72, C7x). Get the
  table base from the firmware symbols or TTBR; check the faulting address's entry, not just the first.
- Coherency: the A72 and the other cores are not always coherent. Ask who last wrote a line, who cleans or
  invalidates it, and whether the buffer is shared cacheable on both sides.
- Artifacts: `readelf -lW` (segments: `filesz` 0 means zero-filled at load), `readelf -sW` (symbols),
  `nm`, `objdump -dS` with the unstripped ELF of exactly the deployed build.

## IPC and hangs

- `./vx_app_arm_ipc.out` isolates which core fails to echo. Check its core is running and enabled.
- A hang: capture where each side is (`ps`, `/proc/<pid>/stack`, `cat /proc/interrupts` twice, remote log).
- Intermittent only after a cold boot points to initialisation, uninitialised memory or cache state; only after
  a warm reboot points to state that survives reset.

## Tracing the kernel (write)

`/sys/kernel/debug/dynamic_debug/control` for driver messages, `ftrace` (`/sys/kernel/tracing`), `perf`.
Enabling them changes the board and the timing: record that in the experiment.

## JTAG

If a probe is connected: attach without reset or run, confirm it is wired to this board (probe serial), and
capture PC, exception registers and the tables before anything restarts the core. Nothing here scripts JTAG;
use CCS or its DSS and record the steps by hand in `commands.md`.

## Timing, clocks, power

`k3conf show clock` and `show device`, `/sys/kernel/debug/clk/clk_summary`, thermal zones under
`/sys/class/thermal`. Compare the good and bad boot, not against expectation.
