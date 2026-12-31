#!/usr/bin/env bash
# Verify a downloaded file against the SHA-256 shown on its ti.com download page.
#
# Usage: verify-sha256.sh FILE EXPECTED_SHA256
# Exits 0 on a match, 1 on a mismatch, 2 on bad input.

set -u

if [ $# -ne 2 ]; then
    echo "usage: verify-sha256.sh FILE EXPECTED_SHA256" >&2
    exit 2
fi

file="$1"
expected="$(printf '%s' "$2" | tr 'A-F' 'a-f')"

if [ ! -f "$file" ]; then
    echo "verify-sha256: no such file: $file" >&2
    exit 2
fi

case "$expected" in
    *[!0-9a-f]* | "")
        echo "verify-sha256: expected value is not a hex string" >&2
        exit 2
        ;;
esac
if [ "${#expected}" -ne 64 ]; then
    echo "verify-sha256: expected value must be 64 hex characters, got ${#expected}" >&2
    exit 2
fi

actual="$(sha256sum "$file" | awk '{print $1}')"
if [ "$actual" = "$expected" ]; then
    echo "OK  $file"
    exit 0
fi
echo "MISMATCH  $file" >&2
echo "  expected $expected" >&2
echo "  actual   $actual" >&2
exit 1
