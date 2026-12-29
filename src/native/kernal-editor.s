; The screen is 40 columns wide, a logical line spans at most two rows.
; Both callers of CHKBAK have already excluded column zero.
;@ chkbak dnline
chkbak lda pntr
    cmp #llen
    bne dwnbye
    dec tblx
    rts
chkdwn lda pntr
    cmp #llen-1
    beq dnline
    cmp #maxchr-1
    bne dwnbye

; Fold both directions of scrolling into one copy of the character,
; colour and line-continuation bit. SAL through EAH are consecutive.
;@ scrol setpnt
newlin ldx tblx
bmt1 inx
    lda ldtb1,x
    bpl bmt1
    stx lintmp
    cpx #nlines
    bcc savescr
    jsr scrol
    ldx lintmp
    dex
    dec tblx
    jmp wlog30
scrol sec
savescr ldy #3
:   lda sal,y
    pha
    dey
    bpl :-
    bcc scroll_down
scro0 dec tblx
    dec lsxp
    dec lintmp
    ldx #0
scr10 txa
    tay
    iny
    jsr scrlin
    inx
    cpx #nlines-1
    bne scr10
    jsr clrln
    lda ldtb1,x
    ora #$80
    sta ldtb1,x
    lda ldtb1
    bpl scro0
    inc tblx
    inc lintmp
    lda #$7f
    sta colm
    lda rows
    cmp #$fb
    bne mlp42
    ldy #0
mlp4 nop
    dex
    bne mlp4
    dey
    bne mlp4
    sty ndx
mlp42 ldx tblx
pulind ldy #0
:   pla
    sta sal,y
    iny
    cpy #4
    bne :-
    rts
scroll_down ldx #nlines-1
scd10 cpx lintmp
    beq scr40
    txa
    tay
    dey
    jsr scrlin
    dex
    bne scd10
scr40 jsr clrln
    jsr wlog30
    jmp pulind

scrlin tya
    jsr rowoffset
    sta sal
    sta eal
    jsr setpnt
    jsr scolor
    ; Copy just the continuation bit. Source and destination are
    ; different rows, even when scrolling a two-line logical line.
    asl ldtb1,x
    lda ldtb1,y
    asl
    ror ldtb1,x
    lda ldtb1,y
    and #3
    ora #>viccol
    sta eah
    and #3
    ora hibase
    sta sah
    ldy #llen-1
scd20 lda (sal),y
    sta (pnt),y
    lda (eal),y
    sta (user),y
    dey
    bpl scd20
    rts

;@ setpnt clrln
setpnt txa
    jsr rowoffset
    sta pnt
    lda ldtb1,x
    and #3
    ora hibase
    sta pnt+1
    rts
rowoffset sta pnt
    asl
    asl
    adc pnt
    asl
    asl
    asl
    rts

; Keep CLRln callable via SYS 59903 with the row number in X.
;@ clrln clrln
    .pushseg
    .segment "CLEARLINE"
;@ clr10 dspp
clr10 lda color
    sta (user),y
    lda #$20
    sta (pnt),y
    dey
    bpl clr10
    rts
    .popseg
;@ cpatch fpatch
;@ wlog30 findst
wlog30 asl ldtb1,x
    lsr ldtb1,x
    lda ldtb1+1,x
    ora #$80
    sta ldtb1+1,x
    lda #maxchr-1
    sta lnmx
; Control characters share a dispatch for both PETSCII ranges. Keep
; quote/insert precedence (DEL in quotes and INS in insert mode).
;@ prt nxln
prt pha
    sta data
    txa
    pha
    tya
    pha
    lda #0
    sta crsw
    ldy pntr
    lda data
    and #$7f
    cmp #$20
    bcc control
    bit data
    bpl printable
    cmp #$7f
    bne :+
    lda #$5e
:   jmp nxt33
printable cmp #$60
    bcc :+
    and #$df
    bne :++
:   and #$3f
:   jsr qtswc
    jmp nxt3
control cmp #13
    bne :+
    jmp nxt1
:   bit data
    bmi shifted
    ldx insrt
    bne inverse
    cmp #$14
    bne :+
    jmp delete
:
    ldx qtsw
    bne inverse
    cmp #$12
    bne :+
    sta rvs
    jmp loop2
:
    cmp #$13
    bne :+
    jsr nxtd
    bne doneprt
:   cmp #$1d
    beq right
    cmp #$11
    beq down
colr1 jsr chkcol
    jmp lower
shifted ldx qtsw
    bne graph
    cmp #$14
    bne :+
    jmp insert
:
    ldx insrt
    bne graph
    cmp #$11
    beq up
    cmp #$12
    beq reverseoff
    cmp #$1d
    beq left
    cmp #$13
    bne :+
    jsr clsr
    bne doneprt
:   ora #$80
    bne colr1
graph ora #$40
inverse jmp nc3

right jsr chkdwn
    cpy lnmx
    bcs wrap
    inc pntr
    bne doneprt
wrap jsr wlog10
    beq doneprt
down tya
    adc #llen-1
    cmp lnmx
    bcc downone
    beq downone
:   sbc #llen
    bcs :-
    adc #llen
    sta pntr
    jsr nxln
    bne doneprt
downone inc tblx
    bne setpntr
up ldx tblx
    beq doneprt
    dec tblx
    tya
    sec
    sbc #llen
    bcs setpntr
    jsr stupt
    bne doneprt
reverseoff lda #0
    sta rvs
    .byte $2c
setpntr sta pntr
doneprt jmp loop2

left jsr moveleft
    jmp loop2
moveleft tya
    beq previous
    jsr chkbak
    dey
    sty pntr
    rts
previous jmp bkln
delete tya
    bne :+
    jsr bkln
    jmp blank
:   jsr moveleft
    jsr scolor
bk15 iny
    lda (pnt),y
    dey
    sta (pnt),y
    iny
    lda (user),y
    dey
    sta (user),y
    iny
    cpy lnmx
    bne bk15
    beq blank
insert ldy lnmx
    lda (pnt),y
    cmp #' '
    bne ins3
    cpy pntr
    bne ins1
ins3 cpy #maxchr-1
    beq doneprt
    jsr newlin
ins1 ldy lnmx
    jsr scolor
ins2 dey
    lda (pnt),y
    iny
    sta (pnt),y
    dey
    lda (user),y
    iny
    sta (user),y
    dey
    cpy pntr
    bne ins2
    inc insrt
blank lda #' '
    sta (pnt),y
    lda color
    sta (user),y
    jmp loop2

;@ finput panic
vpan jsr panic
    jmp nxtd

;@ ldtb2 talk
    .segment "SERIAL"
; CLALL2 resets DFLTO/DFLTN. VIC registers 0..16 start at zero;
; load the remaining registers from the table in the original order.
;@ panic lp2
panic ldx #3
    jsr clall2
initv ldx #47
px4 lda #0
    cpx #18
    bcc :+
    lda tvic-18,x
:   sta vicreg-1,x
    dex
    bne px4
    rts
;@ tvic runtb
tvic .byte $9b,55,0,0,0,$08,0,$14,$0f,0,0,0,0,0,0
    .byte 14,6,1,2,3,4,0,1,2,3,4,5,6,7
