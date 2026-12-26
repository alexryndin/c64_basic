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

;@ nerrox errfin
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
    lda #1
    sta index2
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
:   tax
    lda special-27,x
    ldx #1
printmsg jsr outdo
    jmp geterr
endmsg dex
    bne geterr
    jsr stkini
    lda #<err
    ldy #>err
