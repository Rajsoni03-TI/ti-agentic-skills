#!/usr/bin/env bash
# Summarize a failed (or finished) SDK build log: where it stopped and which known setup
# problems it shows. Read-only; reads one log file.
#
# Usage: build-log-summary.sh LOGFILE
#   LOGFILE  output of 'make sdk' (for example /tmp/sdk_build_errors.log from make_sdk.sh,
#            or a file saved with: make sdk -j8 2>&1 | tee build.log)
#
# Exits 0 when no failure marker is found, 1 when one is, 2 on bad input.

set -u

if [ $# -ne 1 ] || [ "$1" = "-h" ] || [ "$1" = "--help" ]; then
    sed -n '2,10p' "${BASH_SOURCE[0]}"
    [ $# -eq 1 ] && exit 0
    exit 2
fi
log="$1"
if [ ! -f "$log" ]; then
    echo "build-log-summary: no such file: $log" >&2
    exit 2
fi

lines="$(wc -l <"$log")"
echo "log: $log ($lines lines)"

failed=0

echo
echo "== Make failures (first 5)"
if grep -nE '^make(\[[0-9]+\])?: \*\*\*' "$log" | head -n 5 | grep .; then
    failed=1
else
    echo "none"
fi

echo
echo "== First compiler or linker errors (first 8)"
if grep -nE '(^|[ :])(error|fatal error)[: ]|undefined reference|cannot find -l|No such file or directory' "$log" | head -n 8 | grep .; then
    failed=1
else
    echo "none"
fi

echo
echo "== Known setup problems"
found_known=0
hint() {
    if grep -qE "$1" "$log"; then
        printf '%s\n' "$2"
        found_known=1
        failed=1
    fi
}
hint 'toolchain/sysroots/.* not found !!!' \
    "- Linux sysroot missing: run setup (toolchain/linux-devkit.sh not installed) or build with BUILD_LINUX_MPU=no"
hint '/usr/include not found !!!' \
    "- targetfs/ is missing or empty: setup did not extract the Linux rootfs"
hint 'component_versions_.*_env is missing' \
    "- .component_versions_<soc>_env is missing: run setup_psdk_rtos.sh before building for DSPs or MCUs"
hint 'ERROR: .*(ti-cgt-c7000|ti-cgt-armllvm|ti-cgt-c6000).* not found' \
    "- a TI compiler is missing from PSDK_TOOLS_PATH (~/ti): re-run setup, or fix the version the SDK expects"
hint 'ERROR: .*(core-secdev|ti-secure-dev|TI_SECURE_DEV).* not found' \
    "- core-secdev-k3 is missing: it is cloned by setup_psdk_rtos.sh"
hint 'ERROR: .*(mmalib|c7x-mma-tidl).* not found' \
    "- mmalib is missing: the CICD setup.sh extracts it and links c7x-mma-tidl/mmalib-kernels/mmalib"
hint 'ERROR: .*QNX_BASE|ERROR: .*qnx.* not found' \
    "- QNX SDP path is wrong: set QNX_BASE in sdk_builder/tools_path.mak to the installed SDP"
hint 'SOC env variable should be set|SOC env variable should be one of' \
    "- SOC is not set or not supported: export SOC=<soc> in lowercase"
hint 'No rule to make target' \
    "- a source or library is missing from the tree: check git status, LFS (git lfs pull) and the setup state"
if [ "$found_known" -eq 0 ]; then
    echo "none matched; read the first error above"
fi

echo
echo "== Tail"
tail -n 8 "$log"

exit "$failed"
