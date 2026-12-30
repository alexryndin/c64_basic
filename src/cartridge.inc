; EasyFlash boots in Ultimax mode. Only the cartridge's own 256 bytes
; of RAM remain visible through all three memory configurations.
.import __GATE_LOAD__, __GATE_RUN__, __GATE_SIZE__
control = $de02
.segment "BOOT"
reset:
    sei
    cld
    ldx #$ff
    txs
    lda #$37
    sta $01
    lda #$2f
    sta $00
    lda #0
    sta $d011
    sta $de00
    ldx #<(__GATE_SIZE__-1)
@copy:
    lda __GATE_LOAD__,x
    sta __GATE_RUN__,x
    dex
    cpx #$ff
    bne @copy
    jmp startup
ignore:
    rti

.segment "VECTORS"
    .word ignore,reset,ignore

.segment "GATE"
startup:
    lda #4
    sta control             ; expose all RAM before the KERNAL memory test
    ldx #5
    stx $d016
    jsr $ff84               ; IOINIT
    jsr $ff87               ; RAMTAS
    jsr $ff8a               ; RESTOR
    jsr $ff81               ; CINT
    cli
    jsr $e453               ; BASIC V2: initv
    jsr initcz
    jsr initms
    jsr install
    ldx #$fb
    txs
    jmp ready

; The source and the temporary symbol table may be anywhere in BASIC
; memory, including under ROML. Restore the CPU flags returned by CHRGET.
chrget:
    lda #4
    sta control
    jsr rom_chrget
    jmp back
chrgot:
    lda #4
    sta control
    jsr rom_chrgot
    jmp back
read_text:
    lda #4
    sta control
    lda (txtptr),y
    jmp back
read_slot:
    lda #4
    sta control
    lda (slot),y
    jmp back
read_name:
    lda #4
    sta control
    lda (nameptr),y
    jmp back
getvar:
    lda #4
    sta control
    jsr ptrget
back:
    php
    pha
    lda #6
    sta control
    pla
    plp
    rts

; Every exit, including a BASIC error, returns with ROML switched off.
.macro leave entry, target
entry:
    lda #4
    sta control
    jmp target
.endmacro
leave newstt, rom_newstt
leave snerr, rom_snerr
leave fcerr, rom_fcerr
leave omerr, rom_omerr
leave warm, $e38b           ; NERROR starts with TXA and uses the original X
