#!/usr/bin/env python3
"""The plugin's route reminder must fire for Jacinto prompts and stay silent for other TI families.
Run: python3 tests/ti-jacinto-sdk-skills/test_route_reminder.py
"""
import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parents[2] / "hooks/ti-jacinto-sdk-skills/route-reminder.py"
CASES = [
    ("build the sdk for j784s4", True),
    ("set up release 10.01 for TDA4VM", True),
    ("orient me in ~/Processor-SDK-TDA as if it were an am62a tree", True),
    ("my EVM shows nothing on the serial console", True),
    ("does my TDA4VM evm boot like an AM62 one?", True),
    ("boot my AM62P EVM", False),
    ("build a Zephyr app for MSPM0 with the SDK", False),
    ("rename this variable", False),
]

fails = 0
for prompt, expected in CASES:
    out = subprocess.run([sys.executable, str(HOOK)], input=json.dumps({"prompt": prompt}),
                         capture_output=True, text=True, check=True).stdout
    ok = bool(out.strip()) == expected
    print(("PASS " if ok else "FAIL ") + f"{'fires' if expected else 'silent'}: {prompt}")
    fails += not ok

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
