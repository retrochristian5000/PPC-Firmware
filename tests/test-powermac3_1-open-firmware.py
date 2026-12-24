#!/usr/bin/env python3
"""Regression checks for the PowerMac3,1 Open Firmware identity contract."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = (ROOT / "arch/ppc/qemu/init.c").read_text()
MACIO = (ROOT / "drivers/macio.c").read_text()
PCI = (ROOT / "drivers/pci.c").read_text()
DRIVERS = (ROOT / "include/drivers/drivers.h").read_text()


def require(text: str, needle: str, label: str) -> None:
    if needle not in text:
        raise SystemExit(f"missing {label}: {needle}")


# ABI: QEMU publishes a NUL-terminated ASCII OF model in this named fw_cfg file.
require(INIT, '#define FW_CFG_PPC_BOARD_ID_FILE "etc/ppc/board-id"',
        "PowerPC board-id fw_cfg filename")
require(INIT, '#define POWERMAC3_1_BOARD_ID "PowerMac3,1"',
        "PowerMac3,1 board id")
require(INIT, "machine_id != ARCH_MAC99", "mac99 architecture guard")
require(INIT, "board_id_size == sizeof(POWERMAC3_1_BOARD_ID)",
        "NUL-inclusive board-id size check")
require(INIT, "memcmp(board_id, POWERMAC3_1_BOARD_ID,",
        "exact board-id comparison")
require(DRIVERS, "extern int is_powermac3_1(void);",
        "shared PowerMac3,1 predicate")

# The Apple TN2001 PowerMac3,1 dump lists exactly these root compatible strings.
start = INIT.index("/* PowerMac3,1 root identity: Apple TN2001 */")
end = INIT.index("/* Generic machine identity follows. */", start)
sawtooth_root = INIT[start:end]
for compatible in ('"PowerMac3,1"', '"MacRISC"', '"Power Macintosh"'):
    require(sawtooth_root, compatible, f"Sawtooth root compatible {compatible}")
if '"MacRISC2"' in sawtooth_root:
    raise SystemExit("PowerMac3,1 root must not advertise MacRISC2")
require(sawtooth_root, 'push_str("bootrom")', "Sawtooth bootrom device type")
require(sawtooth_root, 'push_str("clock-frequency")',
        "Sawtooth root clock-frequency")

# Sawtooth-only details must not leak back into generic mac99.
usb_start = MACIO.index("static void ob_unin_set_sawtooth_usb_clock_ids")
usb_end = MACIO.index("static int macio_nvram_shift", usb_start)
usb_block = MACIO[usb_start:usb_end]
require(usb_block, "if (!is_powermac3_1())", "Sawtooth USB identity gate")

alias_start = MACIO.index("static void ob_unin_set_sawtooth_aliases")
alias_end = MACIO.index("static int macio_nvram_shift", alias_start)
alias_block = MACIO[alias_start:alias_end]
require(alias_block, "find_dev(aliases[i].path)", "alias target lookup")
require(alias_block, "if (node && (!usb_alias || ob_unin_is_keylargo_usb(node)))",
        "alias existence and USB identity guard")
require(alias_block, "if (!is_powermac3_1())", "Sawtooth alias gate")
for alias, path in (
    ("pci0", "/pci@f0000000"),
    ("agp", "/pci@f0000000"),
    ("pci1", "/pci@f2000000"),
    ("pci2", "/pci@f4000000"),
    ("bridge", "/pci@f2000000/pci-bridge@d"),
    ("pci", "/pci@f2000000/pci-bridge@d"),
    ("usb0", "/pci@f2000000/pci-bridge@d/usb@8"),
    ("usb1", "/pci@f2000000/pci-bridge@d/usb@9"),
    ("mac-io", "/pci@f2000000/pci-bridge@d/mac-io@7"),
    ("mpic", "/pci@f2000000/pci-bridge@d/mac-io@7/interrupt-controller"),
    ("scca", "/pci@f2000000/pci-bridge@d/mac-io@7/escc/ch-a"),
    ("sccb", "/pci@f2000000/pci-bridge@d/mac-io@7/escc/ch-b"),
    ("via-pmu", "/pci@f2000000/pci-bridge@d/mac-io@7/via-pmu"),
):
    require(alias_block, f'{{ "{alias}", "{path}" }}', f"Sawtooth alias {alias}")

# Sawtooth's KeyLargo DAV path exposes the Screamer codec and its two DB-DMA
# channel register windows.  Keep this board-specific: generic mac99 must not
# acquire a historical Sawtooth sound node by accident.
dav_start = MACIO.index("static void davbus_init_sawtooth")
dav_end = MACIO.index("DECLARE_UNNAMED_NODE(ob_macio", dav_start)
dav_block = MACIO[dav_start:dav_end]
require(dav_block, "if (!is_powermac3_1())", "Sawtooth DAV gate")
for name, value in (
    ("DAV register offset", "DAVBUS_REG_OFFSET"),
    ("DAV TX window", "DAVBUS_TX_OFFSET"),
    ("DAV RX window", "DAVBUS_RX_OFFSET"),
    ("Screamer compatible", '"screamer\\0awacs\\0"'),
    ("Screamer Apple model", '"343S0184"'),
    ("DAV clock id", '"dav au45au49"'),
):
    require(MACIO, value, name)
for irq in ("0x18", "0x9", "0xa"):
    require(dav_block, irq, f"DAV interrupt {irq}")
require(MACIO, "davbus_init_sawtooth();", "KeyLargo DAV construction")
require(dav_block, "macio_screamer_init();", "DAV Screamer child construction")
require(PCI, 'snprintf(buf, sizeof(buf), "%s/davbus", path);',
        "DAV interrupt-parent propagation")


# Apple TN2001 shows /rom@ff800000/boot-rom@fff00000 on PowerMac3,1.
# Keep the ROM child gated to this specific machine, rather than
# publishing a speculative flash command set on generic mac99/PReP.
rom_start = INIT.index("Apple TN2001 shows /rom@ff800000/boot-rom@fff00000")
rom_end = INIT.index("/* memory info */", rom_start)
boot_rom = INIT[rom_start:rom_end]
for label, needle in (
    ("Sawtooth-only flash identity gate",
     'if (is_powermac3_1() && find_dev("/rom"))'),
    ("Open Firmware /rom parent", 'push_str("/rom");'),
    ("boot-rom package", 'push_str("boot-rom");'),
    ("boot-ROM physical address", 'PUSH(0xfff00000U);'),
    ("1 MiB boot-ROM physical size", 'PUSH(0x00100000U);'),
    ("boot-ROM reg property", 'push_str("reg");'),
    ("OF package completion", 'fword("finish-device");'),
    ("root context restoration", 'push_str("/");'),
):
    require(boot_rom, needle, label)
if "flash-" in boot_rom or "erase-" in boot_rom:
    raise SystemExit("No verified Sawtooth flash command set: avoid inventing one")

# Only QEMU advertising the versioned map may move the second ATA channel.
ide_src = (ROOT / "drivers/ide.c").read_text()
pci_src = (ROOT / "drivers/pci.c").read_text()
require(ide_src, '#define MACIO_SAWTOOTH_ATA4_OFFSET 0x0001f000', "ATA-4 base")
require(ide_src, 'fw_cfg_find_file("etc/ppc/sawtooth-ata-map"', "ATA map capability")
require(ide_src, 'return version == 1;', "ATA map version check")
require(ide_src, 'sawtooth_ata_map && i == 1', "unchanged IDE index order")
require(ide_src, 'chan->mmio = addr + offset;', "ATA task-file MMIO")
require(ide_src, 'props[0] = offset;', "matching ATA reg property")
require(pci_src, '"%s/ata-4@1f000"', "ATA-4 interrupt parent")

print("PowerMac3,1 Open Firmware contract: ok")
