# MPC7400 assembly compatibility

The QEMU OpenBIOS reset vector copy now separates data-cache writeback
from instruction-cache invalidation, with sync between the passes and
sync/isync after invalidation. The 32-byte stride matches MPC7400 L1
blocks and remains conservative on the existing larger-block CPUs.
Empty or reversed cache ranges perform no work; the last-byte method
avoids rounding overflow and uses native-width unsigned arithmetic.

The Open Firmware client callback reserves 160 bytes for PPC32 and
352 bytes for native PPC64 to keep the firmware stack aligned and cover
all register slots. This is separate from the packed context image in
switch.S; its structure and offsets remain unchanged. The trap path
omits 64-bit instructions in the pure PPC32 build.

References:
- Motorola MPC7400 RISC Microprocessor User's Manual, cache coherency:
  https://www.nxp.com/docs/en/reference-manual/MPC7400UM.pdf
- GCC PowerPC options, System V.4 non-EABI stack alignment:
  https://gcc.gnu.org/onlinedocs/gcc/RS_002f6000-and-PowerPC-Options.html

Run `python3 tests/test-ppc-7400-assembly.py` for source/layout guards.
A cross-assembled ROM and guest boot remain separate validation steps.
