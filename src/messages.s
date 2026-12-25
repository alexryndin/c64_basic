; Experimental replacement for err01..errtab and nerrox in 901226-01.
; All following BASIC entry points retain their original addresses.
ptr = $22
buffer = $24
letter = $25

messages:
    .incbin "messages.bin"
special:
    .byte " '",0
decode:
    ; X counts messages remaining, Y indexes the packed stream.
    lda #<messages
    sta ptr
    lda #>messages
    sta ptr+1
    ldy #0
    lda #1
    sta buffer
@char:
    ; Sentinel starts in bit 4 and exits through carry after five bits.
    lda #$10
    sta letter
@bit:
    lsr buffer
    bne @ready
    lda (ptr),y
    iny
    bne :+
    inc ptr+1
:   sec
    ror
    sta buffer
@ready:
    ror letter
    bcc @bit
    lda letter
    beq @end
    cpx #1
    bne @char
    lsr
    lsr
    lsr
    cmp #27
    bcs @special
    adc #64
    bne @print
@special:
    tax
    lda special-27,x
    ldx #1
@print:
    jsr $ab47               ; OUTDO preserves X,Y
    jmp @char
@end:
    dex
    bne @char
    jmp $a462               ; STKINI and normal error suffix
free_begin:
    .res $a364-$a19e-(*-messages), $aa
    .incbin "basic.bin", $364, $43a-$364
nerrox:
    txa
    pha
    jsr $ffcc               ; CLRCHN
    lda #0
    sta $13
    jsr $aad7               ; CRDO
    jsr $ab45               ; OUTQST
    pla
    tax
    jmp decode
free_tail:
    .res $a462-$a43a-(*-nerrox), $aa
