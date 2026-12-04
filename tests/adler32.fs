\ Adler-32 vectors for the QEMU PowerPC firmware word.
\ Evaluate this file at an initialized OpenBIOS prompt.
hex

create adler-test-bytes 00 c, 7f c, 80 c, ff c,
create adler-test-block 15b1 allot
adler-test-block 15b1 ff fill

: test-adler32 ( -- )
  1 adler-test-bytes 0 adler32 1 <> abort" Adler-32: empty input"
  1 adler-test-bytes 4 adler32 038001ff <> abort" Adler-32: high-bit bytes"
  1 adler-test-bytes 2 adler32
  adler-test-bytes 2 + 2 adler32 038001ff <> abort" Adler-32: split input"
  1 adler-test-block 15b0 adler32 f18f9b8c <> abort" Adler-32: block boundary"
  1 adler-test-block 15b1 adler32 8e299c8b <> abort" Adler-32: block tail"
  ." Adler-32 vectors passed" cr
;

test-adler32
