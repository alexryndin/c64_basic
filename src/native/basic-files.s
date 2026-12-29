; Let JSR push the SYS return address before loading the user registers.
;@ csys csave
csys jsr frmnum
    jsr getadr
    jsr syscall
    php
    sta sareg
    stx sxreg
    sty syreg
    pla
    sta spreg
    rts
syscall lda spreg
    pha
    lda sareg
    ldx sxreg
    ldy syreg
    plp
    jmp (linnum)

; SETLFS and OPEN share the optional parameter parser. Preserve each call
; to SETLFS: an omitted parameter leaves the previous defaults in force.
;@ plsv paoc15
plsv lda #0
    jsr $ffbd
    jsr defaultdev
    jsr paoc20
    jsr paoc15
    ; QINT clears Y and CHRGOT preserves it: GETBYT returns Y=0 for SETLFS.
    jsr optional
    stx andmsk
    jsr $ffba
    jsr optional
    txa
    tay
    ldx andmsk
    jmp $ffba
optional jsr chrgot
    beq skiparg
    jmp combyt
paoc20 jsr chrgot
    bne paocx
skiparg pla
    pla
paocx rts
defaultdev ldx #1
    ldy #0
    jmp $ffba
paoc lda #0
    jsr $ffbd
    ; GETBYT and FRMEVL both fetch the expression themselves. They
    ; reject an empty field, including a trailing comma, via SYNCHR.
    jsr getbyt
    stx andmsk
    txa
    jsr defaultdev
    jsr optional
    stx eormsk
    lda andmsk
    cpx #3
    bcc setspec
    dey
setspec jsr $ffba
    jsr optional
    txa
    tay
    ldx eormsk
    lda andmsk
    jsr $ffba
    jsr paoc20
    jsr chkcom
    ; Fall through to PAOC15 to parse the file name.
