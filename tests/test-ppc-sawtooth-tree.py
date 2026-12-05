#!/usr/bin/env python3
"""Source guards for the Sawtooth interrupt tree and MacIO address tuples."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
pci = (root / "drivers/pci.c").read_text()
macio = (root / "drivers/macio.c").read_text()
escc = (root / "drivers/escc.c").read_text()

def section(src, start, end):
    return src.split(start, 1)[1].split(end, 1)[0]

children = section(pci, "static void ob_pci_macio_interrupt_children(",
                   "static phandle_t ob_pci_host_set_interrupt_map(")
assert "child != intc" in children
assert 'get_property(child, "interrupt-map", NULL)' in children
assert "len % (2 * sizeof(u32)) == 0" in children
assert 'set_int_property(child, "interrupt-parent", intc)' in children
assert "ob_pci_macio_interrupt_children(child, intc)" in children
assert "if (macio && is_powermac3_1())" in pci
assert "ob_pci_macio_interrupt_children(macio, dnode);" in pci
assert "len == sizeof(u32)" in pci
assert "intno >= 1 && intno <= 4" in pci
assert "i + 5 <= len / sizeof(u32)" in pci
assert "addr = __be32_to_cpu(val[i]);" in pci
ranges = section(pci, "static void pci_set_ranges(", "int macio_heathrow_config_cb")
assert "flags | IS_NOT_RELOCATABLE, space_code" in ranges
for start, end in (
    ("openpic_init(", "static void macio_screamer_init("),
    ("static void macio_screamer_init(", "static void davbus_init_sawtooth("),
    ("static void davbus_init_sawtooth(", "DECLARE_UNNAMED_NODE"),
):
    node = section(macio, start, end)
    assert "dnode = get_cur_dev();" in node
    assert "dnode = find_dev(buf);" not in node
assert escc.count('set_int_property(dnode, "#size-cells", 1);') == 2
print("Sawtooth device-tree source guards passed")
