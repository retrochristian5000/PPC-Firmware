#!/usr/bin/env python3
"""Check OpenBIOS handoff against disposable, real guest NVRAM contents."""

import argparse
import json
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time

NVRAM_BASE = 0xfff04000
NVRAM_SIZE = 0x2000


def partition(sig, name, size, data=b""):
    h = bytearray(struct.pack(">BBH12s", sig, 0, size // 16, name))
    for byte in bytes(h):
        h[1] += byte if h[1] + byte < 256 else byte - 255
    return (h + data).ljust(size, b"\0")


def run(args, image, order):
    with tempfile.TemporaryDirectory(prefix="openbios-nvram-") as directory:
        log = Path(directory) / "console"
        host, guest = socket.socketpair()
        with host, guest:
            host.settimeout(10)
            command = [args.qemu]
            if args.data_dir:
                command += ["-L", str(args.data_dir)]
            command += [
                "-M", "mac99,via=pmu", "-m", "128", "-nodefaults", "-S",
                "-nographic", "-bios", str(args.rom.resolve(strict=True)),
                "-serial", f"file:{log}", "-qtest", "stdio", "-qtest-log",
                "/dev/null", "-chardev", f"socket,id=qmp,fd={guest.fileno()}",
                "-mon", "chardev=qmp,mode=control",
            ]
            if order:
                command += ["-boot", order]

            with subprocess.Popen(command, pass_fds=(guest.fileno(),),
                                  stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE) as vm:
                guest.close()
                with host.makefile("rb") as qmp:

                    def qmp_exec(name):
                        host.sendall(json.dumps({"execute": name}).encode() + b"\n")
                        while True:
                            line = qmp.readline()
                            assert line, "QMP closed"
                            response = json.loads(line)
                            if "event" not in response:
                                assert "return" in response, response
                                return

                    def qtest(request):
                        vm.stdin.write(request.encode() + b"\n")
                        vm.stdin.flush()
                        response = vm.stdout.readline().decode().strip()
                        assert response.startswith("OK"), response[:200]
                        return response

                    try:
                        assert "QMP" in json.loads(qmp.readline())
                        qmp_exec("qmp_capabilities")
                        # The QEMU MacIO NVRAM byte lanes are spaced two apart.
                        bus = b"".join(bytes((byte, byte)) for byte in image)
                        qtest(f"write {NVRAM_BASE:#x} {len(bus):#x} 0x{bus.hex()}")
                        qmp_exec("cont")

                        deadline = time.monotonic() + 8
                        while time.monotonic() < deadline:
                            console = log.read_text(errors="replace") if log.exists() else ""
                            if "0 >" in console:
                                break
                            time.sleep(0.025)
                        else:
                            raise AssertionError(console)
                        qmp_exec("stop")
                        result = qtest(f"read {NVRAM_BASE:#x} {len(bus):#x}")
                        return console, bytes.fromhex(result.split()[1][2:])[::2]
                    finally:
                        vm.terminate()
                        vm.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--qemu", default="qemu-system-ppc")
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()

    script = b'." SAVED=" boot-device type cr boot'

    def config(device, pre=b""):
        return partition(0x70, b"common", 0xc10,
                         b"boot-device=" + device + b"\0boot-command=" +
                         pre + script + b"\0\0")

    normal = config(b"disk")
    saved = config(b"hd:")
    free = partition(0x7f, b"free", NVRAM_SIZE - 0xc10)
    tail = bytearray(free)
    tail[1] ^= 1

    console, result = run(args, normal + free, "d")
    assert "SAVED=disk" in console and "Trying cd:" in console, console
    assert b"boot-device=disk\0" in result, result[:80]
    assert b"boot-device=cd:" not in result, result[:80]

    switched = config(b"disk", b's" cd:" s" boot-device" $setenv ')
    console, result = run(args, switched + free, None)
    assert "SAVED=cd:" in console and "Trying cd:" in console, console
    assert b"boot-device=cd:\0" in result

    corrupt = saved + tail
    console, result = run(args, corrupt, None)
    assert "SAVED=hd:" in console and "Trying hd:" in console, console
    assert result == corrupt, "a bad later partition changed the NVRAM image"

    malformed = partition(0x70, b"common", 0xc10, b"x" * (0xc10 - 16)) + free
    console, result = run(args, malformed, "d")
    assert "Trying cd:" in console, console
    assert result == malformed, "an unterminated configuration was overwritten"

    for fill in (0, 0xff):
        image = bytes([fill]) * NVRAM_SIZE
        console, result = run(args, image, "d")
        assert "Trying cd:" in console, console
        assert b"common" in result and b"boot-device=disk\0" in result

    print("OpenBIOS default boot fallback, NVRAM recovery, and erased images: passed")


if __name__ == "__main__":
    main()
