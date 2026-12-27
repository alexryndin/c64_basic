; QINT leaves a positive nine-digit integer in FAC. As in V2, alternate
; subtraction and addition: the first overshoot is the starting value
; for the following digit. TI$ uses the same loop with jiffy weights.
;@ fout8 fout11
fout8 ldy #9
foutim ldx #'0'-1
fout2 clc
    lda faclo
    adc weights-1,y
    sta faclo
    lda facmo
    adc weightslo-1,y
    sta facmo
    lda facmoh
    adc weightsmid-1,y
    sta facmoh
    lda facho
    adc weightshi-1,y
    sta facho
    inx
    eor weightshi-1,y
    bmi fout2
    txa
    bcc :+
    ; A positive step counts down from ten. Carry is set on crossing
    ; zero and remains set after converting the count to ASCII.
    eor #$ff
    adc #'0'+10
:   ldx fbufpt
    inx
    sta a:fbuffr-1,x
    dec deccnt
    bne :+
    lda #'.'
    inx
    sta a:fbuffr-1,x
:   stx fbufpt
    ldx #0
    bcc :+
    ldx #'0'-1
:   dey
    beq fouldy
    cpy #9
    bne fout2
fouldy ldy fbufpt

; Store one column per byte so all four additions use the same index.
;@ err01 err01
    .macro column shift
        .byte <(-1 >> shift), <(10 >> shift), <(-100 >> shift)
        .byte <(1000 >> shift), <(-10000 >> shift), <(100000 >> shift)
        .byte <(-1000000 >> shift), <(10000000 >> shift), <(-100000000 >> shift)
        .byte <(60 >> shift), <(-600 >> shift), <(3600 >> shift)
        .byte <(-36000 >> shift), <(216000 >> shift), <(-2160000 >> shift)
    .endmacro
;@ foutbl cksma0
    ; Undefined numeric variables refer to ZERO. Although V2 ignores
    ; the last two bytes, an assignment copies them into BASIC RAM.
    .byte $fa,$0a
weights
    column 0
    .pushseg
    .segment "WEIGHTSLO"
weightslo
    column 8
    .segment "WEIGHTSMID"
weightsmid
    column 16
    .segment "RADICES"
weightshi
    column 24
    .popseg
