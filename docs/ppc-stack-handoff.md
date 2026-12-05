# PowerPC stack handoff

The firmware-to-client switch allocates an aligned context frame before
saving registers. The packed context image is unchanged. The assembly
publishes the suspended firmware frame as saved_stack only on outgoing
switches; C restores the previous anchor after return.

The client starts below its reserved stack ceiling with a zeroed linkage
area. The CIF callback rejects an unpublished anchor, preserves its
register image below the suspended context, and gives the C callee a
separate aligned linkage area. saved_stack is a data symbol, not a
native PPC64 function descriptor.

PPC32 uses a 160-byte context frame and PPC64 a 352-byte frame. The
client linkage areas are 32 and 112 bytes, respectively. The callback
C call uses 16 and 112 bytes, respectively. No stack reservation is
enlarged and no guest CPU identity changes.

References: GCC PowerPC ABI options
https://gcc.gnu.org/onlinedocs/gcc/RS_002f6000-and-PowerPC-Options.html
and the PowerPC ELF ABI
https://refspecs.linuxfoundation.org/ELF/ppc64/PPC-elf64abi.html

Run tests/test-ppc-context-abi.bash and
tests/test-ppc-stack-handoff.py. These are ABI/source and arithmetic
guards, not a full guest execution test. Nested CIF entry and exception
stack nesting require separate review.
