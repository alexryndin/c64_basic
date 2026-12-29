    .segment "ASM"
    .scope inline
    .include "inline.s"
    .endscope
assemble_line = inline::assemble
parse_hex = inline::prefixed
.assert inline::base = dptflg, error, "number_error checks the radix tag"
