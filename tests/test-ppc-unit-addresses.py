#!/usr/bin/env python3
"""Check that PCI and mac-io unit addresses survive the return to Forth."""

import argparse
import os
from pathlib import Path
import re
import select
import subprocess
import time

EXPECTED = (
    "/pci@f2000000/mac-io@c",
    "/pci@f2000000/mac-io@c/via-pmu@16000",
    "/pci@f2000000/mac-io@c/ata-3@20000",
    "/pci@f2000000/mac-io@c/interrupt-controller@40000",
)


def read_prompt(vm):
    output = b""
    deadline = time.monotonic() + 20
    while not re.search(rb"(?:^|\n)0 > $", output):
        timeout = deadline - time.monotonic()
        if timeout <= 0 or not select.select([vm.stdout], [], [], timeout)[0]:
            raise SystemExit(f"no OpenBIOS prompt:\n{output!r}")
        chunk = os.read(vm.stdout.fileno(), 4096)
        if not chunk:
            raise SystemExit(f"QEMU exited:\n{output!r}")
        output += chunk
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--qemu", default="qemu-system-ppc")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()

    command = [args.qemu]
    if args.data_dir:
        command += ["-L", str(args.data_dir)]
    command += [
        "-M", "mac99,via=pmu", "-m", "128", "-nodefaults", "-nographic",
        "-serial", "stdio", "-monitor", "none",
        "-bios", str(args.rom.resolve(strict=True)),
        "-prom-env", "auto-boot?=false",
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as vm:
        try:
            read_prompt(vm)
            vm.stdin.write(b"show-devs\n")
            vm.stdin.flush()
            output = read_prompt(vm)
        finally:
            vm.terminate()
            vm.wait(timeout=5)

    paths = re.findall(rb"(?m)^[0-9a-f]+ (/\S*)", output)
    damaged = [path for path in paths if not re.fullmatch(rb"[!-~]+", path)]
    missing = [path for path in EXPECTED if path.encode() not in paths]
    if damaged or missing:
        raise SystemExit(f"damaged paths: {damaged}\nmissing paths: {missing}")
    print("OpenBIOS PCI and mac-io unit addresses: passed")


if __name__ == "__main__":
    main()
