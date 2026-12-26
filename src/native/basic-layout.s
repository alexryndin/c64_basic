;@ patchs sqr
; The normal vectors still point at the interpreter. Only a leading !
; bypasses tokenization, just as REM does after its keyword.
;@ ncrnch kloop
ncrnch ldx txtptr
    ldy #4
    sty dores
    lda bufofs,x
    eor #'!'                    ; ASMTEXT needs zero; KLOOP reloads A
    beq asmtext
;@ nodatt str1
nodatt sec
    sbc #remtk-$3a
    bne kloop
asmtext sta endchr

; Keep the fall-through from FOR to NEWSTT even for an empty line tail.
;@ dircn1 gone
dircn1 jsr lineheader
;@ glet morsts
glet cmp #('!' ^ $80)
    bne :+
    jmp assemble_line
:   jmp let
;@ addon addon
    beq addon                   ; DATAN stops on an equal comparison
lineheader iny
    lda (txtptr),y
    sta curlin
    iny
    lda (txtptr),y
    sta curlin+1

;@ okmsg okmsg
    .pushseg
    .segment "SHORTMSG"
;@ err err
    .segment "ERRMSG"
;@ intxt intxt
    .segment "INMSG"
;@ reddy reddy
    .popseg

; The final four bytes of -32768 also start the constant 0.5.
;@ n32768 flpint
;@ fhalf fhalf
n32768 .byte 144
;@ tenc tenc
    .pushseg
    .segment "TEN"
;@ div10 div10
    .popseg
;@ abs abs
    .pushseg
    .segment "ABSVAL"
;@ fcomp fcomp
    .popseg

; Toggle the delimiter between colon and zero at each quote.
; REM starts with zero and therefore always goes to the line end.
;@ remn if
remn ldx #0
    stx charac
    ldy #0
remer lda (txtptr),y
    beq remrts
    cmp charac
    beq remrts
    iny
    cmp #34
    bne remer
    txa
    eor charac
    sta charac
    bpl remer

; IOBASE is fixed at CIA1 on the C64. Keep the order of the four
; hardware reads, including the time-of-day tenths and seconds.
;@ rnd qsetnr
rnd jsr sign
    bmi rnd1
    bne qsetnr
    lda $dc04
    sta facho
    lda $dc05
    sta facmo
    lda $dc08
    sta facmoh
    lda $dc09
    sta faclo
    jmp strnex
