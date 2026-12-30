;@ patchs sqr
; Hi-Res BASIC copies NCRNCH and patches four instructions in its
; keyword search. Keep both halves of the search at their V2 offsets.
;@ kloop cmpspc
kloop lda bufofs,x
    bpl cmpspc
    cmp #pi
    beq stuffh
    bne skiphi
;@ cmpspc mustcr
cmpspc sta endchr
    cmp #34
    beq strng
    bit dores
    bvs stuffh
    cmp #'?'
    bne kloop1
    lda #printk
    bne stuffh
kloop1 eor #'!'
    ; Quoted strings and DATA have already been handled. Outside
    ; them, copy the rest of an assembler line verbatim, as for REM.
    beq asmtext
    jsr copychar
    bcc stuffh
    cmp #'*'                    ; includes NUL, space, $, % and parentheses
    bcc stuffh
;@ crunch crunch
; With the XOR above, '0'..';' map to $10..$1B in swapped pairs.
; No V2 keyword starts with X, Y or Z. X through ] and '_' map to
; $78..$7E; keep $7F (the exponentiation operator) in the search.
copychar cmp #$78
    bcs :+
    sbc #$10-1
    cmp #'<'-'0'
    .byte $2c
:   cmp #$7f
    lda endchr
    rts
;@ nodatt str1
; Only REM can give zero here. It sorts after DATA, hence C is set.
nodatt sbc #remtk-$3a
    bne kloop
asmtext sta endchr
;@ nthis nthis
skiphi inx
    bne kloop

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
; The file routines leave room for the boot suffix and one constant.
;@ words words
    .pushseg
    .segment "BOOTMSG"
;@ fremes fremes
    .popseg
;@ nmil nmil
bootconst
    .pushseg
    .segment "BOOTMSG"
;@ inprt inprt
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
rndsample jmp strnex
