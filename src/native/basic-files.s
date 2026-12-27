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
paoc lda #0
    jsr $ffbd
    jsr paoc32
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
    jsr paoc30
    bne paoc15
optional jsr chrgot
    beq skiparg
    jsr paoc30
    jmp getbyt
paoc20 jsr chrgot
    bne paocx
skiparg pla
    pla
paocx rts
paoc30 jsr chkcom
paoc32 jsr chrgot
    bne paocx
    jmp snerr
defaultdev ldx #1
    ldy #0
    jmp $ffba
