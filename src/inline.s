; Standalone ROMs, RAM prototype or an EasyFlash cartridge using $df20-$dfff.
.ifndef NATIVE
    .include "rom.inc"
.endif
.macpack longbranch
pc      = $4b                   ; outside the BASIC allocator's scratch area
.ifdef NATIVE
slot    = index
; The assembler accumulates into FACMOH: FACMO. BASIC hex literals reuse
; the same parser while LINNUM may still hold a pending POKE address.
value   = facmoh
.else
slot    = $4e
value   = $24
.endif
nameptr = $26
; Temporary BASIC expression registers, only live inside !ORG ... !END.
limit   = $50
pass    = $0b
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
    jeq snerr
.endif
    jsr chrget
    ldx #0
    stx pass
    inx
@save:
    lda fretop,x
    sta limit,x
    lda txtptr,x
.ifdef NATIVE
    sta strng2,x
.else
    pha                         ; restore the source pointer for pass two
.endif
    dex
    bpl @save
    jsr assemble_pass
    inc pass
.ifdef NATIVE
    jsr st2txt
.else
    pla
    sta txtptr
    pla
    sta txtptr+1
    jsr assemble_pass
    jmp newstt
.endif
assemble_pass:
    ldx #key_org-keys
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
    cmp #'A'
    bcc next                    ; FINISH accepts only NUL or a comment here
    jsr identifier
    cmp #'='
    beq :+
    cmp #':'
    bne instruction
:   jsr define
    jmp next

; A quoted field copies PETSCII literally. All other fields use the same
; expression as the immediate operand of an instruction.
text:
    ldx #key_text-keys
    jsr keyword
@field:
    cmp #34
    beq @string
    jsr expression
    jsr emitbyte
    bcc @comma
@string:
    ldy #0
@char:
    iny
    read_byte txtptr
    beq bad_line
    cmp #34
    beq @close
    jsr emit
    bcc @char
@close:
    jsr advance
@comma:
.ifdef NATIVE
    jsr iscomma
.else
    jsr chrgot
    cmp #','
.endif
    bne next
    jsr chrget
    bne @field
bad_line:
    jmp snerr

instruction:
    cpy #3
    bne text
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
    ldx #key_end-keys
    jsr keyword

finish:
    jsr chrgot
    tax                         ; CHRGOT also sets Z for ':'
    beq finishdone
    cmp #';'
    bne bad_line
.ifdef NATIVE
    jmp rem
.else
@comment:
    jsr chrget
    cmp #0
    bne @comment
.endif
finishdone:
    rts

.ifdef NATIVE
    .segment "ENCODE"
.endif
found:
    stx op
    jsr past_token
    jsr operand
    txa
    ldx op
    cpx #first_general
    bcs @lookup
    cpx #first_branch
    bcc @implied
    and #7                      ; both plain modes (3 and 11) are branch targets
    cmp #3
    bne bad_mode
    ; Validate before writing the opcode. With PC still at the opcode,
    ; target-PC must be in [-126,129]. CMP #3 left carry set.
    lda value
    sbc pc
    tay
    lda pass
    beq :+
    lda value+1
    sbc pc+1
    cpy #130                    ; require high byte $FF above 129, else $00
    adc #0
    bne bad_range
:   lda bases,x
    jsr emit
    dey                         ; displacement is relative to the next PC
    dey
    tya
@last:
    jsr emit
@done:
    jmp next
@lookup:
    ; tools/opcodes.py checks all 23 indices against the mode lists.
    txa
    eor row_index,x
    and #31
    tay
@scan:
    lda patterns-3,y
    ; XOR clears the low nibble on a match and leaves the opcode delta
    ; in A. The high nibble still tells us when the row ends.
    eor mode
.ifdef NATIVE
    bit pi2+2                   ; $0F in the adjacent BASIC constant
.else
    bit mode_mask
.endif
    beq @match
    iny
    cmp #16
    bcs @scan
    ; LDA $10,Y and JMP $10 have no short encoding. Retry 3..5 as
    ; 11..13. Slots 8..10 are unused, so 0..2 cannot gain a match.
    lda mode
    cmp #6
    bcs bad_mode
    adc #8
    sta mode
    bne @lookup
@match:
    lsr
    lsr
@valid:
    ; Carry is clear from CPX #first_branch (implied) or the shifts.
    adc bases,x
    ldy mode
    beq @last
    cpy #8
    bcs :+
    ; Forward references can overflow only on pass two. Check before
    ; replacing a previous instruction. Y=0 then marks a byte operand.
    ldy value+1
    bne bad_range
:
    jsr emit
    jsr emitlow
    tya
    beq @done
    lda value+1
    bcc @last

@implied:
    tay
    beq @valid
bad_mode:
    jmp snerr
bad_range:
    jmp fcerr
emitbyte:
    lda value+1
    bne bad_range
