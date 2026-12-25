; Two backends: RAM or an EasyFlash cartridge using $df20-$dfff.
.include "rom.inc"
.macpack longbranch
pc      = $22                   ; BASIC's temporary index pointers
value   = $24
nameptr = $26
; Temporary BASIC expression registers, only live inside !ORG ... !END.
slot    = $4e
limit   = $50
pass    = $58
start   = $59
op      = $5d
mode    = $5e
base    = $5f
digit   = $60
len     = $61

.ifdef CART
    .include "cartridge.inc"
.else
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
assemble:
    lda curlin+1
    cmp #$ff
    beq bad_line
    jsr chrget
    ldx #0
    jsr keyword
    lda #0
    sta pass
    ldx #1
@save:
    lda strend,x
    sta limit,x
    lda txtptr,x
    sta start,x
    dex
    bpl @save
again:
    jsr number
    lda value
    sta pc
    lda value+1
    sta pc+1
    jmp next
bad_line:
    jmp snerr
next:
    jsr finish
    ldy #2                      ; next BASIC line link, then line number
    read_byte txtptr
    beq bad_line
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
    cmp #0
    beq next
    cmp #';'
    beq next
    jsr identifier
    cmp #':'
    bne instruction
    lda pass
    bne :+
    jsr define
:   jsr advance
    jmp next

instruction:
    cpy #3
    bne bad_line
    ; Shift the low five bits of each letter into a 15-bit key.
    ldy #0
    sty value+1
@pack:
    read_byte txtptr
    ldx #5
@bit:
    lsr
    ror value+1
    ror value
    dex
    bne @bit
    iny
    cpy #3
    bne @pack
    dey
    ldx #mnemonics-1
@find:
    lda value
    cmp letter0,x
    bne @skip
    lda value+1
    cmp letter1,x
    beq found
@skip:
    dex
    bpl @find
    ldx #3
    jsr keyword
    jsr finish
    lda pass
    jne newstt
    inc pass
    ldx #1
@reset:
    lda start,x
    sta txtptr,x
    dex
    bpl @reset
    jmp again

found:
    stx op
    jsr advance
    jsr operand
    ldx op
    cpx #first_general
    bcs @lookup
    cpx #first_branch
    bcs @branch
    lda mode
    bne @invalid
    beq @valid
@invalid:
    jmp snerr
@branch:
    lda mode
    cmp #3
    beq :+
    cmp #8
    bne @invalid
:   lda #1
    sta mode
    lda pass
    beq @single
    sec
    lda value
    sbc pc
    tax
    lda value+1
    sbc pc+1
    tay
    txa
    sec
    sbc #2
    sta value
    tya
    sbc #0
    ldx value
    bpl :+
    eor #$ff
:   cmp #0
    bne bad_range
@single:
    ldx op
    lda #0
    beq @valid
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
    ; e.g. LDA $10,Y and JMP $10 have no short encoding.
    lda mode
    cmp #3
    bcc @invalid
    cmp #6
    bcs @invalid
    adc #5
    sta mode
    bne @lookup
@match:
    lda patterns,y
    and #$f0
    lsr
    lsr
@valid:
    clc
    adc bases,x
    jsr emit
    lda mode
    beq @done
    cmp #8
    bcs @word
    cmp #1
    beq @byte
    lda value+1
    bne bad_range
@byte:
    lda value
    jsr emit
@done:
    jmp next
@word:
    lda value
    jsr emit
    lda value+1
    jsr emit
    jmp next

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
operand:
    ldx #0
    cmp #0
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
    lda value+1
    beq :+
    ldx #8
:   stx mode
    jsr chrgot
    cmp #','
    bne @done
    jsr chrget
    inc mode
    cmp #'X'
    beq @index
    cmp #'Y'
    bne bad_operand
    inc mode
@index:
    jmp chrget
@done:
    rts
bad_operand:
    jmp snerr
indirect:
    jsr chrget
    jsr address
    jsr chrgot
    cmp #','
    bne :+
    ldx #6
    jsr keyword
    ldx #6
    bne setmode
:   cmp #')'
    bne bad_operand
    jsr chrget
    ldx #11
    cmp #','
    bne setmode
    jsr chrget
    cmp #'Y'
    bne bad_operand
    jsr chrget
    ldx #7
setmode:
    stx mode
    rts

address:
    cmp #'A'
    bcc number
    jsr identifier
    lda pass
    beq @placeholder
    jsr lookup
    bcc bad_operand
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

number:
    jsr chrgot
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
    ldx #0
    stx value
    stx value+1
    stx len
@digit:
    cmp #'0'
    bcc @end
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
    cmp base
    bcs bad_name
    sta digit
    inc len
    ldx base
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
    jmp @digit
@end:
    lda len
    beq bad_name
    rts
bad_name:
    jmp snerr
identifier:
    ldy #0
@scan:
    read_byte txtptr
    cmp #'A'
    bcc @other
    cmp #'Z'+1
    bcs @other
    iny
    bne @scan
@other:
    cpy #1
    bcc bad_name
    sty len
    rts

define:
    jsr lookup
    bcs bad_name
    ; A slot is a pointer to the original label followed by its PC.
    ; STREND and FRETOP remain unchanged, even if BASIC throws an error.
    jsr bump_slot
    lda fretop
    cmp slot
    lda fretop+1
    sbc slot+1
    jcc omerr
    ldy #0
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
    lda slot+1
    sta limit+1
    ldy len
    rts

bump_slot:
    clc
    lda slot
    adc #4
    sta slot
    bcc :+
    inc slot+1
:   rts

lookup:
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
    beq @missing
@test:
    ldy #0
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
    read_byte txtptr
    sta digit
    read_byte nameptr
    cmp digit
    bne @skip
    tya
    bne @compare
    sec
    rts
@skip:
    jsr bump_slot
    jmp @slot
@missing:
    clc
    rts

finish:
    jsr chrgot
    cmp #0
    beq @done
    cmp #';'
    jne snerr
@comment:
    jsr chrget
    cmp #0
    bne @comment
@done:
    rts

; X indexes a three-byte literal. The input may be underneath ROML.
keys:
    .byte "ORGEND,X)"
keyword:
    ldy #0
@compare:
    read_byte txtptr
    cmp keys,x
    jne snerr
    inx
    iny
    cpy #3
    bne @compare
    dey
; Move Y bytes, then one more (past the line header / colon).
advance:
    tya
    clc
    adc txtptr
    sta txtptr
    bcc :+
    inc txtptr+1
:   jmp chrget

.include "opcodes.inc"
.ifndef CART
.assert *-install <= $500, error, "prototype exceeds RAM reservation"
.endif
