#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check stack allocation and callback anchor lifetime in the PPC handoff."""
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "arch/ppc/qemu"
sw = (root / "switch.S").read_text()
st = (root / "start.S").read_text()
ctx = (root / "context.c").read_text()
layout = (root / "boot-layout.h").read_text()

for width, offset, frame, linkage, client_linkage in (
    (4, 8, 160, 16, 32), (8, 48, 352, 112, 112)
):
    assert f"#define FRAME_SPACE {frame}" in sw
    assert f"#define SAVE_SPACE {frame}" in st
    assert f"#define CALLBACK_LINKAGE_SIZE {linkage}" in st
    assert f"#define BOOT_CLIENT_LINKAGE_SIZE {client_linkage}" in layout
    assert offset + 37 * width <= frame
    assert frame % 16 == linkage % 16 == client_linkage % 16 == 0
    # All frames descend; the C callee cannot overlap the saved image.
    for top in range(0x10000, 0x11000, 16):
        anchor = top - frame
        image = anchor - frame
        call = image - linkage
        assert anchor + offset + 37 * width <= top
        assert image + offset + 37 * width <= anchor
        assert call + linkage == image
        assert (top - client_linkage) % 16 == 0

for label in ("_GLOBAL(__switch_context):", ".Lsave_return_context:"):
    block = sw.split(label, 1)[1]
    assert block.index("PPC_STLU r1, -FRAME_SPACE(r1)") < block.index("PPC_STL r0,")
assert "PPC_LL  r4, 0(r1)" in sw
assert "PPC_STL r4, STKOFF(r1)" in sw
assert sw.index("mfcr") < sw.index("cmpwi\tr0,0")
assert "beq\t.Lswap_context" in sw
assert "LOAD_REG_IMMEDIATE(r4, saved_stack)" in sw
assert "b\t.Lsave_return_context" in sw
assert "GLOBL(saved_stack):" in st
assert "_GLOBAL(saved_stack):" not in st
callback = st.split("GLOBL(of_client_callback):", 1)[1]
assert callback.index("beq\t.Lcallback_no_stack") < callback.index("PPC_STLU r4, -SAVE_SPACE")
assert callback.index("-CALLBACK_LINKAGE_SIZE(r1)") < callback.index("BRANCH_LABEL(of_client_interface)")
assert "addi\tr1,r1,CALLBACK_LINKAGE_SIZE" in callback
assert "li\tr3,-1" in callback
assert ctx.index("unsigned long previous_stack = saved_stack;") < ctx.index("    __switch_context();")
assert ctx.index("    __switch_context();") < ctx.index("saved_stack = previous_stack;")
assert "BOOT_CLIENT_LINKAGE_SIZE);" in ctx
assert "memset((void *)ctx->sp, 0, BOOT_CLIENT_LINKAGE_SIZE);" in ctx
print("PPC stack handoff source and frame geometry verified")
