#!/usr/bin/env python3
"""Source guards for hardware-derived Sawtooth PCI compatibility strings."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
pci = (root / "drivers/pci.c").read_text()
ide = (root / "drivers/ide.c").read_text()
helper = pci.split("static void ob_pci_sawtooth_compatible(", 1)[1].split(
    "static void ob_pci_add_properties(", 1)[0]
append = pci.split("static void pci_compat_append(", 1)[1].split(
    "static void ob_pci_sawtooth_compatible(", 1)[0]
assert "len > size - *used" in append
assert "!strcmp(list + pos, name)" in append
assert "memcpy(list + *used, name, len)" in append
assert 'PCI_HEADER_TYPE) & 0x7f) == 0' in helper
assert "subvendor && subvendor != 0xffff" in helper
formats = ['"pci%x,%x.%x.%x.%x"', '"pci%x,%x.%x.%x"',
           '"pci%x,%x.%x"', '"pciclass,%06x"', '"pciclass,%04x"']
assert [helper.index(f) for f in formats] == sorted(helper.index(f) for f in formats)
assert 'strcmp(alias, "VGA")' in helper
assert helper.rindex('!strcmp(alias, "VGA")') > helper.index('"pciclass,%04x"')
assert 'set_property(dev, "compatible", list, used);' in helper
assert 'pci_dev->compat && !is_powermac3_1()' in pci
assert 'ob_pci_sawtooth_compatible(dev, addr, pci_dev, vendor_id, device_id,' in pci
assert 'ultra ? "ata-4" : DEV_NAME "-3"' in ide
assert '"heathrow-ata" : "keylargo-ata"' in ide
print("Sawtooth PCI compatible source guards passed")
