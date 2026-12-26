; CHKIN and CHKOUT share the lookup, special-device dispatch and
; serial status check. X selects DFLTN (0) or DFLTO (1).
;@ nchkin nclose
nchkin lda #0
    .byte $2c
nckout lda #1
    pha
    jsr lookup
    beq :+
    pla
    jmp error3
:   jsr jz100
    pla
    tax
    lda fa
    cmp #3
    beq setchan
    bcs serialchan
    cmp #2
    bne localchan
    dex
    beq :+
    jmp cki232
:   jmp cko232
localchan lsr
    bcc inputdev
    lda sa
    cmp #$60
    beq inputdev
    dex
    bmi badin
    inx
    bne chanstatus
inputdev txa
    beq chanstatus
    jmp error7
badin
    jmp error6
serialchan cpx #0
    bne serialout
    jsr talk
    lda sa
    bpl :+
    jsr tkatn
    jmp chanstatus
:   jsr tksa
    jmp chanstatus
serialout jsr listn
    lda sa
    bpl :+
    jsr scatn
    bne chanstatus
:   jsr secnd
chanstatus lda fa
    bit status
    bpl setchan
    jmp error5
setchan sta dfltn,x
    clc
    rts

; Both OPEN and LOAD accept an empty filename to find any tape header.
;@ op155 op200
op155 lda sa
    and #$f
    bne op200
    jsr cste1
    bcs op180
    jsr luking
    jsr faf
    bcc op171
    beq op180
    jmp error4

; Validate the device only once for LOAD and SAVE. Device 1 is tape;
; a serial device needs a filename. Preserve X for LOAD's SA.
;@ nload ld25
nload sta verck
    lda #0
    sta status
    jsr filedev
    bcc ld104
    ldy fnlen
    bne ld25
    jmp error8
;@ ld100 ld170
ld104 jsr cste1
    bcs ld190
    jsr luking
ld112 jsr faf
    bcc ld170
    beq ld190
    bcs ld90
;@ nsave sv25
filedev lda fa
    cmp #4
    bcs validdev
    cmp #1
    bne badtape
    jsr zzz
    bcc badtape
    clc
validdev rts
badtape pla
    pla
    jmp error9
nsave jsr filedev
    bcc sv102
    lda #$61
    sta sa
    ldy fnlen
    bne sv25
    jmp error8
;@ sv100 sv105
sv102 jsr cste2
    bcs sv115
    jsr saving
;@ sv105 sv110
sv105 lda sa
    and #1
    asl
    adc #blf
    jsr tapeh
    bcs sv115
    jsr twrt
    bcs sv115
    lda sa
    and #2
    beq sv110
    lda #eot
    jmp tapeh

;@ ld179 ld180
ld179 ldy #1
    lda memuss
    sta stal
    sbc (tape1),y
    tax
    iny
    lda memuss+1
    sta stah
    sbc (tape1),y
    pha
    iny
    txa
    clc
    adc (tape1),y
    sta eal
    iny
    pla
    adc (tape1),y
    sta eah
    jsr loding
    jsr trd
    .byte $24
