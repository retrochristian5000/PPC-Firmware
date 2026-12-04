#!/usr/bin/env python3
"""Boot a PPC firmware build to its Forth prompt with standard VGA attached."""

import argparse
import re
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--qemu", default="qemu-system-ppc")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    rom = args.rom.resolve(strict=True)

    for via in ("cuda", "pmu"):
        command = [args.qemu]
        if args.data_dir:
            command += ["-L", str(args.data_dir)]
        command += [
            "-machine", f"mac99,via={via}", "-m", "256",
            "-bios", str(rom), "-nodefaults", "-device", "VGA,romfile=",
            "-nographic", "-serial", "stdio", "-monitor", "none",
            "-prom-env", "auto-boot?=false",
        ]
        with subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        ) as vm:
            try:
                output, _ = vm.communicate(timeout=4)
            except subprocess.TimeoutExpired:
                vm.terminate()
                try:
                    output, _ = vm.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    vm.kill()
                    output, _ = vm.communicate()

        if (b"Welcome to OpenBIOS" not in output
                or not re.search(rb"(?m)^\d+ > ", output)
                or b"Dictionary space overflow" in output
                or b"byte-load: exception caught" in output):
            sys.stderr.write(output.decode(errors="replace"))
            raise SystemExit(f"mac99,via={via}: no clean OpenBIOS prompt")
        print(f"mac99,via={via} with VGA: OpenBIOS prompt reached")


if __name__ == "__main__":
    main()
