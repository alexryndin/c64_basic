; Mantissas are four big-endian bytes. DEX/DEY preserve the carry between
; iterations. Keep the separate overflow byte and ROM rounding paths.
; A negative exponent difference is the shift count. Skip whole bytes
; before rotating at most seven bits. BITS is $ff for negative QINT
; (reset by QISHFT), zero for addition and the multiplication shortcut.
;@ fadd5 fadd
; Shift the smaller mantissa. Like signs keep the original FAC sign;
; unlike signs use ARG - FAC below, regardless of which operand shifted.
;@ faddc fadd4
faddc tay
    beq zerrts
    sec
    sbc facexp
    beq fadd4
    bcc fadda
    sty facexp
    eor #$ff
    adc #0
    ldy #0
    sty oldov
    ldx #fac
    bne fadd1
fadda ldy #0
    sty facov
fadd1 jsr shiftr
;@ mulshf fone
shiftr cmp #$f9
    bcs shftail
    ldy 4,x
    sty facov
    ldy 3,x
    sty 4,x
    ldy 2,x
    sty 3,x
    ldy 1,x
    sty 2,x
    ldy bits
    sty 1,x
    adc #8
    bne shiftr
shftail tay
    lda facov
    cpy #0
    beq shfdone
shfbit asl bits
    ror 1,x
    ror 2,x
    ror 3,x
    ror 4,x
    ror
    iny
    bne shfbit
shfdone clc
    rts
;@ qishft int
qishft ldx #fac
    jsr shiftr
    sty bits
qintrt rts
;@ fadd4 fadflt
fadd4 bit arisgn
    bpl fadd2
    ; A is the shifted guard byte (zero on equal exponents). Subtract
    ; the guards first and propagate the borrow through all four bytes.
    ; FADFLT corrects the sign and magnitude if the result is negative.
    ldy argsgn
    sty facsgn
    .assert fac < argexp, error, "CPX must clear carry for shifted FAC"
    cpx #argexp
    bcs :+
    eor #$ff                    ; shifted FAC: 0 - A, with carry out
    adc #1
    .byte $2c                   ; skip SBC without disturbing carry
:   sbc oldov                   ; shifted ARG or equal: A - original guard
    sta facov
    ldx #3
:   lda argho,x
    sbc facho,x
    sta facho,x
    dex
    bpl :-
;@ normal fadd2
; NORMAL runs on every NEXT and arithmetic result. Keep the byte shift
; unrolled: a loop here costs about 3% on workloads with zero results.
normal ldy #0
    tya
    clc
normtest ldx facho
    bne normbit
    ldx facmoh
    stx facho
    ldx facmo
    stx facmoh
    ldx faclo
    stx facmo
    ldx facov
    stx faclo
    sty facov
    adc #8
    cmp #32
    bne normtest
zerofc lda #0
zerof1 sta facexp
zeroml sta facsgn
    rts
addpr2=2
addpr4=4
addpr8=8
norm2 adc #1
    asl facov
    rol faclo
    rol facmo
    rol facmoh
    rol facho
normbit bpl norm2
normdone sec
    sbc facexp
    bcs zerofc
    eor #$ff
    adc #1
    sta facexp
    rts
;@ fadd2 squeez
fadd2 adc oldov
    sta facov
    ; This addition runs on every NEXT, even for an empty FOR loop.
    .repeat 4, i
        lda faclo-i
        adc arglo-i
        sta faclo-i
    .endrepeat

;@ negfch incfac
negfch sec
    lda #0
    sbc facov
    sta facov
    ldx #3
:   lda #0
    sbc facho,x
    sta facho,x
    dex
    bpl :-
    rts

;@ fmultt conupk
; Keep the JSR at $BA30 for callers that have already tested FACEXP.
fmultt bne *+5
    jmp movrts                  ; a zero multiplier leaves FAC alone
multiply jsr muldiv
    lda #0
    sta resho
    sta resmoh
    sta resmo
    sta reslo
    ldy #4
    lda facov
    ; Shifting a zero product for a zero guard byte leaves it zero.
    ; SHIFTR would also have cleared carry for the next multiplier byte.
    clc
    beq mulnext
mltpl1 lsr
    ora #$80
    ; ROR only touches the product in memory. Keep the remaining
    ; multiplier bits in A unless this bit requires an addition.
mltpl2 bcc mltpl3
    tax
    clc
    .repeat 4, i
        lda reslo-i
        adc arglo-i
        sta reslo-i
    .endrepeat
    txa
mltpl3 ror resho
    ror resmoh
    ror resmo
    ror reslo
    ror facov
    lsr
    bne mltpl2
