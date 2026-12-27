; Standalone ROMs, RAM prototype or an EasyFlash cartridge using $df20-$dfff.
.ifndef NATIVE
    .include "rom.inc"
.endif
.macpack longbranch
.ifdef NATIVE
pc      = $4e
slot    = index
value   = linnum
.else
pc      = $22
slot    = $4e
value   = $24
.endif
nameptr = $26
; Temporary BASIC expression registers, only live inside !ORG ... !END.
limit   = $50
pass    = $58
op      = $5d
mode    = $5e
base    = $5f
digit   = $60
len     = $61

.ifdef CART
    .include "cartridge.inc"
.elseif .not .defined(NATIVE)
chrget = rom_chrget
chrgot = rom_chrgot
snerr  = rom_snerr
fcerr  = rom_fcerr
omerr  = rom_omerr
newstt = rom_newstt
.endif

.macro read_byte ptr
    .ifdef CART
        .if ptr = txtptr
            jsr read_text
        .elseif ptr = nameptr
            jsr read_name
        .else
            jsr read_slot
        .endif
    .else
        lda (ptr),y
    .endif
.endmacro

.ifndef NATIVE
install:
.ifdef CART
    ; A warm start (RUN/STOP + RESTORE) also goes through IERROR.
    lda #<warm
    sta $0300
    lda #>warm
    sta $0301
.else
    lda #>install
    sta $38
    lda #0
    sta $37
.endif
    lda #<tokenize
    sta icrnch
    lda #>tokenize
    sta icrnch+1
    lda #<dispatch
    sta igone
    lda #>dispatch
    sta igone+1
    rts

; Reuse the REM copy loop, including the normal end-of-line bookkeeping.
tokenize:
    ldx txtptr
    lda $0200,x
    cmp #'!'
    beq :+
    jmp ncrnch
:   lda #0
    sta endchr
    ldy #4
    jmp str1

dispatch:
    jsr rom_chrget
    cmp #'!'
    beq :+
    jsr rom_chrgot              ; restore C and Z for normal BASIC dispatch
    jmp ngone1
:
.ifdef CART
    lda #6
    sta $de02
    jmp assemble
    .segment "CODE"
.endif
.endif
assemble:
.ifdef NATIVE
    jsr errdir
.else
    ldx curlin+1
    inx
    beq bad_line
.endif
    jsr chrget
    ldx #0
    stx pass
    inx
@save:
    lda strend,x
    sta limit,x
    lda txtptr,x
    pha                         ; restore the source pointer for pass two
    dex
    bpl @save
again:
    ldx #0
    jsr keyword
    jsr number
    lda value
    sta pc
    lda value+1
    sta pc+1
next:
    jsr finish
    ldy #2                      ; next BASIC line link, then line number
    read_byte txtptr
    beq bad_line
.ifdef NATIVE
    jsr lineheader
    jsr chrget
    lda #'!'
    jsr synchr
.else
    iny
    read_byte txtptr
    sta curlin
    iny
    read_byte txtptr
    sta curlin+1
    jsr advance
    cmp #'!'
    bne bad_line
    jsr chrget
.endif
    tax
    beq next
    cmp #';'
    beq next
    jsr identifier
    cmp #':'
    bne instruction
    ldx pass
    bne :+
    jsr define
:   jsr advance
    ; CHRGET leaves carry set on all legal line terminators. For an
    ; unexpected digit after a colon, fall through to the syntax error.
    bcs next

bad_line:
    jmp snerr
instruction:
    cpy #3
    bne bad_line
    dey
    ldx #mnemonics-1
@find:
    lda value
    cmp letter0,x
    bne @skip
    lda value+1
    cmp letter1,x
.ifdef NATIVE
    jeq found
.else
    beq found
.endif
@skip:
    dex
    bpl @find
    ldx #3
    jsr keyword
    jsr finish
    lda pass
.ifdef NATIVE
    beq :+
    rts
:
.else
    jne newstt
.endif
    inc pass
    pla
    sta txtptr
    pla
    sta txtptr+1
    jmp again

.ifdef NATIVE
    .segment "ENCODE"
.endif
found:
    stx op
    jsr advance
    jsr operand
    txa
    ldx op
    cpx #first_general
    bcs @lookup
    cpx #first_branch
    bcc @implied
    cmp #3
    beq :+
    cmp #8
    bne bad_mode
:   lda bases,x
    jsr emit
    ; EMIT leaves carry clear. Subtract the remaining byte via borrow.
    lda value
    sbc pc
    sta value
    ldx pass
    beq @byte
    lda value+1
    sbc pc+1
    ldx value
    cpx #128
    adc #0
    bne bad_range
    beq @byte
