#!/usr/bin/env python3
"""Remind the model to load a Jacinto skill before answering an SDK question. Read-only.

Reads the prompt from stdin (JSON, field "prompt") and prints a hookSpecificOutput with a short
instruction. It never names one skill: the model picks by content, and the skill list is
already in context. It emits nothing when the prompt has no SDK keyword, or names another TI
family and nothing Jacinto-specific, so ordinary prompts are not changed.
"""
import json
import re
import sys

KEYWORDS = re.compile(
    r"\b(jacinto|psdk|sdk|tda4\w*|j7\d\d[a-z0-9]*|j722s|tiboot3|tispl|u-boot|uenv|evm|sd card|sd_card|"
    r"tidl|vision app|vx_app|remote core|rproc|r5f|c7x|c66|qnx|make sdk|sdk_builder|sdk_clean|"
    r"sdk_scrub|firmware|serial|ttyusb|boot switch|memory map|app_mem_map|tiovx|ipc|workarea|repo sync|devmem|power cycle|relay)\b",
    re.IGNORECASE,
)
# The same repository ships Sitara and Zephyr skills; their users share words such as "evm".
JACINTO_ONLY = re.compile(r"\b(jacinto|processor-sdk-tda|tda4\w*|j7\d\d\w*|tiovx|tidl|vision app|vx_app|sdk_builder)\b", re.IGNORECASE)
OTHER_FAMILIES = re.compile(r"\b(sitara|am\d{2}\w*|mspm\w*|zephyr)\b", re.IGNORECASE)

try:
    prompt = json.load(sys.stdin).get("prompt", "")
except (ValueError, AttributeError):
    sys.exit(0)

if KEYWORDS.search(prompt) and (JACINTO_ONLY.search(prompt) or not OTHER_FAMILIES.search(prompt)):
    message = (
        "This is a Jacinto SDK question. Before answering, load the most relevant ti-jacinto skill "
        "with the Skill tool and follow its steps, even if you may not be able to run the command "
        "yourself. If none fits, say so. Never run make sdk_clean, "
        "make sdk_scrub, or any card-writing step without the user confirming that exact command."
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}))
