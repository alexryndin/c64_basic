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

; Keep the original ERRFIN, READYX, JMP (IMAIN) and NMAIN together.
; The bit reader fits after NMAIN's JMP GONE, within branch range.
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
    sty index2
    beq geterr
specialchar lda special-27,x
printmsg ldx #1
    jsr outdo
    bcc geterr              ; OUTCH takes the error exit on carry set
endmsg dex
    bne geterr
    jsr stkini
    lda #<err
    ldy #>err

;@ main1 main1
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
    tax
    cmp #27
    bcs specialchar
    adc #64
    bne printmsg
