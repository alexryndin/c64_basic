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
    jsr straddr
    cmp fretop+1
    bcc dvar2
    bne dvarts
    cpx fretop
    bcs dvarts
dvar2 cpx hightr
    tay
    sbc hightr+1
    bcc dvarts
    tya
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

; Descriptor fields: A = length, X/Y = string pointer. DVAR needs just
; the address, MOVINS and FRETMP also need the length. The helpers are
; inserted in front of FRETMS, outside the FREFAC/FRETMP/FRETRT chain.
;@ movins movstr
movins lda strng1
    ldy strng1+1
    sta index
    sty index+1
    jsr strfields
    ; falls into MOVSTR with X = pointer low, Y = pointer high, A = length
;@ fretmp fretrt
fretmp sta index
    sty index+1
    jsr fretms
    php
    jsr strfields
    plp
    bne fretrt
    cpy fretop+1
    bne fretrt
    cpx fretop
    bne fretrt
    pha
    clc
    adc fretop
    sta fretop
    bcc frepla
    inc fretop+1
frepla pla
    ; FRETRT follows: the string address replaces the descriptor in INDEX
;@ fretms fretms
straddr iny
    lda (index),y
    tax
    iny
    lda (index),y
    rts
strfields ldy #0
    lda (index),y
    pha
    jsr straddr
    tay
    pla
    rts

; Keep the function token underneath the descriptor and the first byte
; argument until all arguments have been evaluated. Nested calls can use
; JMPER freely. Dispatch the substring functions with their arguments
; already in A/X, DSCPNT and FACLO, without rebuilding a return address.
;@ isfun orop
isfun asl
    pha
    tax
    jsr chrget
    cpx #lasnum+lasnum-255
    bcc oknorm
    jsr chkopn
    jsr frmevl
    jsr chkcom
    jsr chkstr
    jmp subargs
oknorm jsr parchk
    pla
    tay
    jsr fingo
    jsr jmper
    jmp chknum
fingo lda fundsp-onefun-onefun+256,y
    sta jmper+1
    lda fundsp-onefun-onefun+257,y
    sta jmper+2
    rts

;@ leftd rleft
subargs lda facmo+1
    pha                         ; pointer, high byte
    lda facmo
    pha                         ; pointer, low byte
    jsr getbyt                  ; X = n, Y = 0, A = the next character
    dey
    sty faclo                   ; $FF: MID$ without a length limit
    cmp #')'
    beq subclose
    txa
    pha
    ; Stack, top first: n, pointer, token * 2, return address.
    tsx
    lda $104,x
    cmp #<(2*(lasnum+3))        ; MID$: LEFT$, RIGHT$ and MID$ follow CHR$
    bne subclose                ; CHKCLS rejects the extra argument
    jsr combyt                  ; FACLO = m
    pla
    tax
subclose jsr chkcls
    pla
    sta dscpnt
    pla
    sta dscpnt+1
    pla
    tay
    jsr fingo
    ldy #0
    txa
    jmp jmper
leftd cmp (dscpnt),y
    tya
;@ rightd len
rightd clc
    sbc (dscpnt),y
    eor #255
    jmp rleft
midd beq gofuc
    dex
    txa
    pha
    clc
    ldx #0
    sbc (dscpnt),y
    bcs rleft2
    eor #255
    cmp faclo
    bcc rleft3
    lda faclo
    bcs rleft3
