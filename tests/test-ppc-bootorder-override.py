#!/usr/bin/env python3
"""Check QEMU boot-order precedence at the live PPC OpenBIOS console."""

import argparse
import re
import subprocess
import tempfile
from pathlib import Path


def check(args, extra, ordered):
    command = [args.qemu]
    if args.data_dir:
        command += ["-L", str(args.data_dir)]
    command += [
        "-M", args.machine, "-bios", str(args.rom.resolve(strict=True)),
        "-m", "128", "-nodefaults", "-nographic", "-serial", "stdio",
        "-monitor", "none", "-prom-env", "boot-device=hd:",
        "-prom-env", 'boot-command=." SAVED=" boot-device type cr boot',
    ] + extra
    # With no media, OpenBIOS logs the attempted paths and returns to Forth.
    with subprocess.Popen(command, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as vm:
        try:
            output, _ = vm.communicate(timeout=6)
        except subprocess.TimeoutExpired:
            vm.terminate()
            output, _ = vm.communicate(timeout=3)
    log = output.decode(errors="replace")
    tried = re.findall(r"Trying (.*?)\.\.\.", log)
    if ("SAVED=hd:" not in log or "0 >" not in log or
            [path.split(":")[0] for path in tried] != ordered):
        raise SystemExit(f"Expected {ordered} and unchanged boot-device:\n{log}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--qemu", default="qemu-system-ppc")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--machine", default="mac99,via=pmu")
    parser.add_argument("--inject", action="store_true",
                        help="Inject fw_cfg metadata when using upstream QEMU")
    args = parser.parse_args()

    check(args, [], ["hd"])
    with tempfile.TemporaryDirectory(prefix="openbios-host-boot-") as tmp:
        order = Path(tmp) / "order"
        for letters, aliases in (("d", ["cd"]), ("dc", ["cd", "hd"])):
            extra = ["-boot", f"order={letters}"]
            if args.inject:
                order.write_bytes(b"".join(a.encode() + b"\n" for a in aliases)
                                  .ljust(7, b"\0"))
                extra += ["-fw_cfg", f"name=etc/ppc/boot-order,file={order}"]
            check(args, extra, [alias for alias in aliases for _ in range(3)])
    print("OpenBIOS PPC host boot-order precedence: passed")


if __name__ == "__main__":
    main()
