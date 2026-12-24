# G4 processor families and boot translations

OpenBIOS preserves the existing CPU node names so firmware paths used by
older Mac OS loaders stay compatible. It publishes a separate `model`
property for MPC7400, MPC7410, the MPC7450/7451/7441, MPC7455/7445,
MPC7457/7447, MPC7447A, and MPC7448/e600 PVR groups. Shared PVR versions
cannot reliably identify each individual package or its board-specific
external cache. The full PVR remains available in `cpu-version`.
MPC7410 and MPC7448/e600 use the G4 PIR register for the CPU node's
`reg` property, rather than forcing the G3 single-CPU value.

Boot translation reset covers every supported G4/e600 PVR group.
MPC7400, MPC7410 and MPC7450-class processors have four instruction and
four data BAT pairs. The MPC7445/7455, 7447/7457, 7447A and 7448/e600
families can additionally use four upper instruction and four upper data
BAT pairs (HID0 bit 8). In real mode the firmware invalidates all low
BATs, and invalidates high BATs only when implemented **and enabled**.
It never probes undefined high BAT SPRs on earlier G4 models. Disabled
high BATs cannot participate in translation, so they are not touched.
This does not alter HID0 or configure L2/L3 cache or optional extended
addressing. The indexed 64-entry TLB invalidation works on early and later
G4s and does not use the optional `tlbia` instruction.

References:

- [MPC7410/MPC7400 reference manual](https://www.nxp.com/docs/en/reference-manual/MPC7410UM.pdf), §§1.2.3, 2.3.6.3.2.
- [MPC7450 family reference manual](https://www.nxp.com/docs/en/reference-manual/MPC7450UM.pdf), tables 1-4, 2-1, 2-2.
- [AN2796: MPC745x/MPC744x TLB setup](https://www.nxp.com/docs/en/application-note/AN2796.pdf).
- [e600 core reference manual](https://www.nxp.com/docs/en/reference-manual/E600CORERM.pdf), §§2.1.4.3, 2.1.6.1, table 2-77.

Run `python3 tests/test-ppc-g4-cpu-models.py` and
`python3 tests/test-ppc-boot-bat.py`. These host tests exercise the
firmware's actual CPU property and BAT reset logic with mocked hardware
registers. ROM build and guest boot are separate validation steps.
