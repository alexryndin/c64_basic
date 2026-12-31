; LINGET uses LINNUM. FIN uses the same loop with the cleared FACMOH
; and FACMO, leaving a pending POKE address in LINNUM intact. With a
; prefix below 6400, another digit always fits. At the limit LINGET
; rejects the line number and FIN continues at the unconsumed digit.
;@ linget let
linget ldx #0
    stx linnum
    stx linnum+1
morlin bcs ongrts
decdigit sbc #$2f
    ldy linnum+1,x
    cpy #25
    bcs @limit
    jsr decsafe
    bcc decdigit
    rts
@limit txa
    beq snerr3
    rts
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

; CHRGOT reclassifies the current character after normalization so
; FIN can handle further digits, a decimal point or an exponent.
readint ldx #facmoh-linnum
    jsr decdigit
    jsr float16
    jmp chrgot
; DECDIGIT exits with carry set in both cases. PARSE_HEX returns with
; carry set by the comparison with the closing bracket.
float16 lda facmo
float_hi sta facho
    ldx #$90
    jmp floatc

; Raw FIN ($50) treats a malformed field as non-numeric. Leave the
; offending '[' for the normal READ/INPUT terminator test and return
; zero to VAL. Only the opening '[' can precede the accepted digits.
; Read backwards without CHRGOT: it would skip spaces forwards.
;@ fdiv fdiv
number_error ldx #errfc
    .byte $2c
number_syntax ldx #errsn
    bit dptflg                  ; shared with inline::base
    bvc @error
    pla                         ; discard JSR PARSE_HEX
    pla
:   jsr backzero
    lda (txtptr),y
    cmp #'['
    bne :-
    tya                         ; A=0, C=1 as on the end of a string
    jmp fin
@error jmp error

; CHRGET marks digits with carry clear. Only the first character after
; an optional sign may start a hex literal. FINC re-enters at FIN1 after
; a digit or dot, so VAL("12[34]") still stops after the 12.
;@ finzlp fine1
finzlp sty deccnt,x
    dex
    bpl finzlp
    bcc finint
    cmp #'+'
    beq finsign
    cmp #'-'
    bne finprefix
    stx sgnflg
finsign jsr chrget
    bcc finint
finprefix cmp #'['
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
    ; Only FINEC can reach here with a negative exponent. Its final
    ; CHRGET returned carry set (non-digit), and BIT preserved it.
    lda #0
    sbc tenexp

;@ fine1 findig
fine1 sec
    sbc deccnt
    sta tenexp
scale10 beq finqng
    bpl finmul
findiv jsr div10
    inc tenexp
    bne findiv
    beq finqng
finmul jsr mul10
    dec tenexp
    bpl scale10
finint jsr readint
    bcs fin1
    ; A digit beyond the integer prefix falls through to FINDIG.
;@ findg1 finlog
findg1 jsr mul10
    pla
    and #15
    jsr finlog
finc jsr chrget
    bcc findig
    bcs fin1
negxqs jmp negop

;@ finedg finedg
basic_hex ldy #$50
hex_value jsr parse_hex
    jsr float16
    jsr chrget                  ; consume the verified ']'
finqng lda sgnflg
    bmi negxqs
    rts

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

; The quarter that SIN and COS subtract and add lives next to PI.
;@ fr4 sincon
    .pushseg
    .segment "FR4"
fr4 .byt $7f,$00,$00,$00,$00
    .popseg

; LOG adds -0.5 through the stock FADD with this KERNAL constant.
;@ neghlf log2
    .pushseg
    .segment "NEGHF"
neghlf .byt $80,$80,$00,$00,$00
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
    jsr flpint
    pha
    tya
    pha
    jsr movfa
    jsr ayint
    pla
    ; AYINT returns Y=0. CPY clears carry for OR, sets it for AND.
    cpy count
    beq doand
    ora faclo
    tay
    pla
    ora facmo
    bcc boolean
doand and faclo
    tay
    pla
    and facmo
boolean jmp givayf

; Compare each character only after checking both descriptor lengths.
; FCOMP already returns Z on equality and C on a negative result.
; Comparing the left string with the right gives the same flags.
;@ strcmp goflot
strcmp dec opmask
    jsr frefac
    jsr savedesc
    lda argmo
    ldy argmo+1
    jsr fretmp
    sta argexp
    ldy #0
    sty valtyp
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
relation beq same
unequal bcc less
greater lda #1
    .byte $2c
less lda #4
    .byte $2c
same lda #2
    and domask
    beq goflot
    lda #$ff
