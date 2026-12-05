#!/usr/bin/env python3
"""Count ATA software resets during Open Firmware quiesce on mac99."""

import argparse
from collections import defaultdict
import os
from pathlib import Path
import re
import select
import subprocess
import tempfile
import time


def read_until(vm, pattern):
    output = bytearray()
    deadline = time.monotonic() + 10
    while not re.search(pattern, output):
        timeout = deadline - time.monotonic()
        if timeout <= 0 or not select.select([vm.stdout], [], [], timeout)[0]:
            raise AssertionError(output.decode(errors="replace"))
        chunk = os.read(vm.stdout.fileno(), 4096)
        if not chunk:
            raise AssertionError(output.decode(errors="replace"))
        output.extend(chunk)
    return bytes(output)


def check(args, name, drives, expected, directory):
    trace = directory / f"{name}.trace"
    command = [args.qemu]
    if args.data_dir:
        command += ["-L", str(args.data_dir)]
    command += [
        "-M", "mac99,via=pmu", "-m", "128", "-nodefaults",
        "-nographic", "-serial", "stdio", "-monitor", "none",
        "-bios", str(args.rom.resolve(strict=True)),
        "-trace", f"enable=ide_ctrl_write,file={trace}",
        "-prom-env", "auto-boot?=false",
    ]
    for index, media in drives:
        disk = directory / f"test-{index}.{media}"
        disk.write_bytes(bytes(64 * 1024))
        drive = f"if=ide,index={index},media={media},format=raw,file={disk}"
        if media == "disk":
            drive += ",snapshot=on"
        command += ["-drive", drive]

    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as vm:
        try:
            read_until(vm, rb"(?:^|\n)0 > $")
            vm.stdin.write(b"devalias\n")
            vm.stdin.flush()
            aliases = read_until(vm, rb"\n0 > $")
            for media, alias in (("disk", b"hd"), ("cdrom", b"cd")):
                if any(kind == media for _, kind in drives):
                    assert b"\n" + alias + b" /" in aliases, aliases
            # The log backend flushes trace lines as they are written. Exclude
            # any control writes made by the initial firmware device probe.
            offset = trace.stat().st_size if trace.exists() else 0
            vm.stdin.write(b's" quiesce" client-call-iface .\n')
            vm.stdin.flush()
            output = read_until(vm, rb"\n0 > $")
            assert b"client-call-iface . 0 " in output, output
        finally:
            vm.terminate()
            vm.wait(timeout=5)

    data = trace.read_bytes()[offset:] if trace.exists() else b""
    writes = defaultdict(list)
    for val, bus in re.findall(rb"val 0x([0-9a-fA-F]+); bus (0x[0-9a-fA-F]+)", data):
        writes[bus].append(int(val, 16))
    assert len(writes) == expected and all(seq == [6, 2] for seq in writes.values()), (
        f"{name}: expected one SRST cycle with nIEN set on each of {expected} "
        f"ATA channels; observed {dict(writes)}"
    )
    print(f"{name}: {expected} ATA channels reset once each")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--qemu", default="qemu-system-ppc")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="openbios-ide-quiesce-") as temp:
        directory = Path(temp)
        check(args, "shared", [(0, "disk"), (1, "cdrom")], 1, directory)
        check(args, "split", [(0, "cdrom"), (2, "disk")], 2, directory)
        check(args, "slave-only", [(1, "cdrom")], 1, directory)
        check(args, "empty", [], 0, directory)


if __name__ == "__main__":
    main()
