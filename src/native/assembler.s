    .segment "ASM"
    .scope inline
    .include "inline.s"
    .endscope
assemble_line = inline::assemble
parse_hex = inline::hex
radix = inline::base