emitlow:
    lda value
emit:
    ldx pc+1
    cpx #$c0
    bcc bad_range
    cpx #$d0
    bcs bad_range
    ldx pass
    beq :+
    dex
    sta (pc,x)
:   inc pc
    bne :+
    inc pc+1
:   rts

; A difference always uses absolute addressing in memory operands, even
; when both labels resolve to the same page. Its width cannot change
; between passes. In byte contexts check the result only once it is known.
expression:
    jsr address
    cmp #'-'
    bne @done
    lda value+1
    pha
    lda value
    pha
    jsr chrget
    jsr address
    ; CHRGET sets carry on every valid delimiter after the second term.
    pla
    sbc value
    sta value
    pla
    ldx pass
    beq @high
    sbc value+1
.ifdef NATIVE
    bcc bad_range
.else
    jcc fcerr
.endif
    tax
@high:
    stx value+1
    ldx #11
@done:
    rts

; Modes: implied, relative, immediate, zp, zp,X, zp,Y, (zp,X), (zp),Y,
; three unused, absolute, absolute,X, absolute,Y, (absolute).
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
    jsr expression
    ldx #2
    bne setmode
:   cmp #'('
    beq indirect
    jsr expression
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
require_y:
    cmp #'Y'
    bne bad_operand
    inx
indexmode:
    jsr chrget
setmode:
    stx mode
    rts
indirect:
    jsr chrget
    jsr address
    cmp #','
    bne :+
    ldx #key_indirect-keys
    jsr keyword
    bcs setmode                 ; X=6 after ",X)", C set for a legal tail
bad_operand:
    jmp snerr
.ifndef NATIVE
bad_address = bad_operand
.endif
:
.ifdef NATIVE
    jsr chkcls
.else
    cmp #')'
    bne bad_operand
    jsr chrget
.endif
    ldx #14
    cmp #','
    bne setmode
    jsr chrget
    ldx #6
    bne require_y

.ifdef NATIVE
    .segment "ADDRESS"
.endif
address:
    cmp #'A'
    bcs reference
    jsr number
    ldx #3
    ldy value+1
    beq :+
    ldx #11
:   jmp chrgot
reference:
    jsr identifier
    lda pass                    ; unknown byte operand: defer the range check
    beq @high
    jsr lookup
    bcc bad_address
.ifdef NATIVE
    ; SLOT is INDEX. LOOKUP succeeded with Y=0. Skip the source
    ; pointer and fetch the two address bytes into X/A.
    iny
    jsr straddr
    stx value
.else
    ldy #2
    read_byte slot
    sta value
    iny
    read_byte slot
.endif
@high:
    sta value+1
    ldy len
    ldx #11                     ; names always use absolute direct addressing
    jmp past_token

; Pass one checked the spelling and the line ending. PTRGET rejects
; TI and ST here. A new scalar can move arrays: check the table again.
.ifdef NATIVE
    .segment "EXPORT"
.endif
save_pc:
.ifdef NATIVE
    jsr getdest
.else
.ifdef CART
    jsr getvar
.else
    jsr ptrget
.endif
    sta forpnt
    sty forpnt+1
.endif
    jsr room
    lda pc
    sta facmoh
    lda pc+1
.ifdef NATIVE
    jsr float_hi
.else
    sta facho
    ldx #$90
    jsr floatc
.endif
    jmp movvf

.ifdef NATIVE
    .segment "NUMBER"
.endif
number:
    ; CHRGET already left the first character in A.
    ldy #10
    cmp #'$'
    beq hex
    cmp #'%'
    bne init_number
    ldy #2
    .byte $2c                   ; skip LDY #16
hex:
    ldy #16
prefixed:
    jsr chrget
init_number:
    sty base
.ifdef NATIVE
    ; CHRGET preserves X. The first accepted digit sets it to a
    ; nonzero radix (or FACMOH-LINNUM for the decimal accumulator).
    ldx #0
    stx value
    stx value+1
.else
    ldy #0
    sty value
    sty value+1
    sty len
.endif
@digit:
.ifdef NATIVE
    ; BASIC and petcat crunch DEF into one byte even inside [CDEF].
    ; Append DE as one byte; the usual conversion then appends F.
    ; Reject a nonzero high byte before overwriting it ([100DEF]).
    cmp #$96
    bne @normal
    ; Only an expression passes tokens. FIN on its own, the assembler,
    ; VAL and numeric input read ordinary PETSCII.
    bit base
    bpl @end
    ldy value+1
    bne @overflow
    lda value
    sta value+1
    lda #$de
    sta value
    lda #'F'
@normal:
.endif
    eor #'0'                    ; '0'..'9' become 0..9, 'A'..'F' become $71..$76
    cmp #10
    bcc @convert
    sbc #('A' ^ '0')
    cmp #6
    bcs @end
    adc #10
@convert:
    cmp base
