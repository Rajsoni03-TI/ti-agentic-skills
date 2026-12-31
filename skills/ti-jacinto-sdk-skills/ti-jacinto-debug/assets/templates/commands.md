# Commands: experiment {{NUMBER}}

Every command of this experiment, in the order it ran. `debug-run.py`, `debug-power.py` and
`debug-uart.py` add a row each time they act, including the ones they refused. Do not edit rows; if a
command was run by hand, add a row with `where` set to `manual` and say why in the note.

Classes: `read` (cannot change anything), `build` (host build), `write` (changes the board or files),
`destructive` (needed the user's confirmation of the exact command), `power` (relay), `uart`,
`refused` (the safety check stopped it; the reason is in the log).
