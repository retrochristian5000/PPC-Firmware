#!/usr/bin/env python3
"""Source guards for ATA extended reads and ATAPI packet phases."""
from pathlib import Path

src = (Path(__file__).resolve().parents[1] / "drivers/ide.c").read_text()
pio = src.split("ob_ide_pio_data_in(struct", 1)[1].split(
    "ob_ide_pio_packet(struct", 1)[0]
ext = src.split("ob_ide_read_ata_lba48(struct", 1)[1].split(
    "ob_ide_read_ata(struct", 1)[0]
packet = src.split("ob_ide_pio_packet(struct", 1)[1].split(
    "ob_ide_atapi_request_sense(struct", 1)[0]
task = src.split("ob_ide_write_tasklet(struct", 1)[1].split(
    "ob_ide_write_registers(struct", 1)[0]
assert "cmd->device_head = 1 << 6;" in ext
assert "ob_ide_write_tasklet" not in ext
assert pio.index("ob_ide_select_drive(drive)") < pio.index("ob_ide_write_tasklet(drive, cmd)")
assert "if (cmd->command == WIN_READ_EXT)" in pio
assert "else\n\t\tob_ide_write_registers(drive, cmd);" in pio
assert "IDECON_NIEN" in task
assert "unsigned count = bytes;" in pio
assert "(reason & IREASON_CD) ||" in packet
assert "!!(reason & IREASON_IO)" in packet
assert "BUSY_STAT | ERR_STAT | DRQ_STAT" in packet
print("ATA extended read and ATAPI phase source guards passed")
