# Getting at the board: SSH, UART, relay

Fill these into the settings block of `environment.md`. Ask the user; do not scan the network or guess.

## SSH

- `ssh.host` is the board's address (from the user, the UART login `ip addr`, or the DHCP server).
- The PSDK filesystem commonly allows `root` without a password, which the scripts use with `batch_mode: true`.
  For key login set `ssh.identity` to the private key path. Passwords are not supported: set up a key.
- `host_key_checking: relaxed` ignores host keys, because a reflashed lab board changes them. On a shared or
  untrusted network use `strict`.
- Long commands: the scripts time out (`--timeout`, default 90 s for the board). Start long workloads in a
  trial spec, which detaches them, instead of holding SSH open.

## UART

- `python3 scripts/serial-ports.py --soc <soc>` lists the EVM's four ports by id and marks the console. Put
  the `/dev/serial/by-id/...` path in `uart.port`; `/dev/ttyUSBn` numbers change.
- 115200 8N1. The user may need to be in the `dialout` group; ask them to fix that, do not use sudo.
- Close other serial programs first (the scripts refuse a busy port). Opening a port can toggle DTR and RTS
  on some adapters; tell the user before the first capture on a board that is doing something they care about.

## Relay (power switch)

A relay is optional. Without one, ask the user to switch power and note it in `commands.md`. Confirm with the
user **which outlet feeds this board**; switching the wrong one can cut someone else's hardware.

| Type | Settings | Examples of what it drives |
|---|---|---|
| `command` | `on_cmd`, `off_cmd`, optional `status_cmd` | a USB relay or hub tool (`usbrelay`, `uhubctl`), a vendor CLI, your own script |
| `http` | `on_url`, `off_url`, optional `status_url`, `user` and password | a smart plug or PDU with GET URLs |
| `dli` | `host`, `outlet` (number on the switch), `user`, password | a Digital Loggers style web power switch (REST, digest login) |

Check the exact commands or URLs against the device's own documentation. The password never goes in
`environment.md`: set `password_env` to the name of an environment variable the user exports, or
`password_file` to a file (mode 600, outside git) whose first line is the password.

Test once, with the user watching: `debug-power.py <issue> 1 status`, then `cycle --capture --until "login:"`.
A board that is writing an SD card or eMMC must not be cut.

## Build host

Builds use the SDK's own makefiles in `sdk_builder` with `SOC` and `TISDK_IMAGE=adas`. A full build is long;
build only the component that changed, and check that the output really contains the change.