@lookup:
    ldy row_index,x
@scan:
    lda patterns,y
    and #15
    cmp mode
    beq @match
    iny
    cmp #15
    bne @scan
    ; LDA $10,Y and JMP $10 have no short encoding. Modes 3..5 may
    ; fall back to 8..10. CMP #15 left carry set for the subtraction.
    lda mode
    sbc #3
    cmp #3
    bcs bad_mode
    adc #8
    sta mode
    bne @lookup
@match:
    lda patterns,y
    and #$f0
    lsr
    lsr
@valid:
    ; Carry is clear from CPX #first_branch (implied) or the shifts.
    adc bases,x
    jsr emit
    ldx mode
    beq @done
    cpx #8
    bcc :+
    lda value
    jsr emit
    lda value+1
    bcc @last                   ; emit succeeded with PC below $d000
:
    lda value+1
    bne bad_range
@byte:
    lda value
@last:
    jsr emit
@done:
    jmp next

; Keep the syntax error within branch range of both the mode and
; the number parser in the native ROM.
@implied:
    tay
    beq @valid
bad_mode:
    jmp snerr
bad_range:
    jmp fcerr
emit:
    ldy pc+1
    cpy #$c0
    bcc bad_range
    cpy #$d0
    bcs bad_range
    ldy pass
    beq :+
    dey
    sta (pc),y
:   inc pc
    bne :+
    inc pc+1
:   rts

; Modes: implied, relative, immediate, zp, zp,X, zp,Y, (zp,X), (zp),Y,
; absolute, absolute,X, absolute,Y, (absolute).
.ifdef NATIVE
    .segment "OPERAND"
.endif
operand:
    ldx #0
    tay
    beq setmode
    cmp #';'
    beq setmode
    cmp #'#'
    bne :+
    jsr chrget
    jsr number
    ldx #2
    bne setmode
:   cmp #'('
    beq indirect
    jsr address
    ldx #3
    ldy value+1
    beq :+
    ldx #8
:
.ifdef NATIVE
    jsr iscomma
.else
    jsr chrgot
    cmp #','
.endif
    bne setmode
    jsr chrget
    inx
    cmp #'X'
    beq indexmode
    cmp #'Y'
    bne bad_operand
    inx
indexmode:
    jsr chrget
setmode:
    stx mode
    rts
bad_operand:
    jmp snerr
.ifndef NATIVE
bad_address = bad_operand
.endif
indirect:
    jsr chrget
    jsr address
.ifdef NATIVE
    jsr iscomma
.else
    jsr chrgot
    cmp #','
.endif
    bne :+
    ldx #6
    jsr keyword
    ldx #6
    bne setmode
:
.ifdef NATIVE
    jsr chkcls
.else
    cmp #')'
    bne bad_operand
    jsr chrget
.endif
    ldx #11
    cmp #','
    bne setmode
    jsr chrget
    cmp #'Y'
    bne bad_operand
    ldx #7
    bne indexmode

.ifdef NATIVE
    .segment "ADDRESS"
bad_address:
    jmp snerr
.endif
address:
    cmp #'A'
.ifdef NATIVE
    jcc number
.else
    bcc number
.endif
    jsr identifier
    ldx pass
    beq @placeholder
    jsr lookup
    bcc bad_address
    ldy #2
    read_byte slot
    sta value
    iny
    read_byte slot
    bne @high                  ; label addresses are always $Cxxx
@placeholder:
    lda #$c0
@high:
    sta value+1
    ldy len
    dey
    jmp advance

.ifdef NATIVE
    .segment "ENCODE"
bad_name = bad_mode
.endif
number:
    ; CHRGET already left the first character in A.
    ldx #10
    cmp #'$'
    bne :+
    ldx #16
    bne @prefix
:   cmp #'%'
    bne @init
    ldx #2
@prefix:
    jsr chrget
@init:
    stx base
    ldy #0
    sty value
    sty value+1
    sty len
@digit:
    cmp #':'
    bcc @convert
    cmp #'A'
    bcc @end
    cmp #'G'
    bcs @end
    sbc #6                      ; C=0: subtract 7
@convert:
    sec
    sbc #'0'
    bcc @end
    cmp base
    bcs bad_name
    inc len
.ifdef NATIVE
    jsr accum16                 ; preserves X (radix) across digits
.else
    ldx base
    sta digit
    lda value
    sta nameptr
    lda value+1
    sta nameptr+1
    lda digit
    ldy #0
    sty value+1
