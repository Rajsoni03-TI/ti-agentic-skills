# EVM boot modes and serial ports

Values copied from the "EVM Setup" page of the RTOS docs, release 11.02.02_04 (fetched
2026-12-05). The agent never flips switches; describe the setting and let the user do it. It switches power
only through a relay the user set up and allowed for debugging; otherwise ask the user.
Switch bits are written `[1-8]` left to right, `1` = on as printed in the docs' figures. Confirm
against the figure and the board silkscreen before relying on a value.

## SD boot (the mode the SDK demos use)

| SoC | Board | Switches | Source page |
|---|---|---|---|
| `j784s4` | J784S4 EVM | `SW11[1-8] = 1000 0010`, `SW7[1-8] = 0000 0000` | `evm_setup_j784s4.html` |
| `j721s2` | Common processor board + SOM | `SW8[1-8] = 1000 0010`, `SW9[1-8] = 0000 0000` | `evm_setup_j721s2.html` |
| `j722s` | J722S EVM | `SW3[1-8] = 1100 0010`, `SW4[1-8] = 0100 0000` | `evm_setup_j722s.html` |
| `j721e` | common processor board, SOM | `SW8[1-8] = 1000 0010`, `SW9[1-8] = 0000 0000` | `evm_setup_j721e.html` (RTOS 11.02.02) |
| `j742s2` | J742S2 EVM | `SW11[1-8] = 1000 0010`, `SW7[1-8] = 0000 0000` | `evm_setup_j742s2.html` (RTOS 11.00.00.06) |

The j722s page says boot modes are selected "using the SW8 and SW9 switches on the common
processor board" and then lists SW3 and SW4. That sentence looks copied from another SoC's page, so
trust the listed switch names and check the board.

## No boot (load from a debugger)

| SoC | Switches |
|---|---|
| `j784s4` | `SW11[1-8] = 1000 1000`, `SW7[1-8] = 0111 0000` |
| `j721s2` | `SW8[1-8] = 1000 1000`, `SW9[1-8] = 0111 0000` |
| `j722s` | `SW3[1-8] = 1101 1111`, `SW4[1-8] = 0000 0000` |
| `j721e` | `SW8[1-8] = 1000 1000`, `SW9[1-8] = 0111 0000` |
| `j742s2` | `SW11[1-8] = 1000 1000`, `SW7[1-8] = 0111 0000` |

Other modes on the same pages (from the docs, not all re-checked on a board):

| SoC | Mode | Switches |
|---|---|---|
| `j721e` | OSPI (ES1.x silicon only) | `SW3[1-8] = 0xxx xxxx`, `SW8[1-8] = 0000 0000`, `SW9[1-8] = 0100 0000` |
| `j721e` | xSPI (ES2.x silicon only) | `SW3[1-8] = 0xxx xxxx`, `SW8[1-8] = 0000 1010`, `SW9[1-8] = 0110 0000` |
| `j721e` | UART | `SW3[1-8] = 0xxx xxxx`, `SW8[1-8] = 0000 0000`, `SW9[1-8] = 0111 0000` |
| `j742s2` | XSPI | `SW2[1-8] = 0xxx xxxx`, `SW11[1-8] = 0000 1010`, `SW7[1-8] = 0110 0000` |
| `j742s2` | UART | `SW2[1-8] = 0xxx xxxx`, `SW11[1-8] = 0000 0000`, `SW7[1-8] = 0111 0000` |
| `j784s4` | XSPI, UART | see `evm_setup_j784s4.html` |
| `j721s2` | XSPI, UART | see `evm_setup_j721s2.html` |

j722s points to the MCU+ SDK docs for eMMC, OSPI and UART boot.

## Serial console

Connect the USB cable to the main UART port. Four UART ports appear on the host. Settings are
115200 baud, 8 data bits, no parity, 1 stop bit.

| SoC | Port used for Linux and the RTOS A-core console |
|---|---|
| `j784s4` | port 0 of 4 |
| `j721e` | port 0 of 4 (per `evm_setup_j721e.html`, section 6.2.2) |
| `j742s2` | port 0 of 4 |
| `j721s2` | port 0 of 4 |
| `j722s` | port 2 of 4 |

"Port N" is the order the four ports enumerate, not the number in `/dev/ttyUSBn`; the base
number depends on what else is plugged in. Identify them with `ls -l /dev/serial/by-id/` or by
opening each. The MCU-domain UART ports are port 0 for the Cortex-M4F (j784s4, j721s2, j742s2) or
the DMSC (j721e), and port 1 for the MCU R5F.

## Login and first run (Linux+RTOS, SD card)

Log in as `root` with no password (vision apps run instructions, 11.02.02_04), then:

```
cd /opt/vision_apps
source ./vision_apps_init.sh
./run_app_tidl.sh        # image classification demo, needs a display
```

`run_app_c7x.sh`, `vx_app_arm_ipc.out` and `vx_app_arm_mem.out` need no display or camera.

## Power and daughter cards (from the same pages)

- j784s4: 24 to 48 VDC supply, 100 to 160 W depending on use.
- j721s2: more than 1 A at 12 V; DisplayPort to DVI or HDMI adapters do not work with the DP port.
- j722s: type-C supply 5 to 20 V, 60 to 65 W; the Fusion 1 board needs its own 12 V supply.
- Camera demos need the Fusion 1 card and IMX390 sensors; CPSW9G (ETHFW) demos on j784s4 need
  the QPENet card.
