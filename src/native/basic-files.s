; SETLFS and OPEN share the optional parameter parser. Preserve each call
; to SETLFS: an omitted parameter leaves the previous defaults in force.
;@ plsv paoc15
plsv lda #0
    jsr $ffbd
    ldx #1
    ldy #0
    jsr $ffba
    jsr paoc20
    jsr paoc15
    jsr optional
    ldy #0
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
    ldx #1
    ldy #0
    jsr $ffba
    jsr optional
    stx eormsk
    ldy #0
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
