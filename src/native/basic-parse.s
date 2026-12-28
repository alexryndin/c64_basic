; Share the 16-bit accumulator with the assembler. Keep the original
; line-number guard (including its 63999 limit and error path).
;@ linget let
linget ldx #0
    stx linnum
    stx linnum+1
morlin bcs ongrts
    sbc #$2f
    ldy linnum+1
    cpy #25
    bcs snerr3
    jsr decsafe
    jmp morlin
; Line numbers enter at DECSAFE with X = 0 (LINNUM). The number parser
; of the assembler enters ACCUM16 for decimal operands, which selects
; FACMOH: FACMO (VALUE): LINNUM may still hold a pending POKE address.
; Check for overflow, including the final digit of 65536.
accum16 ldx #facmoh-linnum
decimal ldy linnum+1,x
    ; At most $19ff before scaling: the product by five fits in
    ; 16 bits. Only doubling and adding the digit can still overflow.
    cpy #26
    bcs numoverflow
decsafe pha
    lda linnum,x
    asl
    rol linnum+1,x
    asl
    rol linnum+1,x
    ; Multiply by five, then double. Keep the high byte in A.
    adc linnum,x
    sta linnum,x
    tya
    adc linnum+1,x
    asl linnum,x
    rol
    sta linnum+1,x
    bcs numoverflow
    pla                         ; BCS above already excluded overflow
    adc linnum,x
    sta linnum,x
    bcc :+
    inc linnum+1,x
    beq numoverflow
:   jmp chrget
numoverflow jmp fcerr

; Discard JSR PARSE_HEX, then check both bytes of FIN's return
; address. NUMINS handles READ, INPUT, INPUT# and GET.
;@ fdiv fdiv
number_error pla
    .assert <(numins+2) <> <(val_return-1), lderror, "ambiguous FIN caller"
    pla
    pla
    cmp #<(numins+2)
    beq @input
    cmp #<(val_return-1)
    bne @error
    pla
    eor #>(val_return-1)
    bne @error
    ; A = 0 and carry set, exactly as if CHRGOT had found the end
    ; of the string. FIN clears the entire partial result before returning.
    jmp val_call
@input pla
    eor #>(numins+2)
    bne @error
    ; V2 assigns zero even to an existing variable before rejecting
    ; a non-numeric field. A=0, C=1, as for the VAL case above.
    jsr fin
    jsr store_input
    jmp trmnok                  ; use V2's normal bad-field handler
@error jmp error

; CHRGET marks digits with carry clear. Only the first character after
; an optional sign may start a hex literal. FINC re-enters at FIN1 after
; a digit or dot, so VAL("12$34") still stops after the 12.
;@ finzlp fine1
finzlp sty deccnt,x
    dex
    bpl finzlp
    bcc findig
    cmp #'+'
    beq finsign
    cmp #'-'
    bne finprefix
    stx sgnflg
finsign jsr chrget
    bcc findig
finprefix cmp #'$'
    beq basic_hex
fin1 cmp #'.'
    bne :+
    ror dptflg
    bit dptflg
    bvc finc
:   cmp #'E'
    bne finec2
    jsr chrget
    bcc finedg
    ; Program text has tokens, DATA, INPUT and VAL have PETSCII signs.
    cmp #'+'
    beq finec
    cmp #plustk
    beq finec
    cmp #'-'
    beq finec1
    cmp #minutk
    bne finec2
finec1 ror expsgn
finec jsr chrget
    bcc finedg
finec2 lda tenexp
    bit expsgn
    bpl fine1
    eor #$ff
    clc
    adc #1

;@ findg1 finlog
findg1 jsr mul10
    pla
    and #15
    jsr finlog
finc jsr chrget
    bcc findig
    bcs fin1

;@ finedg finedg
basic_hex ldy #16
hex_value jsr parse_hex
    lda facmo
    sta facho
    ldx #$90                    ; unsigned magnitude: $FFFF is 65535
    sec
    jsr floatc
    jmp finqng                  ; same sign and zero rules as decimal FIN

; TENEXP is at most 9 here. Neither shift nor the sum of ten times
; TENEXP and an ASCII digit can carry, so SBC also subtracts one.
;@ mlex10 mlexmi
mlex10 asl
    asl
    adc tenexp
    asl
    ldy #0
    adc (txtptr),y
    sbc #'0'-1

