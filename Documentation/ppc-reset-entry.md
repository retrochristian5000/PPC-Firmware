# QEMU PowerPC reset entry

The reset stub validates the fw_cfg signature and reads all eight bytes of
FW_CFG_RAM_SIZE before touching low RAM or creating its initial stack.
The current firmware layout is limited to page-aligned RAM below 4 GiB,
with a minimum of 4 MiB for the early ROM/hash/stack/heap reservations.
This minimum is not a guarantee that later boot-image allocations fit.

Without a console or valid stack, failures stop at the distinct
`early_boot_bad_fw_cfg` or `early_boot_bad_ram` symbols, observable in a
debugger. These are early firmware stops, not guest OS error messages.

The reset stub and OFMEM share boot-layout.h. PPC32-only builds use a
64 KiB hash table; builds supporting 970-style translation reserve 512
KiB, and set the corresponding SDR1 size encoding when using the 64-bit
hash MMU. The 64-bit PTE lookup and removal paths mask SDR1 size bits
before constructing the page-table address. Startup stack pages are installed before enabling translation.
The initial saved stack pointer uses the PPC32 or PPC64 context slot.

This does not change the OldWorld or NewWorld machine board layout.
PPC64 firmware and physical boot behavior still require runtime tests.

Reference: QEMU fw_cfg specification, signature and byte-stream access:
https://www.qemu.org/docs/master/specs/fw_cfg.html

PowerPC Microprocessor Family: The Programmer's Reference Guide,
MPRPPCPRG-01, section 2.3.3, SDR1 HTABSIZE/HTABORG description:
https://kib.kiev.ua/x86docs/POWER/ISA/MPCPRG.pdf
