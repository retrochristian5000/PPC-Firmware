#!/bin/sh
# Configuration-only regression test; no cross compiler or ROM is required.
set -eu
src=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
mkdir "$work/bin" "$work/build"
# Use real executable files rather than relying on a shell builtin.
for tool in gcc as ar ld nm strip ranlib toke xsltproc; do
    case "$tool" in
        toke|xsltproc) name="$tool" ;;
        *) name="test-ppc-$tool" ;;
    esac
    printf '#!/bin/sh\nexit 0\n' > "$work/bin/$name"
    chmod 700 "$work/bin/$name"
done
cat > "$work/bin/test-ppc-gcc" <<'EOF'
#!/bin/sh
for arg in "$@"; do
    if [ "$arg" = "-mtune=${REJECT_TUNE:-}" ]; then
        exit 1
    fi
done
exit 0
EOF
cat > "$work/bin/uname" <<'EOF'
#!/bin/sh
case "$1" in
    -m) printf '%s\n' arm64e ;;
    -s) printf '%s\n' Darwin ;;
    *) exit 1 ;;
esac
EOF
chmod 700 "$work/bin/uname"
PATH="$work/bin:$PATH"
export PATH
TOKE="$work/bin/toke"
CROSS_COMPILE="$work/bin/test-ppc-"
HOSTARCH=
ODIRS=stale
export TOKE CROSS_COMPILE HOSTARCH ODIRS
cd "$work/build"
"$src/config/scripts/switch-arch" qemu-ppc64 qemu-ppc
grep -Eq '^override TARGETS :=[[:space:]]+ppc64 ppc$' config-host.mak
grep -q '^override HOSTARCH := aarch64$' obj-ppc/config.mak
grep -q '^override CROSSCFLAGS := -DSWAP_ENDIANNESS -DNATIVE_BITWIDTH_SMALLER_THAN_HOST_BITWIDTH$' obj-ppc/config.mak
grep -q '^override OPENBIOS_CONFIG_CFLAGS := -m32 ' obj-ppc/config.mak
"$src/config/scripts/switch-arch" qemu-ppc
test "$(grep -c '^override TARGETS :=' config-host.mak)" -eq 1
grep -Eq '^override TARGETS :=[[:space:]]+ppc$' config-host.mak
if grep -Eq 'stale|obj-ppc64' config-host.mak; then
    printf '%s\n' 'error: stale build directories survived configuration' >&2
    exit 1
fi
make_cmd=${MAKE_CMD:-make}
info=$("$make_cmd" -s -C obj-ppc info CFLAGS='-arch arm64e -O3' TARGET=wrong- ARCH=wrong)
printf '%s\n' "$info" | grep -F "Target compiler: ${CROSS_COMPILE}gcc"
printf '%s\n' "$info" | grep -F 'Target CFLAGS: -m32 '
if printf '%s\n' "$info" | grep -Eq -- '-arch arm64e|-O3'; then
    printf '%s\n' 'error: parent flags reached firmware compilation' >&2
    exit 1
fi
# Keep the profile test separate from the legacy object directory.
mkdir "$work/strict"
(
    cd "$work/strict"
    OPENBIOS_PPC_PROFILE=ppc32-be "$src/config/scripts/switch-arch" qemu-ppc
    grep -q 'name="CONFIG_PPC_64BITSUPPORT" type="boolean" value="false"' obj-ppc/config.xml
    grep -q 'name="CONFIG_PPC32_BE" type="boolean" value="true"' obj-ppc/config.xml
    grep -q 'name="CONFIG_BIG_ENDIAN" type="boolean" value="true"' obj-ppc/config.xml
    if OPENBIOS_PPC_PROFILE=ppc32-be "$src/config/scripts/switch-arch" qemu-ppc64; then
        echo "strict profile accepted an incompatible target" >&2
        exit 1
    fi
)
grep -q 'name="CONFIG_PPC_64BITSUPPORT" type="boolean" value="true"' obj-ppc/config.xml
if grep -q 'name="CONFIG_PPC32_BE"' obj-ppc/config.xml; then
    echo "strict profile leaked into the pan build" >&2
    exit 1
fi
# Each tune changes only target scheduling, not the ISA or host flags.
for tune in 604 750 7400 7450 970; do
    mkdir "$work/tune-$tune"
    (
        cd "$work/tune-$tune"
        OPENBIOS_PPC_TUNE="$tune" "$src/config/scripts/switch-arch" qemu-ppc
        grep -Eq "^override OPENBIOS_CONFIG_CFLAGS := -m32 -mbig-endian -mcpu=604 .* -mtune=$tune$" obj-ppc/config.mak
        grep -q '^override CROSSCFLAGS := -DSWAP_ENDIANNESS -DNATIVE_BITWIDTH_SMALLER_THAN_HOST_BITWIDTH$' obj-ppc/config.mak
        info=$("$make_cmd" -s -C obj-ppc info CFLAGS='-mcpu=970 -O3')
        printf '%s\n' "$info" | grep -F "Target CFLAGS:" | grep -F -- "-mtune=$tune"
        if printf '%s\n' "$info" | grep -Eq 'Host CFLAGS:.*-mtune=|-mcpu=970'; then
            echo "tuning leaked into host tools or ISA changed" >&2
            exit 1
        fi
        # A rejected compiler probe must not destroy the existing tree.
        touch obj-ppc/tune-preserved
        if REJECT_TUNE=7450 OPENBIOS_PPC_TUNE=7450 "$src/config/scripts/switch-arch" qemu-ppc; then
            echo "unsupported compiler tune accepted" >&2
            exit 1
        fi
        test -f obj-ppc/tune-preserved
    )
done
if grep -q -- '-mtune=' obj-ppc/config.mak; then
    echo "generic PPC build accidentally tuned" >&2
    exit 1
fi
for target in qemu-ppc64 builtin-ppc unix-ppc; do
    if OPENBIOS_PPC_TUNE=7400 "$src/config/scripts/switch-arch" "$target"; then
        echo "incompatible architecture accepted PowerPC tune" >&2
        exit 1
    fi
done
if OPENBIOS_PPC_TUNE='7400 -mcpu=970' "$src/config/scripts/switch-arch" qemu-ppc; then
    echo "unapproved tune accepted" >&2
    exit 1
fi
rm "$work/bin/test-ppc-ld"
if "$src/config/scripts/switch-arch" qemu-ppc; then
    printf '%s\n' 'error: configuration accepted a missing cross linker' >&2
    exit 1
fi
printf '%s\n' 'OpenBIOS configuration variable regression checks passed'