.ifdef NATIVE
    bcs @empty
.else
    bcs bad_name
    inc len
.endif
.ifdef NATIVE
    ; Powers of two leave a gap for the new digit; a one shifted
    ; out of the high byte is an overflow before the OR.
    ldx base
    cpx #10
    beq @decimal
    tay
    txa
:   lsr
    bcs @add
    asl value
    rol value+1
    bcc :-
@overflow:
    jmp number_error
@empty:
    jmp number_syntax
@add:
    tya
    ora value
    sta value
    jsr chrget
    jmp @digit                  ; even zero and ':' must pass the ']' check
@decimal:
    jsr accum16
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
.ifdef NATIVE
    cpx #0
    beq @empty
    ; Only BASIC uses a tagged radix ($50 for text, $90 for tokens).
    ; A non-digit still holds the result of the two operations above.
    .assert facmoh-linnum < $50, error, "decimal radix tag collision"
    cpx #$50
    bcc :+
    cmp #<((']' ^ '0') - ('A' ^ '0'))
    bne @empty
:   rts
    .segment "OPERAND"
bad_label = bad_operand
.else
    lda len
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
bad_address:
    jmp snerr
.endif
define:
    ; Only pass one allocates an entry. Both paths arrive at @again
    ; with A = delimiter and Y = length of the name before it.
    ldx pass
    bne @again
    pha                         ; ':' for a label, '=' for a constant
    jsr lookup
.ifdef NATIVE
    bcs bad_address
.else
    bcs bad_name
.endif
    ; Grow down from FRETOP without changing BASIC's pointers. Each entry
    ; is a source pointer and the 16-bit PC or literal, in that order.
    lda limit
    sbc #3                      ; C=0 when the name is new
    sta limit
    bcs :+
    dec limit+1
:   jsr room
.ifndef NATIVE
    ldy #0
.endif
    ldx #<(txtptr-pc+':')
    jsr @pair
    ldy len
    pla
@again:
    tax
    jsr advance
    cpx #':'
    bne @constant
    cmp #'A'
    bcc @store                  ; FINISH checks for EOL or comment
    ldx pass
    jne save_pc
    jsr reference               ; on pass one this only scans the name
    ldx #':'                    ; @pair must still store the label's PC
    bne @store
@constant:
    jsr number
    ; Bias the base by ':' so X still selects PC for a plain label.
    ldx #<(value-pc+':')
@store:
    ldy pass
    bne @done                   ; pass two never changes the table
    iny
    iny
@pair:
    lda <(pc-':'),x
    sta (limit),y
    iny
    lda <(pc+1-':'),x
    sta (limit),y
@done:
    rts
.ifdef NATIVE
    .segment "ROOM"
.endif
room:
    lda limit
    cmp strend
    lda limit+1
    sbc strend+1
    jcc omerr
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
    ; A scalar is created only after its label has reserved four bytes.
    ; If PTRGET reaches FRETOP (and collects strings), STREND necessarily
    ; exceeds LIMIT. ROOM stops the pass before any further table lookup.
.ifdef NATIVE
    lda limit
    ldx limit+1
    jsr setdesc
@slot:
    cmp fretop
    txa
    sbc fretop+1
    bcs @missing
.else
    lda limit
    sta slot
    lda limit+1
    sta slot+1
@slot:
    lda slot
    cmp fretop
    bne @test
    lda slot+1
    cmp fretop+1
    beq @missing
.endif
@test:
.ifdef NATIVE
    jsr readpair
    stx nameptr
.else
    ldy #0
    read_byte slot
    sta nameptr
    iny
    read_byte slot
.endif
    sta nameptr+1
    ldy len
    read_byte nameptr
    ; Both ':' and '=' sort below 'A'. Reject a prefix of a longer name;
    ; the full compare below rejects a name longer than the stored one.
    cmp #'A'
    bcs @skip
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
    .segment "ENCODE"
bad_tail = bad_mode
.else
bad_tail:
    jmp snerr
mode_mask: .byte $0f
.endif

; Bit 7 marks the last character of a keyword. The input may be under ROML.
; Reject high PETSCII before ASL can mistake it for a row terminator.
.ifdef NATIVE
    .pushseg
    .segment "KEYS"
.endif
keys:
key_org:      .byte "OR",'G'|$80
key_indirect: .byte ",X",')'|$80
    .assert *-keys = 6, error, "keyword must return mode 6 for (zp,X)"
key_end:      .byte "EN",'D'|$80
key_text:     .byte "TEX",'T'|$80
.ifdef NATIVE
    .popseg
.endif
keyword:
    ldy #0
@compare:
    read_byte txtptr
    bmi bad_tail
    eor keys,x
    asl
    bne bad_tail
    inx
    iny
    bcc @compare
past_token:
    dey
; Move Y bytes, then one more (past the line header, colon or quote).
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
