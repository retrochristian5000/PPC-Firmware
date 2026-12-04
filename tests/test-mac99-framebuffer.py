#!/usr/bin/env python3
"""Verify OpenBIOS draws a real framebuffer after hardware discovery."""

import argparse
import json
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time


def rendered_frame(path):
    try:
        magic, dimensions, depth, data = path.read_bytes().split(b"\n", 3)
    except (OSError, ValueError):
        return False
    # QEMU's uninitialized-display placeholder is 640x480. Require the
    # requested guest mode and more than one pixel color (not a cleared mode).
    return (magic == b"P6" and dimensions == b"800 600" and depth == b"255"
            and len(data) == 800 * 600 * 3
            and data != data[:3] * (800 * 600))


def check_display(args, rom, name, machine, graphics):
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        frame = directory / "frame.ppm"
        serial = directory / "serial.log"
        command = [args.qemu]
        if args.data_dir:
            command += ["-L", str(args.data_dir)]
        command += [
            "-machine", machine, "-m", "256", "-bios", str(rom),
            "-nodefaults", *graphics, "-g", "800x600x32",
            "-display", "none", "-serial", f"file:{serial}",
            "-monitor", "none", "-qmp", "stdio",
            "-prom-env", "auto-boot?=false",
        ]
        with (directory / "qemu.log").open("w+") as stderr:
            with subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=stderr, text=True,
            ) as vm:
                replies = queue.Queue()
                def read_replies():
                    for line in vm.stdout:
                        replies.put(line)

                reader = threading.Thread(target=read_replies, daemon=True)
                reader.start()

                def qmp(execute, **arguments):
                    vm.stdin.write(json.dumps({
                        "execute": execute, "arguments": arguments,
                    }) + "\n")
                    vm.stdin.flush()
                    while True:
                        reply = json.loads(replies.get(timeout=2))
                        if "error" in reply or "return" in reply:
                            return reply

                try:
                    assert "QMP" in json.loads(replies.get(timeout=4))
                    assert "return" in qmp("qmp_capabilities")
                    # Probe until firmware draws, not merely until QMP is up.
                    deadline = time.monotonic() + args.timeout
                    while time.monotonic() < deadline and vm.poll() is None:
                        if ("return" in qmp("screendump", filename=str(frame))
                                and rendered_frame(frame)):
                            print(f"{name}: rendered OpenBIOS framebuffer at 800x600")
                            return
                        time.sleep(0.2)
                    raise RuntimeError("no rendered 800x600 framebuffer")
                except (AssertionError, OSError, ValueError, queue.Empty,
                        RuntimeError) as error:
                    stderr.seek(0)
                    details = serial.read_text(errors="replace") if serial.exists() else ""
                    raise SystemExit(f"{name}: {error}\n{stderr.read()}{details}")
                finally:
                    if vm.poll() is None:
                        vm.terminate()
                        try:
                            vm.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            vm.kill()
                            vm.wait()
                    reader.join(timeout=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--qemu", default="qemu-system-ppc")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--sawtooth", action="store_true",
                        help="test the QEMU fork's historical machine instead")
    args = parser.parse_args()
    rom = args.rom.resolve(strict=True)
    if args.sawtooth:
        check_display(args, rom, "Sawtooth AGP", "powermac3_1,modem=off",
                      ["-vga", "std"])
    else:
        check_display(args, rom, "mac99 standard VGA", "mac99,via=pmu",
                      ["-device", "VGA,romfile="])
        check_display(args, rom, "mac99 Rage 128 Pro", "mac99,via=pmu",
                      ["-device", "ati-vga,model=rage128p,addr=0x10,romfile="])


if __name__ == "__main__":
    main()
