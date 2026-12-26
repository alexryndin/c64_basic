; Five-bit characters for error text. Only the current character is held
; in A. No buffers in user RAM, and no executable code is unpacked.
;@ err01 okmsg
errnf=10
errsn=11
errrg=12
errod=13
errfc=14
errov=15
errom=16
errus=17
errbs=18
errdd=19
errdvo=20
errid=21
errtm=22
errls=23
errbd=24
errst=25
errcn=26
erruf=27
ervfy=28
erload=29
messages .incbin "messages.bin"
    .pushseg
    .segment "SPECIAL"
special .byte " '",0
    .popseg

;@ nerrox main1
nerrox txa
    pha
    jsr iorele
    jsr crdo
    jsr outqst
    pla
    tax
    lda #<messages
    sta index
    lda #>messages
    sta index+1
    ldy #0
    sty index2
geterr lda #$10
getbit lsr index2
    bne bitok
    pha
    lda (index),y
    iny
    bne :+
    inc index+1
:   sec
    ror
    sta index2
    pla
bitok ror
    bcc getbit
    beq endmsg
    cpx #1
    bne geterr
    lsr
    lsr
    lsr
    cmp #27
    bcs :+
    adc #64
    bne printmsg
; Period software enters the BASIC main loop at the stock address with the
; KERNAL switched out, relying on the JMP through IMAIN ($0302) alone.
main jmp (imain)
:   sbc #27        ;carry is still set from the CMP above
    tax
    lda special,x
    ldx #1
printmsg jsr outdo
    jmp geterr
endmsg dex
    bne geterr
    jsr stkini
    lda #<err
    ldy #>err
errfin jsr strout
    ldy curlin+1
    iny
    beq readyx
    jsr inprt
readyx lda #<reddy
    ldy #>reddy
    jsr strout
    lda #$80        ;direct messages on
    jsr setmsg      ;from kernal
nmain jsr inlin
    stx txtptr
    sty txtptr+1
    jsr chrget
    tax
    beq main
    ldx #255
    stx curlin+1
    bcc main1
    jsr crunch
    jmp gone
