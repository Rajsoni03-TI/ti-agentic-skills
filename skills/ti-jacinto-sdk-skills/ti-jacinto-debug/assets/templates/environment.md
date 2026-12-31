# Environment: {{ISSUE_TITLE}}

- Written: {{DATE}}
- Last checked: <date, and what was checked>

> The agent fills this in with the user before the first experiment and keeps it true. Do not write
> passwords, keys or tokens here: give the path of a key file, never its content. Settings the scripts
> read are in the block in section 1; everything else is for people.

## 1. Settings the scripts read

Keep the block valid: `key: value` lines, two-space indent, no lists. Leave a value empty when it is
not used. The `permissions` stay `false` until the user has said yes to that kind of action.

```yaml
target:
  soc: {{SOC}}
  evm: ""
ssh:
  host: ""                  # IP address or name of the board; never guessed
  user: root
  port: 22
  identity: ""              # path to a private key file, or empty
  connect_timeout: 10
  host_key_checking: relaxed   # relaxed = lab board that is reflashed often; strict = use ~/.ssh/known_hosts
  batch_mode: true          # true = never prompt for a password
uart:
  port: ""                  # /dev/serial/by-id/... (see serial-ports.py)
  baud: 115200
  prompt_kind: linux        # linux | uboot, what the console shows when we send text
relay:
  type: none                # none | command | http | dli
  on_cmd: ""                # command type: switches the board ON (run without a shell)
  off_cmd: ""               # command type: switches the board OFF
  status_cmd: ""            # command type: prints the relay state (optional)
  on_url: ""                # http type: URL called with GET to switch ON
  off_url: ""
  status_url: ""
  host: ""                  # dli type: address of the web power switch (REST API, digest login)
  outlet:                   # dli type: outlet number as printed on the switch
  user: ""                  # login name for http or dli
  password_env: ""          # NAME of an environment variable holding the password
  password_file: ""         # or a file whose first line is the password (keep it outside git)
  off_seconds: 5            # how long to stay off in a power cycle
  boot_wait_seconds: 120    # how long to watch the UART after power on
  max_cycles: 100           # most power cycles one trial may do
sdk:
  path: ""                  # SDK root, the folder with sdk_builder/
  flow: ""                  # release | cicd | dev
permissions:
  power_cycle: false        # may switch the relay on or off
  target_write: false       # may change the board: devmem writes, sysfs writes, reboot, module load, any command not known to be read-only
  host_build: false         # may run make or another build on this host
  host_write: false         # may change files on this host outside the debugging folder
```

## 2. Board

| Item | Value |
|---|---|
| EVM or board name and revision | |
| SoC and silicon revision (ES1.0, ES2.0 ...) and HS or GP | |
| Serial number or lab label | |
| Memory (DDR size) and other fitted options | |
| Who else uses this board | |

## 3. Boot mode and how it is set

Switch settings are set by the user, never by the agent. Write them as printed on the board.

| Item | Value |
|---|---|
| Boot mode in use (SD, eMMC, OSPI/xSPI, UART, no boot) | |
| Switch settings (for example `SW11[1-8] = 1000 0010`, `SW7[1-8] = 0000 0000`) | |
| Where the images come from (SD card label, eMMC, network) | |
| Last time the switches were checked | |

## 4. Software under test

| Item | Value |
|---|---|
| SDK flow and version (release series and package versions, CICD tag, or dev workarea manifest and revision) | |
| Linux or QNX | |
| Build host (OS, compiler versions) | |
| Image on the board (build tag from the boot partition's `version` file, firmware set) | |
| Local changes on top (repositories with uncommitted work) | |
| Known-good build to compare against | |
| Which files the board really loads (firmware links resolved with `readlink -f`, signed or not, who loads them: U-Boot or Linux) | |
| How a new build reaches the board (copy, sign, strip, card install) and where the old files are kept for rollback | |

## 5. Connection to the board

| Item | Value |
|---|---|
| Host to board network (same subnet, switch, direct cable) | |
| How the board gets its IP (DHCP, static) and how it was found | |
| SSH login method (key, empty root password, other) | |
| UART: which of the four ports, cable, adapter | |
| Anything else attached (display, camera, CAN, debugger) | |

## 6. Power and relay

| Item | Value |
|---|---|
| What the relay switches (the EVM supply, a USB hub port, a PDU outlet) | |
| Relay model and how it is controlled (USB, network, GPIO) | |
| Address, channel or outlet number | |
| The exact commands for on, off and status (also in the block above) | |
| Off time needed before the board really resets | |
| Time from power on to a login prompt on a good boot | |
| Is a hard power cut safe here (a card being written, an eMMC flash in progress) | |
| How the user cuts power by hand in an emergency | |

## 7. Debug and measurement tools

| Tool | Available? | Notes |
|---|---|---|
| `devmem` or `devmem2` on the board | | |
| `k3conf`, `i2cdetect`, `ethtool`, `perf`, `trace-cmd` | | |
| JTAG or CCS | | |
| Oscilloscope, logic analyser, current meter | | |

## 8. Baseline check

Filled in by the agent before the first experiment, with read-only commands.

| Check | Result | Evidence |
|---|---|---|
| Relay reports its state | | |
| UART shows output on a power cycle | | |
| SSH login works, `uname -a` | | |
| `target-diag.sh` baseline | | |
