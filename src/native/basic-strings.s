; The three descriptor lists use the same search. Count from the actual
; descriptor, including for simple variables (skip the two name bytes).
; Keep the stock highest-address-first order for overlapping strings.
;@ fndvar cat
fndvar stx fretop
    sta fretop+1
    ldy #0
    sty grbpnt+1
    sty grbpnt
    lda strend
    ldx strend+1
    sta hightr
    stx hightr+1
    lda #tempst
    sty index+1
    sta index
tvar cmp temppt
    beq svars
    jsr dvar
    beq tvar
svars lda vartab
    ldx vartab+1
    jsr setdesc
svar cmp arytab
    bne svargo
    cpx arytab+1
    beq arrays
svargo jsr stringtype
    bmi skipvar
    lda #2
    jsr stepdesc
    jsr dvar
    lda #2
    .byte $2c
skipvar lda #7
nextvar jsr stepdesc
    beq svar

; DVAR advances A/X by three. Compare the low byte first: only once
; every 256 descriptors do we need to check the page as well.
nextstr jsr dvar
arystr cmp arypnt
    bne nextstr
    cpx arypnt+1
    bne nextstr
arrays cpx strend+1
    bne array
    cmp strend
    beq grbpas
array ldy #2
    clc
    lda (index),y
    adc index
    sta arypnt
    iny
    lda (index),y
    adc index+1
    sta arypnt+1
    jsr stringtype
    bmi skiparray
    ldy #4
    lda (index),y
    asl
    adc #5
    jsr stepdesc
    beq arystr
skiparray lda arypnt
    ldx arypnt+1
    jsr setdesc
    beq arrays

grbpas lda grbpnt+1
    ora grbpnt
    beq gcend
    ; Carry is still set from the equal comparison with STREND.
    lda fretop
    sbc (grbpnt),y
    sta highds
    lda fretop+1
    sbc #0
    sta highds+1
    lda (grbpnt),y
    tay
    jsr copydown
    iny
    lda highds
    tax
    sta (grbpnt),y
    iny
    lda highds+1
    sta (grbpnt),y
    jmp fndvar
gcend rts

; Only a name with sign bits 0,1 denotes a string. Return N clear for it.
stringtype ldy #0
    lda (index),y
    bmi gcend
    iny
    lda (index),y
    eor #$80
    rts
dvar lda (index),y
    beq dvarts
    iny
    lda (index),y
    tax
    iny
    lda (index),y
    cmp fretop+1
    bcc dvar2
    bne dvarts
    cpx fretop
    bcs dvarts
dvar2 cmp hightr+1
    bcc dvarts
    bne dvar3
    cpx hightr
    bcc dvarts
dvar3 stx hightr
    sta hightr+1
    lda index
    ldx index+1
    sta grbpnt
    stx grbpnt+1
dvarts lda #3
stepdesc clc
    ldx index+1
    adc index
    bcc :+
    inx
:
setdesc sta index
    stx index+1
    ldy #0
    rts