;@ get gettty
inputchan jsr getbyt
    jsr chkcom
    stx channl
    jmp coin
get jsr errdir
    cmp #'#'
    bne gettty
    jsr chrget
    jsr inputchan
zz2=buf+1
;@ inputn iodone
inputn jsr inputchan
    jsr notqti

; PRINT# and CMD pass the first token and its flags to PRINT. CHKOUT
; may replace A even on success. Keep the error code live for EREXIT.
;@ cmd strdon
cmd jsr getbyt
    beq saveit
    jsr chkcom
saveit php
    pha
    stx channl
    jsr coout
    pla
    plp
    jmp print

; Keep QDOT at its stock address by moving pi to the KERNAL.
;@ pival qdot
    .pushseg
    .segment "PI"
pival .byt $82,$49,$0f,$da,$a1
    .popseg

; EVAL has just checked the first character and reset X. Skip the
; repeated CHRGOT and letter checks on the variable-read path.
;@ tstrom qstatv
isvar stx dimflg
    sta varnam
    jsr ptrgt3
isvret sta facmo
    sty faclo
    bit intflg
    bmi integer
    ; Only the zero descriptor can denote a system variable. This
    ; excludes arrays such as TI(0) and ST(1).
    cmp #<zero
    bne ordinary
    cpy #>zero
    bne ordinary
    ldx varnam
    ldy varnam+1
    cpx #'T'
    bne qstatv
    cpy #'I'
    beq readclock
    cpy #$c9
    bne ordinary
    jsr gettim
timestr sty tenexp
    dey
    sty fbufpt
    ldy #6
    sty deccnt
    ldy #15
    jsr foutim
    jmp timstr
integer ldy #0
    lda (facmo),y
    tax
    iny
    lda (facmo),y
    tay
    txa
    jmp givayf
;@ qstatv isfun
qstatv cpx #'S'
    bne ordinary
    cpy #'T'
    bne ordinary
    jsr readst
    jmp float
ordinary bit valtyp
    bpl gomovf
    lda #0
    sta facov
    rts
gomovf lda facmo
    ldy faclo
    jmp movfm

; BASIC-BOSS uses READCLOCK. MOSpeed reads the jiffy counter itself,
; then calls PACKCLOCK and FLOATCLOCK separately with carry set.
    .res 1, $aa
readclock jsr gettim
floatclock tya
    ldx #160
    jmp floatb
gettim jsr rdtim
packclock stx facmo
    sty facmoh
    sta faclo
    ldy #0
    sty facho
    rts

; PTRGT2 is the DEF FN entry with the high bit of the name set.
;@ ptrget ptrgt3
ptrget ldx #0
ptrgt1 stx dimflg
    jsr chrgot
    sta varnam
ptrgt2 jsr isletc
    bcc interr

;@ isletc isletc
interr
gobadv jmp snerr
;@ notevl qstavr
notevl lda varnam
    ldy varnam+1
    cmp #'T'
    bne qstavr
    cpy #$c9
    beq ldzr
    cpy #$49
    beq gobadv

; Keep the first integer on the stack while converting the second.
; COUNT selects the operation once for both bytes.
;@ andop dorel
andop ldy #0
    sty count
    jsr ayint
    lda facmo
    pha
    lda faclo
    pha
    jsr movfa
    jsr ayint
    pla
    ldx count
    beq doand
    ora faclo
    tay
    pla
    ora facmo
    jmp givayf
doand and faclo
    tay
    pla
    and facmo
    jmp givayf

; Compare each character only after checking both descriptor lengths.
;@ strcmp docmp
strcmp lda #0
    sta valtyp
    dec opmask
    jsr frefac
    sta dsctmp
    stx dsctmp+1
    sty dsctmp+2
    lda argmo
    ldy argmo+1
    jsr fretmp
    sta argexp
    ldy #0
nxtcmp cpy argexp
    beq lengths
    cpy dsctmp
    beq greater
    lda (index),y
    cmp (dsctmp+1),y
    bne unequal
    iny
    bne nxtcmp
lengths cpy dsctmp
    bne unequal
    ldx #0
    beq qcomp
unequal bcc less
greater ldx #$ff
    bcs docmp
less ldx #1
qcomp bmi docmp
    clc
