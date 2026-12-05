# Sawtooth compatible matching

The PowerMac3,1 firmware keeps platform aliases from the PCI database and
derives standard PCI matching identifiers from the actual configuration
space. Generic VGA is placed after PCI-specific matching strings. No
additional hardware families or unimplemented controllers are claimed.

References:

- PCI Bus Binding to IEEE 1275-1994, revision 2.1, section 2.5:
  https://www.devicetree.org/open-firmware/bindings/pci/pci2_1.pdf
- Linux PowerMac IDE driver, controller identification:
  https://kernel.googlesource.com/pub/scm/linux/kernel/git/jic23/iio/+/1da177e4c3f41524e886b7f1b8a0c1fc7321cac2/drivers/ide/ppc/pmac.c

Both KeyLargo ATA generations retain keylargo-ata; their package names
distinguish ata-3 from ata-4. The PCI compatibility list is not proof that
a particular proprietary Mac OS driver will bind or operate successfully.
