# PowerPC firmware MMU family selection

The mixed-width ELF32 firmware selects the hash page table format and
exception-return opcode by PVR family, not by a numeric PVR interval.
The old interval included the 32-bit 750FX, 750GX and 0x1008 750 family.

The explicit list matches the currently supported 64-bit entries in
`arch/ppc/qemu/init.c`: POWER4, 970 and 970FX (including early 970FX
with the 970 family number). Revision bits are ignored. Other families
are not granted a 64-bit MMU profile by this classifier; adding a new
64-bit CPU requires updating both selection sites. This does not add
support for unknown CPU models or change the native PPC64 build.

References:
- QEMU `target/ppc/cpu-models.h`, PowerPC PVR definitions.
- Linux Book3S 32-bit CPU table:
  https://codebrowser.dev/linux/linux/arch/powerpc/kernel/cpu_specs_book3s_32.h.html
- Upstream QEMU CPU models:
  https://github.com/qemu/qemu/blob/master/target/ppc/cpu-models.c

Run `python3 tests/test-ppc-mmu-pvr.py` for a host C regression test.
Guest boot and actual MMU transitions still require emulation testing.
