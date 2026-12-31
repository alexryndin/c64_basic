; A = displacement (one line or one variable), X = address of the
; end pointer. Move [LOWTR, end) backwards in 256-byte chunks.
;@ bltu getstk
bltu ldy 0,x
    sty hightr
    clc
    adc 0,x
    sta highds
    ldy 1,x
    sty hightr+1
    bcc :+
    iny
:   sty highds+1
    jsr setend
    ; Stock BLTUC ($A3BF) also serves machine code that sets up the
    ; three pointers itself, e.g. copying character ROM into RAM.
bltuc lda hightr
    sec
    sbc lowtr
    sta index                   ; stock BLTUC also leaves the low count here
    tay                         ; partial chunk at the top
    beq prevpage
    bcs :+
    dec hightr+1
:   eor #$ff
    sec
    adc highds
    sta highds
    bcs :+
    dec highds+1
:   lda lowtr
    sta hightr
backcopy jsr copydown
prevpage dec highds+1
    ldx hightr+1
    dec hightr+1
    cpx lowtr+1
    bne backcopy
    lda highds
    ldy highds+1
    iny
    rts
; Y = byte count, zero means 256. Copy byte zero separately so DEY
; can control the loop directly, saving two cycles per byte.
copybyte lda (hightr),y
    sta (highds),y
copydown dey
    bne copybyte
    lda (hightr),y
    sta (highds),y
    rts

; Leave GETSTK, REASON and the error entry at their original addresses.
;@ fndlin fndlin
setend jsr reason
    sta strend
    sty strend+1
    rts
;@ grease zerita
grease jsr setend
    lda #0
    inc curtol+1
    ldy curtol
    beq deccur

;@ nodel lnkprg
nodel jsr runc
    jsr lnkprg
    lda buf
    beq tomain
    lda count
    ldx #vartab
    jsr bltu
    ldx #1
:   lda linnum,x
    sta buf-2,x
    lda strend,x
    sta vartab,x
    dex
    bpl :-
    ldy count
    dey

stolop lda buf-4,y
    sta (lowtr),y
    dey
    bpl stolop
fini jsr runc
    jsr lnkprg
; MAIN sits at its stock address, out of branch range for nodel.
tomain jmp main

;@ varok finptr
varok lda #7
    ldx #strend
    jsr bltu
    sta arytab
    sty arytab+1
    ldy #6
    lda #0
:   sta (lowtr),y
    dey
    cpy #1
    bne :-
    lda varnam+1
    sta (lowtr),y
    dey
    lda varnam
    sta (lowtr),y

; Name bits select five bytes for a real, three for a string and
; two for an integer. Reuse this calculation for each array reference.
;@ notfdd loppta
    .pushseg
    .segment "ARRAYSIZE"
itemsize ldx #5
    lda varnam
    bpl :+
    dex
:   lda varnam+1
    bpl :+
    dex
    dex
:   rts
    .popseg
notfdd jsr fmaptr
    jsr reason
    jsr itemsize
    stx curtol
    ldy #1
    sta (lowtr),y
    dey
    sty curtol+1
    lda varnam
    sta (lowtr),y
    ldy #4
    lda count
    sta (lowtr),y

; Delete a line by copying everything from the next link to VARTAB.
; Leave LOWTR pointing at the hole in case this is a replacement.
;@ main1 nodel
main1 jsr linget
    jsr crunch
    sty count
    jsr fndlin
    bcc nodel
    ; FNDLIN returns Y=1 on an exact match.
:   lda (lowtr),y
    sta index1,y
    lda lowtr,y
    sta index2,y
    dey
    bpl :-
    iny
mloop lda (index1),y
    sta (index2),y
    inc index2
    bne :+
    inc index2+1
:   lda #1
    jsr stepdesc
    cmp vartab
    bne mloop
    cpx vartab+1
    bne mloop
    lda index2
    sta vartab
    lda index2+1
    sta vartab+1

;@ cleart fload
cleart ldx #1
:   lda memsiz,x
    sta fretop,x
    lda vartab,x
    sta arytab,x
    sta strend,x
    dex
    bpl :-

; RUN starts before TXTTAB. RESTORE resets DATPTR to the same address.
;@ stxtpt list
stxtpt jsr restor
    sta txtptr
    sty txtptr+1
    rts

