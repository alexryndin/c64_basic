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
    txa                          ; CHANSTATUS reloads FA
    beq badin
    bne chanstatus
inputdev txa
    beq chanstatus
    jmp error7
badin
    jmp error6
serialchan cpx #0
    bne serialout
    jsr talkfa
    jmp chanstatus
serialout jsr listenfa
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
talkfa lda fa
    jsr talk
    lda sa
    bmi :+
    jmp tksa
:   jmp tkatn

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
;@ ld100 ld179
ld104 jsr cste1
    bcs ld190
    jsr luking
ld112 jsr faf
    bcc ld170
    beq ld190
    bcs ld90
ld170 lda status
    and #sperr
    sec
    bne ld190
    cpx #plf
    beq ld177
    cpx #blf
    bne ld112
    lda sa
    beq ld179
ld177 ldy #1
    lda (tape1),y
    sta memuss
    iny
    lda (tape1),y
    sta memuss+1
;@ nsave sv25
filedev lda fa
    cmp #4
    bcc localfile
    ldy fnlen
    bne validdev
    pla
    pla
    jmp error8
localfile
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
;@ sv100 sv105
sv102 jsr cste2
    bcs sv115
    jsr saving
;@ sv105 udtim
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
    beq sv115                   ; TWRT returned carry clear
    lda #eot
    jmp tapeh
    .segment "TIME"

; SAVING and SEARCHING FOR share the final MSG call and filename loop.
;@ luking outfn
saving lda msgflg
    bpl ld115
    ldy #ms11-ms1
    bne withname
luking lda msgflg
    bpl ld115
    ldy #ms5-ms1
    jsr msg
    lda fnlen
    beq ld115
withname jsr msg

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
