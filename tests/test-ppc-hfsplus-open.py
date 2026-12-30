#!/usr/bin/env python3
"""Exercise OpenBIOS HFS+ boot-file lookup with a generated, disposable disk."""

import argparse
import os
from pathlib import Path
import re
import select
import struct
import subprocess
import tempfile
import time


FORTH = r'''
create rom-buf 40 allot
: open-rom s" hd:\\:tbxi" open-dev ;
: check-missing
  s" hd:\System Folder\Missing" open-dev abort" missing file opened"
  s" hd:\System Folder\Mac OS ROM\child" open-dev abort" traversed a file"
  s" hd:\\:zzzz" open-dev abort" missing file type opened"
;
: check-data ( ih -- )
  dup 0= abort" boot file did not open"
  >r rom-buf 14 s" read" r@ $call-method 14 <> abort" short read"
  rom-buf 14 s" firmware-boot-marker" $= 0= abort" wrong file data"
  r> close-dev
;
: check-volume
  s" hd:\" open-dev dup 0= abort" root volume did not open"
  >r s" open-nwrom" r@ $call-method 0= abort" ROM search failed"
  r> check-data
;
: run-checks
  check-missing
  s" hd:\System Folder\Mac OS ROM" open-dev check-data
  check-volume
  28 0 do check-missing open-rom check-data loop
  depth 0<> abort" unbalanced data stack"
  cr ." HFSPLUS-OPEN-PASS" cr
;
run-checks
'''.strip().splitlines()


def make_volume(directory, xorriso, hfsx=False):
    src = directory / "tree"
    system = src / "System Folder"
    system.mkdir(parents=True)
    (system / "Mac OS ROM").write_bytes(b"firmware-boot-marker")
    (system / "System").write_bytes(b"test system")
    (system / "Finder").write_bytes(b"test finder")
    iso = directory / "hybrid.iso"
    subprocess.run([
        xorriso, "-as", "mkisofs", "-hfsplus", "-apm-block-size", "512",
        "-hfs-bless-by", "p", "/System Folder",
        "-hfsplus-file-creator-type", "chrp", "tbxi", "/System Folder/Mac OS ROM",
        "-o", str(iso), str(src),
    ], check=True, capture_output=True)

    # Extract the raw HFS+ partition so ISO9660 detection cannot mask the test.
    hybrid = iso.read_bytes()
    entries = struct.unpack_from(">I", hybrid, 512 + 4)[0]
    for idx in range(1, entries + 1):
        entry = hybrid[idx * 512:(idx + 1) * 512]
        if entry[:2] == b"PM" and entry[48:80].rstrip(b"\0") == b"Apple_HFS":
            start, size = struct.unpack_from(">II", entry, 8)
            data = hybrid[start * 512:(start + size) * 512]
            assert data[1024:1026] == b"H+", "expected a native HFS+ volume"
            if hfsx:
                # HFSX v5 with case-folded ordering retains the HFS+ tree
                # ordering. Update both volume headers and catalog ordering.
                data = bytearray(data)
                blocksize, blocks = struct.unpack_from(">II", data, 1024+40)
                catalog = struct.unpack_from(">I", data, 1024+272+16)[0] * blocksize
                backup = blocksize * blocks - 1024
                assert data[backup:backup+2] == b"H+"
                for header in (1024, backup):
                    struct.pack_into(">HH", data, header, 0x4858, 5)
                data[catalog+14+37] = 0xcf
            disk = directory / "test.raw"
            disk.write_bytes(data)
            return disk
    raise AssertionError("no HFS+ partition in generated image")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--qemu", default="qemu-system-ppc")
    parser.add_argument("--xorriso", default="xorriso")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--hfsx", action="store_true", help="test a case-folded HFSX v5 volume")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="openbios-hfsplus-") as temp:
        disk = make_volume(Path(temp), args.xorriso, args.hfsx)
        command = [args.qemu]
        if args.data_dir:
            command += ["-L", str(args.data_dir)]
        command += [
            "-M", "mac99,via=pmu", "-m", "128", "-nodefaults",
            "-nographic", "-serial", "stdio", "-monitor", "none",
            "-bios", str(args.rom.resolve(strict=True)),
            "-drive", f"if=ide,index=0,format=raw,snapshot=on,file={disk}",
            "-prom-env", "auto-boot?=false",
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as vm:
            output = bytearray()

            def wait_for_prompt():
                deadline = time.monotonic() + 10
                while not re.search(rb"(?:^|\n)[0-9a-f]+ > $", output):
                    timeout = deadline - time.monotonic()
                    if timeout <= 0 or not select.select([vm.stdout], [], [], timeout)[0]:
                        raise AssertionError(output.decode(errors="replace"))
                    chunk = os.read(vm.stdout.fileno(), 4096)
                    if not chunk:
                        raise AssertionError(output.decode(errors="replace"))
                    output.extend(chunk)

            try:
                wait_for_prompt()
                for line in FORTH:
                    output.clear()
                    vm.stdin.write(line.encode() + b"\n")
                    vm.stdin.flush()
                    wait_for_prompt()
                assert b"\nHFSPLUS-OPEN-PASS" in output, output.decode(errors="replace")
            finally:
                vm.terminate()
                vm.wait(timeout=5)

    print(f"OpenBIOS {'HFSX' if args.hfsx else 'HFS+'} paths, ROM lookup, and repeated opens: passed")


if __name__ == "__main__":
    main()