@multiply:
    clc
    adc nameptr
    tay
    lda value+1
    adc nameptr+1
    jcs fcerr
    sta value+1
    tya
    dex
    bne @multiply
    sta value
    jsr chrget
.endif
    bne @digit                  ; CHRGET: zero and ':' both end the number
@end:
    lda len
.ifdef NATIVE
    beq bad_name
    rts
    .segment "IDENTIFIER"
bad_label:
    jmp snerr
.else
    bne valid_name
bad_name:
    jmp snerr
bad_label = bad_name
.endif
identifier:
    ldy #0
    sty value+1
@scan:
    read_byte txtptr
.ifdef NATIVE
    jsr isletc
    bcc @other
.else
    cmp #'A'
    bcc @other
    cmp #'Z'+1
    bcs @other
.endif
    ; Pack the low five bits while counting letters. Only a three-letter
    ; mnemonic uses the key; labels are compared in full at their source.
    ldx #5
@bit:
    lsr
    ror value+1
    ror value
    dex
    bne @bit
    iny
    bne @scan
@other:
    cpy #0
    sty len
    beq bad_label
valid_name:
    rts

.ifdef NATIVE
    .segment "ADDRESS"
.endif
define:
    jsr lookup
.ifdef NATIVE
    bcs bad_address
.else
    bcs bad_name
.endif
    ; A slot is a pointer to the original label followed by its PC.
    ; STREND and FRETOP remain unchanged, even if BASIC throws an error.
.ifdef NATIVE
    lda #4
    jsr stepdesc
.else
    jsr bump_slot
.endif
    lda fretop
    cmp slot
    lda fretop+1
    sbc slot+1
    jcc omerr
.ifndef NATIVE
    ldy #0
.endif
    lda txtptr
    sta (limit),y
    iny
    lda txtptr+1
    sta (limit),y
    iny
    lda pc
    sta (limit),y
    iny
    lda pc+1
    sta (limit),y
    lda slot
    sta limit
.ifdef NATIVE
    stx limit+1                 ; STEPDESC returned the high byte in X
.else
    lda slot+1
    sta limit+1
.endif
    ldy len
    rts

.ifdef NATIVE
    .segment "LOOKUP"
.else
bump_slot:
    clc
    lda slot
    adc #4
    sta slot
    bcc :+
    inc slot+1
:   rts
.endif

lookup:
.ifdef NATIVE
    lda strend
    ldx strend+1
    jsr setdesc
@slot:
    cpx limit+1
    bne @test
    cmp limit
.else
    lda strend
    sta slot
    lda strend+1
    sta slot+1
@slot:
    lda slot
    cmp limit
    bne @test
    lda slot+1
    cmp limit+1
.endif
    beq @missing
@test:
.ifndef NATIVE
    ldy #0
.endif
    read_byte slot
    sta nameptr
    iny
    read_byte slot
    sta nameptr+1
    ldy len
    read_byte nameptr
    cmp #':'
    bne @skip
@compare:
    dey
.ifdef CART
    read_byte txtptr
    sta digit
    read_byte nameptr
    cmp digit
.else
    lda (txtptr),y
    cmp (nameptr),y
.endif
    bne @skip
    tya
    bne @compare
    rts
@skip:
.ifdef NATIVE
    lda #4
    jsr stepdesc
    beq @slot                   ; stepdesc returns A/X = slot, Y = 0
.else
    jsr bump_slot
    jmp @slot
.endif
@missing:
    clc
    rts

.ifdef NATIVE
    .segment "ASM"
bad_tail = bad_line
.else
bad_tail:
    jmp snerr
.endif
finish:
    jsr chrgot
    tax
    beq @done
    cmp #';'
    bne bad_tail
.ifdef NATIVE
    jmp rem
.else
@comment:
    jsr chrget
    cmp #0
    bne @comment
.endif
@done:
    rts

; X indexes a three-byte literal. The input may be underneath ROML.
.ifdef NATIVE
    .pushseg
    .segment "KEYS"
.endif
keys:
    .byte "ORGEND,X)"
.ifdef NATIVE
    .popseg
.endif
keyword:
    ldy #0
@compare:
    read_byte txtptr
    cmp keys,x
    bne bad_tail
    inx
    iny
    cpy #3
    bne @compare
    dey
; Move Y bytes, then one more (past the line header / colon).
advance:
.ifdef NATIVE
    jsr addon
    jmp chrget
.else
    tya
    clc
    adc txtptr
    sta txtptr
    bcc :+
    inc txtptr+1
:   jmp chrget

.endif
.include "opcodes.inc"
.if .not (.defined(CART) .or .defined(NATIVE))
.assert *-install <= $500, error, "prototype exceeds RAM reservation"
.endif