; Test the string address against FRETOP and the descriptor against
; VARTAB with one unsigned 16-bit comparison each.
;@ getspt dntcpy
getspt ldy #1
    lda (facmo),y
    cmp fretop
    iny
    lda (facmo),y
    sbc fretop+1
    bcc dntcpy
    lda facmo
    cmp vartab
    lda faclo
    sbc vartab+1
    bcs copy
; Only descriptors in the variable or array areas need a copy. FREEDESC
; returns their fields without changing the stack of temporary strings.
; Both paths to DNTCPY have carry clear.
;@ dntcpy copyc
dntcpy lda facmo
    ldy faclo
    bcc copyc
copy ldy #0
    lda (facmo),y
    jsr strini
    jsr freedesc
    jsr movdo
    lda #<dsctmp                ; MOVDO returns Y=0, including empty strings
;@ copyc printn
copyc sta dscpnt
    sty dscpnt+1
    jsr fretms
    ldy #2
:   lda (dscpnt),y
    sta (forpnt),y
    dey
    bpl :-
    rts

; Exchange the statement and input cursors on entry and exit. During
; conversion only TXTPTR is live, including for READ and GET#.
;@ trmok datlop
trmok jsr swapinput
    beq varend
    jsr chkcom
    jmp inloop
;@ read read
swapinput ldx #2
:   lda txtptr-1,x
    ldy inpptr-1,x
    sta inpptr-1,x
    sty txtptr-1,x
    dex
    bne :-
    jmp chrgot

; Save the array's flags while evaluating each subscript. Restore them
; before pushing the result: the indices then have their final stack
; order without swapping the flags past each new pair of bytes.
;@ isary lopfda
isary ldy #0
indlop tya
    pha
    lda dimflg
    ora intflg
    pha
    lda valtyp
    pha
    lda varnam+1
    pha
    lda varnam
    pha
    jsr intidx
    pla
    sta varnam
    pla
    sta varnam+1
    pla
    sta valtyp
    pla
    sta intflg
    and #127
    sta dimflg
    pla
    tay
    lda indice
    pha
    lda indice+1
    pha
    iny
    jsr iscomma
    beq indlop
    sty count
    jsr chkcls
    ldx arytab
    lda arytab+1

; For each array header, LOWTR cannot exceed STREND.
;@ lopfda lopfdv
lopfda stx lowtr
    sta lowtr+1
    cpx strend
    sbc strend+1
    bcs notfdd

; Array bounds are stored high byte first. Compare low then high
; with borrow, leaving Y on the low byte and X holding the subscript.
;@ inlpnm inlpn1
inlpnm sta curtol+1
    iny
    iny
    pla
    tax
    sta indice
    cmp (lowtr),y
    dey
    pla
    sta indice+1
    sbc (lowtr),y
    iny
    bcc inlpn1
bserr7 jmp bserr
omerr1 jmp omerr

; Keep the high byte in A, and the low byte in DECCNT during
; multiplication. UMULT returns high in both A and Y, low in X.
;@ umultd fre
umultd sta addend+1
    ldx #16
    lda #0
    sta deccnt
umultc asl deccnt
    rol
    bcs omerr1
    asl curtol
    rol curtol+1
    bcc umlcnt
    tay
    clc
    lda deccnt
    adc addend
    sta deccnt
    tya
    adc addend+1
    bcs omerr1
umlcnt dex
    bne umultc
    ldx deccnt
    tay
    rts

; Preserve carry (STOP versus END) while saving both pointers.
;@ stopc diris
stopc bne contrt
    ldx curlin+1
    inx
    beq diris
    ldx #1
:   lda txtptr,x
    sta oldtxt,x
    lda curlin,x
    sta oldlin,x
    dex
    bpl :-

;@ cont run
cont bne contrt
    ldx #errcn
    ldy oldtxt+1
    beq control_error
    ldx #1
:   lda oldtxt,x
    sta txtptr,x
    lda oldlin,x
    sta curlin,x
    dex
    bpl :-
contrt rts
; CONT, GOTO and RETURN can all reach the same error exit before RUN.
userr ldx #errus
control_error jmp error
