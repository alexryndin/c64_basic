; Header construction and search get their filename bytes from the same
; loop. Preserve X (the header type) on return from FAH.
;@ fah56 th30
fah56 lda time+1
    jsr fpatch
fah45 clc
    dey
fah40 rts
tapeh sta t1
    jsr zzz
    bcc th40
    ldy #bufsz-1
    lda #' '
:   sta (tape1),y
    dey
    bne :-
    lda t1
    sta (tape1),y
    ldx #0
:   lda stal,x
    pha
    iny
    sta (tape1),y
    iny
    iny
    lda eal,x
    pha
    sta (tape1),y
    dey
    dey
    inx
    cpx #2
    bne :-
    ldy #0
    jsr filename
;@ th30 th40
th30 jsr ldad1
    lda #$69
    sta shcnh
    jsr twrt2
    tay
    ldx #1
:   pla
    sta eal,x
    pla
    sta stal,x
    dex
    bpl :-
    tya
;@ faf jtp20
faf jsr fah
    bcs faf40
    ldy #0
faf20 jsr namebyte
    bcs faf30
    cmp (tape1),y
    bne faf
    ldy t1
    bne faf20
faf30 clc
faf40 rts
filename jsr namebyte
    bcs faf40
    sta (tape1),y
    ldy t1
    bne filename
namebyte cpy fnlen
    bcs faf40
    sty t1
    lda (fnadr),y
    iny
    iny
    iny
    iny
    iny
    inc t1
    rts
    .segment "TAPE"

; Check the same switch for PLAY and RECORD. CS10 preserves Y and
; the carry and zero flags it returns have the same meaning for both.
;@ cste1 cs40
cste2 ldy #ms8-ms1
    .byte $2c
cste1 ldy #ms7-ms1
    jsr cs10
    beq cs25
    jsr msg
    ldy #msplay-ms1
    jsr msg
;@ cste2 rblk
