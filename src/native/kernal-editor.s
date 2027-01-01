; The screen is 40 columns wide, a logical line spans at most two rows.
;@ nxt1 dnline
; Both WLOGIC (through DSPP) and cursor-right already have PNTR in Y.
chkdwn cpy #llen-1
    beq dnline
    cpy #maxchr-1
    bne dwnbye

;@ scrol setpnt
; Keep SCROL at SYS 59626 (both Brotquest title programs).
rowpointers jsr setpnt
    jmp scolor
setpnt
    ; The stock table lookup leaves carry intact for STUPT and HOME.
    php
    cpx #nlines
    bcc :+
    ; A direct SCROL at HOME can wrap TBLX when row 0 is double.
    ; V2 then reads past LDTB2 into the unchanged IEC code.
    lda $ecf0,x
    bcs :++
:   txa
    jsr rowoffset
:   plp
    sta pnt
    lda ldtb1,x
    and #3
    ora hibase
    sta pnt+1
    rts

; Fold both directions of scrolling into one copy of the character,
; colour and line-continuation bit. SAL through EAH are consecutive.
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
; XAM2 patches the LDX operand at $E8F7 to zero in its RAM copy
; of KERNAL. INX then skips the top row holding the room title.
scro0 ldx #$ff
    dec tblx
    dec lsxp
    dec lintmp
    inx
scr10 txa
    tay
    iny
    jsr scrlin
    inx
    cpx #nlines-1
    bne scr10
    jsr clrln
    lda ldtb1,x
    tay                     ; stock SCROL returns the old last line link in Y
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
; Zero-page indexing wraps: $B0 + $FC ... $FF restores $AC ... $AF.
; INX leaves the CTRL comparison's carry and the return value in Y intact.
mlp42
pulind ldx #$fc
:   pla
    sta sal+4,x
    inx
    bne :-
    ldx tblx
    lda sal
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
    jsr rowpointers
    ; Copy just the continuation bit. Source and destination are
    ; different rows, even when scrolling a two-line logical line.
    asl ldtb1,x
    lda ldtb1,y
    asl
    ror ldtb1,x
    lsr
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
rowoffset sta pnt
    asl
    asl
    adc pnt
    asl
    asl
    asl
    rts

; Keep CLRln callable via SYS 59903 with the row number in X.
;@ clrln clr10
    .segment "CLEARLINE"
clrln ldy #llen-1
    jsr rowpointers
;@ clr10 dspp
clr10 lda color
    sta (user),y
    lda #$20
    sta (pnt),y
    dey
    bpl clr10
    rts
    .segment "DISPLAY"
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
    .segment "PRINTCHAR"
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

; Keep RETURN, DELETE and INSERT within branch range of the dispatch.
nxt1 ldx #0
    stx insrt
    stx rvs
    stx qtsw
    stx pntr
    jsr nxln
    jmp loop2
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

control cmp #13
    beq nxt1
    bit data
    bmi shifted
    ldx insrt
    bne inverse
    cmp #$14
    beq delete
    ldx qtsw
    bne inverse
    cmp #$12
    bne :+
    sta rvs
    beq doneprt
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
left jsr moveleft
doneprt jmp loop2
graph ora #$40
inverse jmp nc3

shifted ldx qtsw
    bne graph
    cmp #$14
    beq insert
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
    jmp setpntr             ; also store the column when $FF wraps to row 0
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
    jmp loop2
moveleft tya
    beq previous
    ; Y still holds PNTR. Only column 40 crosses a physical row.
    cpy #llen
    bne :+
    dec tblx
:   dey
    sty pntr
    rts
previous jmp bkln

;@ finput panic
; Finish VIC initialisation here so VPAN, PANIC and the keyboard loop
; all start at their original addresses. Keep the descending write order.
clearvic lda #0
:   sta vicreg-1,x
    dex
    bne :-
    rts
vpan jsr panic
    jmp nxtd

;@ ldtb2 talk
    .segment "SERIAL"
; CLALL2 resets DFLTO/DFLTN. VIC registers 0..16 start at zero;
; load the remaining registers from the table in the original order.
;@ panic lp2
panic ldx #3
    jsr clall2
initv ldx #30
px4 lda tvic-1,x
    sta vicreg+16,x
    dex
    bne px4
    ldx #17
    bne clearvic
;@ tvic runtb
tvic .byte $9b,55,0,0,0,$08,0,$14,$0f,0,0,0,0,0,0
    .byte 14,6,1,2,3,4,0,1,2,3,4,5,6,7