mulnext dey
    bmi muldone
    lda facho,y
    bne mltpl1
    ; Preserve the stock extra shift after two consecutive zero bytes.
    sbc #8
    sty oldov
    ldx #resho-1
    jsr shiftr
    ldy oldov
    bcc mulnext
muldone jmp movfr

; Use the same packed layout as MOVFM, keeping X intact for external
; callers. Y counts the four mantissa bytes, then indexes the exponent.
;@ conupk muldiv
conupk sta index1
    sty index1+1
    ldy #4
:   lda (index1),y
    sta argexp,y
    dey
    bne :-
    sta argsgn
    ora #$80
    sta argho
    lda (index1),y
    sta argexp
    lda facsgn
signs eor argsgn
    sta arisgn
    lda facexp
    rts

; Accumulate one quotient byte in Y. A sentinel bit reaches carry
; after eight steps, or after just two steps for the guard byte.
;@ fdiv fdivt
dv0err ldx #errdvo
    jmp error
fdiv jsr conupk
;@ fdivt movfr
fdivt beq dv0err
    jsr round
    lda #0
    sec
    sbc facexp
    sta facexp
    jsr muldiv
    inc facexp
    beq goover
    ldx #256-4
    ldy #1
divide lda argho
    cmp facho
    bne divcmp
    lda arglo
    cmp faclo
    lda argmo
    sbc facmo
    lda argmoh
    sbc facmoh
divcmp bcc quotbit
divsub
    .repeat 4, i
        lda arglo-i
        sbc faclo-i
        sta arglo-i
    .endrepeat
    sec
quotbit tya
    rol
    tay
    bcc shfarg
    sta reslo+1,x
    inx
    beq ld100
    bpl divnrm
    ldy #1
shfarg asl arglo
    rol argmo
    rol argmoh
    rol argho
    bcs divsub
    bmi divide
    bpl quotbit
ld100 ldy #$40
    bne shfarg
divnrm lsr
    ror
    ror
    sta facov

;@ movfr movfm
movfr ldx #3
:   lda resho,x
    sta facho,x
    dex
    bpl :-
    jmp normal
mov3f ldx #tempf3
    bne movtemp

;@ fcompn fcompc
fcompn sty index2+1
    ldy #0
    lda (index2),y
    iny
    tax
    beq sign
    lda (index2),y
    eor facsgn
    bmi fcsign
    cpx facexp
    bne fcompc
    lda (index2),y
    ora #$80
cmpmant cmp facexp,y
    bne fcompc
    iny
    lda (index2),y
    cpy #4
    bne cmpmant
    lda #$7f
    cmp facov
    lda (index2),y
    sbc faclo
    beq qintrt

; Five bytes of a function variable or expression stack frame.
;@ deffin strd
deffin ldy #0
:   pla
    sta (defpnt),y
    iny
    cpy #5
    bne :-
    rts
;@ pulstk qoprts
pulstk pla
    lsr
    sta domask
    ; DOREL needs the type bit in carry. Zero-page indexed stores
    ; wrap at $ff, so INX can terminate the loop without a compare.
    ldx #256-6
:   pla
    sta argexp+6,x
    inx
    bne :-
    eor facsgn
    sta arisgn

; The FOR limit has just the five packed bytes. The step and the
; expression stack also include the sign byte. ROUND preserves Y.
;@ pushf1 qop
pushf1 ldx optab,y
pushf
    ldy #5
    .byte $2c
pushlimit ldy #4
    pla
    sta index1
    inc index1
    pla
    sta index1+1
forpsh jsr round
:   lda facexp,y
    pha
    dey
    bpl :-
    jmp (index1)

; Keep each coefficient table on one page. Only the low byte of
; POLYPT changes in the polynomial loop. The linker checks every
; final coefficient address, including after future layout changes.
;@ poly1 rmulc
    .assert >logcn2 = >(logcn2+16), lderror, "LOG table crosses a page"
    .assert >expcon = >(expcon+36), lderror, "EXP table crosses a page"
    .assert >sincon = >(sincon+26), lderror, "SIN table crosses a page"
    .assert >atncon = >(atncon+56), lderror, "ATN table crosses a page"
poly1 jsr mov2f
    lda (polypt),y
    sta degree
    inc polypt
    lda polypt
    ldy polypt+1
poly2 jsr fmult
    lda polypt
    ldy polypt+1
    clc
    adc #5
    sta polypt
    jsr fadd
    lda #<tempf2
    ldy #>tempf2
    dec degree
    bne poly2
    rts
