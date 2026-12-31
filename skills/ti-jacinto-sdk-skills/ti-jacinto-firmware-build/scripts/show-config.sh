#!/usr/bin/env bash
# Show the build configuration the SDK resolves, without building anything.
#
# Usage: show-config.sh [--check-paths] [VAR=value ...]
#   VAR=value      make variables to try, for example PROFILE=debug BUILD_CPU_C7x_4=no.
#                  Only NAME=value arguments are accepted, so no make target can be passed.
#   --check-paths  also run 'make sdk_check_paths', which only tests that directories exist
#
# Needs SOC (and TISDK_IMAGE=adas, the default here) and an SDK tree; run it from the tree or
# set PSDK_PATH. Runs only 'make sdk_show_config' and 'make sdk_check_paths'.

set -u

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
check_paths=0
vars=()

for arg in "$@"; do
    case "$arg" in
        --check-paths) check_paths=1 ;;
        -h | --help)
            sed -n '2,11p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        *)
            if [[ "$arg" =~ ^[A-Za-z_][A-Za-z0-9_]*=[A-Za-z0-9_./,:+@-]*$ ]]; then
                vars+=("$arg")
            else
                echo "show-config: only NAME=value arguments are allowed, got '$arg'" >&2
                exit 2
            fi
            ;;
    esac
done

# shellcheck source=jacinto-env.sh
if ! source "$here/jacinto-env.sh"; then
    exit 1
fi

if [ ! -f "$PSDK_PATH/sdk_builder/Makefile" ]; then
    echo "show-config: $PSDK_PATH/sdk_builder/Makefile not found" >&2
    exit 1
fi

cd "$PSDK_PATH/sdk_builder" || exit 1

printf 'SDK: %s (SOC=%s, %s %s)\n' "$PSDK_PATH" "$SOC" "$JACINTO_TRACK" "$JACINTO_VERSION"
[ "${#vars[@]}" -gt 0 ] && printf 'overrides: %s\n' "${vars[*]}"
echo

if ! out="$(make sdk_show_config "${vars[@]}" 2>&1)"; then
    echo "show-config: make sdk_show_config failed:" >&2
    printf '%s\n' "$out" | tail -n 15 >&2
    exit 1
fi
printf '%s\n' "$out" | sed -n 's/^[[:space:]]*# \([A-Za-z_][A-Za-z0-9_]*=.*\)$/\1/p'

if [ "$check_paths" -eq 1 ]; then
    echo
    if paths_out="$(make sdk_check_paths "${vars[@]}" 2>&1)"; then
        printf '%s\n' "$paths_out" | tail -n 2
    else
        printf '%s\n' "$paths_out" | tail -n 6
        echo "show-config: sdk_check_paths found a missing path (see above)" >&2
        exit 1
    fi
fi
