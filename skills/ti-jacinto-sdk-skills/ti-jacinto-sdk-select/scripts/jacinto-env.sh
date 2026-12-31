#!/usr/bin/env bash
# Detect the Jacinto PSDK in use and check that the setup is consistent.
#
#   source jacinto-env.sh     exports PSDK_PATH JACINTO_TRACK JACINTO_VERSION SOC TISDK_IMAGE
#   ./jacinto-env.sh          prints the same values as KEY=value lines
#
# Inputs (all optional when detection works):
#   PSDK_PATH        directory that contains sdk_builder/ (searched upward from $PWD if unset)
#   JACINTO_TRACK    release | cicd | dev (checked against what the directory looks like).
#                    release: a package set from ti.com (any series); cicd: a Processor-SDK-TDA
#                    checkout from github.com; dev: a workarea fetched with the repo tool (.repo/)
#   JACINTO_VERSION  release package version such as 10_01_00_04 (needed only if the
#                    directory name does not carry it)
#   SOC              j721e | j721s2 | j722s | j742s2 | j784s4
#   TISDK_IMAGE      adas (the only supported value; defaults to adas)
#
# Returns non-zero with a message on stderr when the SDK is missing, the track is
# ambiguous or mixed, the SoC is unsupported or the image is not adas.

JACINTO_SOCS="j721e j721s2 j722s j742s2 j784s4"

_jacinto_err() {
    printf 'jacinto-env: %s\n' "$*" >&2
}

_jacinto_find_psdk() {
    local dir
    if [ -n "${PSDK_PATH:-}" ]; then
        dir="$(cd "$PSDK_PATH" 2>/dev/null && pwd -P)" || return 1
        [ -f "$dir/sdk_builder/Makefile" ] || return 1
        printf '%s\n' "$dir"
        return 0
    fi
    dir="$(pwd -P)"
    while [ "$dir" != "/" ]; do
        if [ -f "$dir/sdk_builder/Makefile" ]; then
            printf '%s\n' "$dir"
            return 0
        fi
        dir="$(dirname "$dir")"
    done
    return 1
}

_jacinto_env() {
    local path name detected="" track soc version="" image head_tag
    local re_release='^ti-processor-sdk-rtos-(j[0-9a-z]+)-evm-([0-9]{2}_[0-9]{2}_[0-9]{2}_[0-9]{2})$'

    path="$(_jacinto_find_psdk)" || {
        _jacinto_err "no PSDK found (no sdk_builder/Makefile); set PSDK_PATH to the SDK directory"
        return 1
    }
    name="$(basename "$path")"

    local name_soc="" name_version=""
    if [[ "$name" =~ $re_release ]]; then
        name_soc="${BASH_REMATCH[1]}"
        name_version="${BASH_REMATCH[2]}"
    fi

    # A repo-tool workarea is the dev flow even when it holds a setup.sh or a versioned name.
    if [ -d "$path/.repo" ]; then
        detected=dev
    elif [ -f "$path/setup.sh" ] && grep -q '^CICD_TAG=' "$path/setup.sh"; then
        detected=cicd
    elif [ -n "$name_version" ]; then
        detected=release
    fi

    track="${JACINTO_TRACK:-$detected}"
    case "$track" in
        release | cicd | dev) ;;
        "")
            _jacinto_err "cannot tell the flow of $path (release, cicd or dev); set JACINTO_TRACK"
            return 1
            ;;
        *)
            _jacinto_err "JACINTO_TRACK must be release, cicd or dev, got '$track'"
            return 1
            ;;
    esac
    if [ -n "$detected" ] && [ "$track" != "$detected" ]; then
        _jacinto_err "JACINTO_TRACK=$track but $path looks like a $detected SDK; do not mix flows"
        return 1
    fi

    soc="${SOC:-$name_soc}"
    if [ -z "$soc" ]; then
        # setup leaves one .component_versions_<soc>_env per SoC it prepared; use it if it is unambiguous
        local envfiles
        envfiles="$(find "$path" -maxdepth 1 -name '.component_versions_*_env' 2>/dev/null)"
        if [ -n "$envfiles" ] && [ "$(printf '%s\n' "$envfiles" | wc -l)" -eq 1 ]; then
            soc="$(basename "$envfiles" | sed 's/^\.component_versions_//; s/_env$//')"
        fi
    fi
    if [ -z "$soc" ]; then
        _jacinto_err "SOC is not set; choose one of: $JACINTO_SOCS"
        return 1
    fi
    case " $JACINTO_SOCS " in
        *" $soc "*) ;;
        *)
            _jacinto_err "unsupported SOC '$soc'; choose one of: $JACINTO_SOCS"
            return 1
            ;;
    esac
    if [ -n "$name_soc" ] && [ "$name_soc" != "$soc" ]; then
        _jacinto_err "SOC=$soc but the SDK directory is for $name_soc; do not mix SoCs"
        return 1
    fi

    image="${TISDK_IMAGE:-adas}"
    if [ "$image" != "adas" ]; then
        _jacinto_err "TISDK_IMAGE=$image is not supported; only adas is in scope"
        return 1
    fi

    if [ "$track" = "cicd" ]; then
        version="$(sed -n 's/^CICD_TAG="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$path/setup.sh" 2>/dev/null | head -n 1)"
        if [ -z "$version" ]; then
            _jacinto_err "$path/setup.sh has no CICD_TAG; is this a Processor-SDK-TDA checkout?"
            return 1
        fi
        head_tag="$(git -C "$path" describe --tags --exact-match 2>/dev/null || true)"
        if [ -d "$path/.git" ] && [ "$head_tag" != "$version" ]; then
            _jacinto_err "warning: checkout is not at tag $version (HEAD tag: ${head_tag:-none});" \
                "setup.sh downloads the artifacts for $version"
        fi
    elif [ "$track" = "dev" ]; then
        # A workarea has no package version; the manifest revision (tag or branch) is what identifies it.
        version="${JACINTO_VERSION:-$(git -C "$path/.repo/manifests" describe --tags --always 2>/dev/null || true)}"
        version="${version:-unknown}"
    else
        version="${JACINTO_VERSION:-$name_version}"
        if [ -z "$version" ]; then
            _jacinto_err "release version unknown; set JACINTO_VERSION (for example 10_01_00_04)"
            return 1
        fi
    fi

    export PSDK_PATH="$path"
    export JACINTO_TRACK="$track"
    export JACINTO_VERSION="$version"
    export SOC="$soc"
    export TISDK_IMAGE="$image"
}

if (return 0 2>/dev/null); then
    _jacinto_env
else
    _jacinto_env || exit 1
    printf 'PSDK_PATH=%s\nJACINTO_TRACK=%s\nJACINTO_VERSION=%s\nSOC=%s\nTISDK_IMAGE=%s\n' \
        "$PSDK_PATH" "$JACINTO_TRACK" "$JACINTO_VERSION" "$SOC" "$TISDK_IMAGE"
fi
