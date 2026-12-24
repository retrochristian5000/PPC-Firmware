# CPU-tuned QEMU PowerPC firmware

The generic QEMU PPC32 firmware retains its original 604 instruction
baseline, big-endian ELF32 format, soft floating point and optimization policy.
A tuned build can select 604, 750 (G3), 7400 (early G4/Sawtooth), 7450 (later
G4), or 970 (in 32-bit mode). This adds only `-mtune`, not a different
`-mcpu` or more instructions. PPC64 firmware remains a separate target.

Build each variant in its own output directory, with a suitable PowerPC
cross-compiler and the usual OpenBIOS dependencies:

```sh
mkdir build-7400
cd build-7400
OPENBIOS_PPC_TUNE=7400 ../config/scripts/switch-arch qemu-ppc
make V=1
```

The result is `obj-ppc/openbios-qemu.elf`. To preserve the generic ROM,
give each variant a distinct name (for example `openbios-ppc-tuned-7400`)
and explicitly select it with QEMU's `-bios` option. The default optimization
level stays at `-O0` because firmware startup has historically been
sensitive to optimization; tuning alone may produce identical bytes.
No performance gain or guest boot compatibility is implied by the name.

GitHub Actions builds and uploads 750, 7400, and 7450 variants, checking
the ELF load ABI and verifying compiler ISA macros remain unchanged.
No generated ROM is tracked in the repository.
