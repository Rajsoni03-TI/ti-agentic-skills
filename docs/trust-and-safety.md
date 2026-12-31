# Trust and safety

A skill is instructions plus code that an agent may run. Rules for every skill:

- No network downloads piped to a shell. No hidden or obfuscated content.
- No credentials, tokens, keys or internal hostnames in the repo.
- Scripts that change a host or a board (flash, erase, reboot) must say so in SKILL.md and have a
  dry-run or a confirmation step.
- Destructive steps are never run on the user's behalf without confirmation.
- Third-party content is identified and license-compatible.
- Reviewers read every script, not only SKILL.md.

CI runs shellcheck. Secret scanning and skill signing are planned.

## Jacinto ADAS SDK

The rules above apply. `ti-jacinto-*` skills also follow these:

- `make sdk_scrub` and writing an SD card need the exact command shown and confirmed; for a card the
  user types the device path back.
- The QNX SDP is licensed: never download it, only check the paths the user gives.
- Never flip boot-mode switches. Only `ti-jacinto-debug` switches power, through a relay the user
  configured, after the user said yes. Storage-destroying commands on the board are never run.
- The debug skill's permission flags and command classifier guard against mistakes. They are not a
  sandbox, so review what the agent asks for.
- A debugging folder can hold board logs and customer data; it is git-ignored by default. Passwords
  come from an environment variable or a private file, never from a command line or a log.
