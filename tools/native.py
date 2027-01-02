"""Build paired, directly executable BASIC and KERNAL ROMs from the pinned sources."""
from pathlib import Path
import re
import subprocess
import sys

root = Path.cwd()
out = root / "build/native"
rom = root / ".deps/c64rom"
bin_dir = root / ".deps/cc65/bin"
src = root / "src/native"
out.mkdir(parents=True, exist_ok=True)


def sources(part, trial=False):
    """Replace half-open label ranges; keep the dependency checkout pristine."""
    directory = rom / part
    text = re.sub(r'^\.include "(.+?)"', lambda m: (directory / m[1]).read_text(),
                  (directory / (part + ".s")).read_text(), flags=re.M)
    labels = {m[1]: m.start() for m in re.finditer(r"^(\w+)\b", text, re.M)}
    edits = []
    for file in sorted(src.glob(f"{part}-*.s")):
        sections = re.split(r"^;@ (\w+) (\w+)\s*$", file.read_text(), flags=re.M)
        for i in range(1, len(sections), 3):
            start, end, code = sections[i:i+3]
            edits.append((labels[start], labels[end], code))
    last = len(text)
    for start, end, code in sorted(edits, reverse=True):
        assert start <= end <= last, (part, start, end)
        text = text[:start] + code + "\n" + text[end:]
        last = start
    if part == "basic":
        text = place_basic(basic(text), trial)
        if trial:
            # Parked blocks need not keep their tables inside one page.
            text = re.sub(r"^[ \t]*\.assert >.*\n", "", text, flags=re.M)
        text += '\n;@@ASSEMBLER\nNATIVE = 1\n.include "assembler.s"\n'
    else:
        text = kernal(text)
    (out / f"{part}.s").write_text(text)
    result = subprocess.run([bin_dir / "ca65", "-g", "-I", src, "-I", root / "build",
                             "-I", root / "src", "--bin-include-dir", root / "build",
                             f"{part}.s", "-l", f"{part}.lst"], cwd=out,
                            capture_output=True, text=True)
    errors = [line for line in result.stderr.splitlines() if "Error" in line]
    if errors and trial and all("Range error" in e for e in errors):
        # In the bare skeleton a branch may span a block that the plan moves
        # away. Keep its bytes as a placeholder: the size is what is measured.
        lines = (out / f"{part}.s").read_text().splitlines(keepends=True)
        for error in errors:
            number = int(re.search(r"\((\d+)\)", error)[1])
            indent, label, mnemonic, target = re.match(
                r"(\s*)(\w+\s+)?(b\w\w)\s+(\w+)", lines[number - 1]).groups()
            lines[number - 1] = f"{indent}{label or ''}.byt $00,$00 ;@@R {mnemonic} {target}\n"
        (out / f"{part}.s").write_text("".join(lines))
        result = subprocess.run([bin_dir / "ca65", "-g", "-I", src, "-I", root / "build",
                                 "-I", root / "src", "--bin-include-dir", root / "build",
                                 f"{part}.s", "-l", f"{part}.lst"], cwd=out,
                                capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr[-2000:])


def layout(areas):
    # Keep upstream RAM/zero page definitions. Place code into ROM only.
    config = (rom / "rom.cfg").read_text()
    memory = config.split("# ROM A000")[0]
    segments = "SEGMENTS {" + config.split("SEGMENTS {")[1].split("LOBASIC:")[0]
    for start, stop, names in areas:
        area = f"R{start:04X}"
        bank = "scratch" if start < 0xa000 else "basic" if start < 0xc000 else "kernal"
        memory += (f'{area}: start=${start:04x}, size=${stop-start:04x}, '
                   f'fill=yes, fillval=$aa, file="{bank}.bin";\n')
        for name in names.split():
            segments += f'{name}: load={area}, type=ro;\n'
    return memory + "}\n" + segments + "}\n"


def link(areas):
    (out / "native.cfg").write_text(layout(areas))
    subprocess.run([bin_dir / "ld65", "-C", "native.cfg", "-o", "rom.bin",
                    "basic.o", "kernal.o", "-Ln", "rom.lbl", "-m", "rom.map"],
                   cwd=out, check=True)
    # Segment list: name -> (size, end)
    return {m[1]: (int(m[3], 16), int(m[2], 16))
            for m in re.finditer(r"^(\w+) +[0-9A-F]{6} +([0-9A-F]{6}) +([0-9A-F]{6}) ",
                                 (out / "rom.map").read_text(), re.M)}


def read_labels(path):
    found = {}
    for line in path.read_text().splitlines():
        _, addr, label = line.split()
        found.setdefault(label[1:], []).append(int(addr, 16))
    return found


def rewrite(text, *rules):
    """Local substitutions, checked against the pinned source."""
    for before, after in rules:
        # Match instructions, ignoring indentation and trailing comments.
        pattern = r'(?:[ \t]*(?:;[^\n]*)?\n)+[ \t]*'.join(
            r'[ \t]+'.join(map(re.escape, line.split())) for line in before.split("|"))
        code = after.split("|")
        for i in range(1, len(code)):
            if re.match(r"(\w{3}\b|\.)", code[i]):
                code[i] = "\t" + code[i]
        text, count = re.subn(r'(?<!\w)' + pattern + r'(?=[ \t]*(?:;|$))',
                              "\n".join(code), text, flags=re.M)
        if not count:
            raise ValueError(before)
    return text


def basic(text):
    return rewrite(text,
        # Use the same variable lookup for LET, INPUT and NEXT.
        ("let jsr ptrget|sta forpnt|sty forpnt+1", "let jsr getdest"),
        ("inloop jsr ptrget|sta forpnt|sty forpnt+1", "inloop jsr getdest"),
        ("getfor jsr ptrget|stxfor sta forpnt|sty forpnt+1|jsr fndfor",
         "getfor jsr getdest|nextloop jsr fndfor"),
        ("lda #<ldfone|ldy #>ldfone|sta index1|sty index1+1|jmp forpsh",
         "jsr pushlimit"),
        ("oneon jsr sign|jsr pushf", "oneon jsr sign|sta facsgn|jsr pushf"),
        # FOR prevents subscripts and integer names until PTRGET clears SUBFLG.
        ("for lda #128|sta subflg", "for sec|ror subflg"),
        # CMP #pi already cleared carry for every token other than PI.
        ("bit dores|bmi ploop|sec|sbc #127", "bit dores|bmi ploop|sbc #126"),
        ("next bne getfor|ldy #0|beq stxfor",
         "getdest jsr ptrget|sta forpnt|sty forpnt+1|rts|next bne getfor|lda #0|sta forpnt+1|beq nextloop"),
        # NEXT: FNDFOR's matching CMP sets carry. Both fields fit in page
        # one. Point INDEX2 at the limit, then back up six bytes to the
        # step using the clear carry from ADC.
        ("havfor txs|txa|clc|adc #4|pha|adc #5+addprc|sta index2|pla",
         "havfor txs|txa|adc #8+addprc|sta index2|sbc #4+addprc"),
        # MOVFM preserves the stack index. ASC has X=0 from LEN1.
        ("jsr movfm|tsx|lda addprc+264,x", "jsr movfm|lda addprc+264,x"),
        ("asc jsr len1|beq gofuc|ldy #0|lda (index1),y", "asc jsr len1|beq gofuc|lda (index1,x)"),
        ("iodone lda channl", "iodone"),
        # GET starts with an empty buffer. In GET's string path X wraps
        # from <(BUF-1) to zero. SWAPINPUT leaves X=0 at VAREND.
        ("gettty ldx #<zz2|zz3=buf+2|ldy #>zz3|lda #0|sta buf+1",
         "gettty ldx #0|stx buf+1|inx|zz3=buf+2|ldy #>zz3"),
        ("inx|stx txtptr|lda #0|sta charac", "inx|stx txtptr|txa|sta charac"),
        ("varend lda inpptr|ldy inpptr+1|ldx inpflg|bpl vary0|jmp resfin|vary0 ldy #0|lda (inpptr),y",
         "varend bit inpflg|bpl vary0|lda inpptr|ldy inpptr+1|jmp resfin|vary0 lda (inpptr,x)"),
        # Only pages zero and two need a copy. GARBA2 returns with
        # carry set from the final comparison against STREND.
        ("ldx strng1+1|bcc strst2|inx|strst2 stx strng2+1|lda strng1+1|beq strcp|cmp #bufpag|bne putnew",
         "lda strng1+1|tax|bcc strst2|inx|strst2 stx strng2+1|and #255-bufpag|bne putnew"),
        ("jsr garba2|lda #128|sta garbfl", "jsr garba2|ror garbfl"),
        ("movstr stx index|sty index+1", "movstr jsr fretrt"),
        # Return through the same TXTPTR store on INPUT retry and RUN.
        ("stxtpt jsr restor|sta txtptr", "stxtpt jsr restor|settext sta txtptr"),
        ("jsr strout|lda oldtxt|ldy oldtxt+1|sta txtptr|sty txtptr+1|rts",
         "jsr strout|lda oldtxt|ldy oldtxt+1|jmp settext"),
        # NORMAL returns Y=0, the page of the five-byte RND seed.
        ("ldx #<rndx|ldy #>rndx|gmovmf jmp movmf", "ldx #<rndx|gmovmf jmp movmf"),
        ("neval lda #0|sta valtyp", "neval ldx #0|stx valtyp"),
        ("eval2 jsr isletc|bcc *+5|jmp isvar", "eval2 jsr isletc|bcs isvar"),
        ("jsr fcomp|tax|jmp qcomp", "jsr fcomp|jmp relation"),
        # NEVAL has X=0 and handles unary signs separately. $90 marks
        # tokenized hex; like $10 it has four trailing zero bits.
        ("cmp #pi|bne qdot", "cmp #'['|beq tokenhex|cmp #pi|bne qdot"),
        ("ora #128|sta subflg|jsr ptrgt2", "tax|ora #128|sta subflg|sta varnam|txa|jsr ptrgt2"),
        ("inloop jsr getdest|lda txtptr|ldy txtptr+1|sta vartxt|sty vartxt+1|ldx inpptr|ldy inpptr+1|stx txtptr|sty txtptr+1|jsr chrgot",
         "inloop jsr getdest|jsr swapinput"),
        ("sta buf-5,y|lda buf-5,y|beq crdone|sec", "sta buf-5,y|cmp #0|beq crdone"),
        ("lda #$ff|sta valtyp|bne turnon", "dec valtyp|bne turnon"),
        ("sec|ora subflg|sbc #40", "ora subflg|cmp #40"),
        ("jsr chrgot|tax|cpx #datatk|bne datlop|jmp datbk1",
         "jsr chrgot|cmp #datatk|bne datlop|beq datbk1"),
        ("jsr frestr|ldx index1|ldy index1+1|jmp $ffbd", "jsr frestr|jmp $ffbd"),
        ("lda txtptr|ldy txtptr+1|adc #0|bcc nowge1|iny|nowge1 jsr strlt2", "jsr getstr|jsr strlt2"),
        ("strtxt lda txtptr|ldy txtptr+1|adc #0|bcc strtx2|iny|strtx2 jsr strlit",
         "strtxt jsr getstr|jsr strlit"),
        ("eval jmp (ieval)", "getstr lda txtptr|ldy txtptr+1|adc #0|bcc :+|iny|: rts|tokenhex stx sgnflg|ldy #$90|jmp hex_value|eval jmp (ieval)"),
        ("jsr fout|jsr strlit|jsr strprt", "jsr fout|jsr strout"),
        # A semicolon is the common PRINT separator. TAB and SPC still
        # reach TABER with carry set and clear respectively.
        ("cmp #tabtk|beq taber|cmp #spctk|clc|beq taber|cmp #44|beq comprt|cmp #59|beq notabr",
         "cmp #59|beq notabr|cmp #tabtk|beq taber|cmp #spctk|clc|beq taber|cmp #44|beq comprt"),
        ("jsr iodone|jmp data", "jsr iodone|nodata jmp data"),
        # Share common parser sequences. CHRGET returns carry clear for a digit.
        ("onglp1 jsr chrget|jsr linget", "onglp1 jsr linenum"),
        ("linget ldx #0", "linenum jsr chrget|linget ldx #0"),
        # A backwards GOTO searches from TXTTAB and needs no scan to
        # the end of the current line. Only forward jumps use REMN's Y.
        ("jsr remn|sec|lda curlin|sbc linnum|lda curlin+1|sbc linnum+1|bcs luk4it",
         "lda curlin|cmp linnum|lda curlin+1|sbc linnum+1|bcs luk4it|jsr remn"),
        # FNDLNC leaves the page of the matched line in X.
        ("sta txtptr|lda lowtr+1|sbc #0|sta txtptr+1|gorts rts",
         "sta txtptr|txa|sbc #0|sta txtptr+1|gorts rts"),
        # AYINT exits through QINT, which returns Y=0 even for zero.
        ("jsr round|jsr ayint|ldy #0|lda facmo", "jsr round|jsr ayint|lda facmo"),
        # GETNUM and COMBYT end in GETBYT: Y is zero and Z reflects the
        # next character. WAIT defaults its optional XOR mask to zero.
        ("poke jsr getnum|txa|ldy #0", "poke jsr getnum|txa"),
        ("stx andmsk|ldx #0|jsr chrgot|beq stordo|jsr combyt|stordo stx eormsk|ldy #0",
         "stx andmsk|sty eormsk|beq waiter|jsr combyt|stx eormsk"),
        ("cpx #$80|beq fout37|bcs fout7", "cpx #$81|bcs fout7"),
        # Both formatting paths have just stored their NUL terminator.
        ("fout20 lda #<fbuffr|ldy #>fbuffr", 'fout20 ldy #>fbuffr|.assert <fbuffr = 0, lderror, "FOUT expects a page boundary"'),
        ("bne getagn|jsr datan|jmp addon", "bne getagn|beq nodata"),
        ("txs|jsr chrgot|cmp #44", "txs|jsr iscomma"),
        ("snerr ldx #errsn", "iscomma jsr chrgot|cmp #44|rts|snerr ldx #errsn"),
        ("lda #$b2|jsr synchr", "jsr equal"),
        ("ldx txtptr|bne frmev1|dec txtptr+1|frmev1 dec txtptr", "jsr backchar"),
        ("ldx txtptr|bne finre2|dec txtptr+1|finre2 dec txtptr",
         "jsr backchar"),
        # Only the malformed-hex scan needs Y=0 for its indirect read.
        ("frmevl jsr backchar", "backzero ldy #0|backchar ldx txtptr|bne :+|dec txtptr+1|: dec txtptr|rts|frmevl jsr backchar"),
        # Common signed mantissa and return paths.
        ("tax|lda #$ff|sta bits|jsr negfch|txa", "tay|lda #$ff|sta bits|jsr negfch|tya"),
        ("sta facsgn|eor argsgn|sta arisgn|lda facexp|jmp faddt",
         "sta facsgn|addsign jsr signs|jmp faddt"),
        # SIGNS starts with EOR: FINLOG passes A = FACSGN.
        ("lda argsgn|eor facsgn|sta arisgn|ldx facexp|jmp faddt",
         "lda facsgn|jmp addsign"),
        ("jsr int|lda #0|sta arisgn|jsr fsubt", "jsr int|jsr fsubt"),
        ("mldvex lda facsgn|eor #$ff|bmi goover", "mldvex lda facsgn|bpl goover"),
        # MOVAF returns X=0. Preserve it for ARISGN in both FINML6 callers.
        ("jsr movaf|tax|beq noml6|inx|txa", "jsr movaf|tay|beq noml6|iny|tya"),
        ("mul10 jsr movaf|tax", "mul10 jsr movaf|tay"),
        ("finml6 ldx #0|stx arisgn", "finml6 stx arisgn"),
        ("ldy #>tenc|ldx #0|fdivf stx arisgn", "ldy #>tenc|fdivf stx arisgn"),
        # FDIVF loads either 10 or 2*pi. Both have a nonzero exponent.
        ("jsr movfm|jmp fdivt", "jsr movfm|bne fdivt"),
        ("lda facsgn|eor #$ff|sta facsgn", "jsr flipsign"),
        ("negop lda facexp|beq negrts|jsr flipsign", "negop lda facexp|beq negrts|flipsign lda facsgn|eor #$ff|sta facsgn"),
        # MOV1F and MOVFM leave Y zero. Keep EXP's JSR MLDEXP intact:
        # on underflow ZEREMV discards its caller's return address.
        ("jsr movfm|lda #0|sta facsgn", "jsr movfm|sty facsgn"),
        ("ldx #<tempf3|ldy #>tempf3|jsr movmf", "jsr mov3f"),
        ("ldx #<tempf3|ldy #>tempf3|jsr gmovmf", "jsr mov3f"),
        ("mov1f ldx #tempf1|ldy #0", "mov1f ldx #tempf1|movtemp ldy #0"),
        ("movmf jsr round|stx index1", "movmf jsr round|storefac stx index1"),
        ("givayf ldx #0|stx valtyp|sta facho", "givayf ldx #0|stx valtyp|intfac sta facho"),
        ("notop jsr ayint", "equal lda #$b2|bne synchr|notop jsr ayint"),
        # Both CAT and LEFT$/MID$/RIGHT$ free the descriptor in DSCPNT.
        ("lda dscpnt|ldy dscpnt+1|jsr fretmp", "jsr freedesc"),
        ("jsr movins|jsr freedesc|jsr movdo|lda strng1|ldy strng1+1|jsr fretmp",
         "jsr movins|jsr movdo|jsr freedesc|jsr movdo|jsr movins"),
        ("movins lda strng1", "freedesc lda dscpnt|ldy dscpnt+1|jmp fretmp|movins lda strng1"),
        ("bne bserr|jmp getdef", "bne bserr|beq getdef"),
        # REASON (first dimension) and UMULT (later ones) both clear
        # carry. The subscript check also enters INLPN1 via BCC.
        ("bvc notdim|pla|clc|adc #1", "bvc notdim|pla|adc #1"),
        ("inlpn1 lda curtol+1|ora curtol|clc", "inlpn1 lda curtol+1|ora curtol"),
        # CMP also catches negative decimal positions as unsigned values
        # >= 11, setting carry for FOUT6 in either case.
        ("bmi foutpi|cmp #addpr2+addprc+$08", "cmp #addpr2+addprc+$08"),
        ("stx deccnt|txa|beq fout39|bpl fout8", "stx deccnt|dex|bpl fout8"),
        ("sta fbuffr-1,y|txa|beq fout16", "sta fbuffr-1,y|inx|beq fout16"),
        # POLY1 loads Y=0 for TEMP_F2 after every addition, including
        # the last. Equal exponents in FADD can themselves leave Y nonzero.
        ("jsr poly1|lda #<tempf1|ldy #>tempf1|jmp fmult", "jsr poly1|lda #<tempf1|jmp fmult"),
        # Bias the exponent by 128. $ff is the exceptional case.
        ("lda integr|clc|adc #$81|beq gomldv|sec|sbc #1",
         "lda integr|eor #$80|cmp #$ff|beq gomldv"),
        # TAN clears TANSGN and SIN changes it at most once per call (COSC
        # enters behind that code). MOV1F leaves Y zero.
        ("lda tansgn|eor #$ff|sta tansgn", "dec tansgn"),
        ("tan jsr mov1f|lda #0|sta tansgn", "tan jsr mov1f|sty tansgn"),
        # Both MOVMF and the last iteration of POLY leave Y zero.
        ("jsr mov3f|lda #<tempf1|ldy #>tempf1|jsr movfm",
         "jsr mov3f|lda #<tempf1|jsr movfm"),
        ("jsr poly|lda #0|sta arisgn", "jsr poly|sty arisgn"),
        # FCOMP returns zero in A on equality, already a positive sign
        # for MOVFA1 when raising a negative base to an integer power.
        ("jsr fcomp|bne fpwr1|tya|ldy integr", "jsr fcomp|bne fpwr1|ldy integr"),
        # Move the prologue of TAN while keeping its tail at $E2D0.
        # COSC returns from POLY with Y=0. External calls to the tail
        # must still perform the final division by the cosine.
        ("sty facsgn|lda tansgn|jsr cosc|lda #<tempf3|ldy #>tempf3|jmp fdiv",
         "sty facsgn|jmp tantail|tantail lda tansgn|jsr cosc|lda #<tempf3|jmp fdiv"),
        # Keep CHRGET's second SEC: without it SBC #$D0 borrows for every
        # character below '0', and the zero terminator would come back as
        # $FF with carry clear, as if it were a digit.
        # CRFIN's complement of A is discarded.
        ("crfin eor #255", "crfin"),
        # After END or STOP in direct mode the stock ROM reaches the error
        # vector with A = $81, the low byte of BREAK's address. Hi-Res BASIC
        # hooks that vector and keeps its bitmap only for this value; any
        # other one means an error that must switch the screen back.
        ("gordy jmp ready", "gordy lda #$81|jmp ready"),
        # ATN keeps the exponent comparison for after the polynomial: the
        # pushed flags carry it, and the popped value was not used.
        ("atn1 lda facexp|pha|cmp #$81|bcc atn2", "atn1 lda facexp|cmp #$81|php|bcc atn2"),
        ("jsr polyx|pla|cmp #$81|bcc atn3", "jsr polyx|plp|bcc atn3"),
        # The BASIC-BOSS runtime enters the TI$ parser right behind the
        # string descriptor check, with the length in A.
        ("jsr frefac|cmp #6|bne fcerr2", "jsr frefac|tistring cmp #6|bne fcerr2"),
        # Reuse constants already present at the end of polynomials.
        ("fone .byt $81,$00,$00,$00,$00", "fone = expcon+36"),
        ("twopi .byt $83,$49,$0f,$da,$a2", "twopi = sincon+26"),
        ("nop|beq dircon", "beq dircon"),
        # Conditions at these jumps are known from the immediately
        # preceding instruction. Keep the labels visible in the listing.
        ("bne dircn1|jmp endcon", "bne dircn1|bcc endcon"),
        ("ldx #errrg|.byt $2c|userr ldx #errus|jmp error", "ldx #errrg|bne control_error"),
        # CRFIN only complements A; STRPR2 immediately discards it.
        ("iny|cmp #13|bne strpr2|jsr crfin|jmp strpr2", "iny|bne strpr2"),
        ("ldy #>fhalf|jmp fadd", "ldy #>fhalf|bmi fadd"),
        ("jsr clschn|lda #0|sta channl", "jsr iorele"),
        ("lda #<fcerr|ldy #>fcerr|sta usrpok+1|sty usrpok+2|lda #<givayf|ldy #>givayf|sta adray2|sty adray2+1|lda #<flpint|ldy #>flpint|sta adray1|sty adray1+1",
         "ldx #3|: lda conversions,x|sta adray1,x|dex|bpl :-"),
        ("initv ldx #initv-bvtrs-1", ".byte 0,0,0,0,$4c|.word fcerr|initv ldx #initv-bvtrs-1"),
        ("sta jmper|sta usrpok", "sta jmper"),
        ("chke0 .byt $00", 'conversions .word flpint,givayf|checkseg:|.pushseg|.segment "CHECKSUM"|chke0 .byt $00|.popseg'),
        ("bpl initv1|rts", "bpl initv1|vecrts rts"),
        ("errdir ldx curlin+1|inx|bne dimrts", "errdir ldx curlin+1|inx|bne vecrts"),
        # CMD preserves A at the call site. On error pass CHKOUT's
        # status straight through to EREXIT.
        ("jsr ppach|bcs erexit|rts", "jsr $ffc9|bcs erexit|rts"),
        ("ppach pha|jsr $ffc9|tax|pla|bcc ppach0|txa|ppach0 rts", ""),
        # REASON always returns at once when INITMS runs (TXTTAB is below
        # FRETOP); the pair of registers is overwritten right afterwards.
        ("initms lda txttab|ldy txttab+1|jsr reason", "initms"),
        ("lda #0|sta bits|sta channl|sta lastpt+1|ldx #1",
         "inx|stx bits|stx channl|stx lastpt+1|inx"),
        ('.byt 13,13," 64K RAM SYSTEM  ",0|.byt 0', '.byt 13,13," 64K RAM SYSTEM  ",0'),
        ("ldx #5|lda varnam|bpl notfl1|dex|notfl1 lda varnam+1|bpl stoml1|dex|dex",
         "jsr itemsize"),
    )


# Independent routines and constants: half-open label ranges of the rewritten
# source that are entered through JSR/JMP only and leave through RTS/JMP.
BLOCKS = {
    "copychar": ("copychar", "crunch"),
    "stxtpt": ("stxtpt", "list"),
    "lineheader": ("lineheader", "dircn1"),
    "getdest": ("getdest", "next"), "cat": ("cat", "freedesc"), "cksma0": ("cksma0", "sqr"),
    "setend": ("setend", "fndlin"), "shiftr": ("shiftr", "fone"), "swapinput": ("swapinput", "read"),
    "sqr05": ("sqr05", "sqr20"), "logcn2": ("logcn2", "sqr05"),
    "conversions": ("conversions", "checkseg"), "accum16": ("accum16", "readint"),
    "readint": ("readint", "float16"), "convert": ("float16", "let"),
    "fingo": ("fingo", "orop"),
    "number_error": ("number_error", "dv0err"),
    "bvtrs": ("bvtrs", "conversions"), "backchar": ("backzero", "frmevl"),
    "log2": ("log2", "log"), "inputchan": ("inputchan", "get"), "pi2": ("pi2", "twopi"),
    "n32768": ("n32768", "weights"), "fmaptr": ("fmaptr", "flpint"), "exignt": ("exignt", "tryagn"),
    "negfac": ("negfac", "incfac"), "raddc": ("raddc", "rnd"),
    "rmulc": ("rmulc", "raddc"), "mov3f": ("mov3f", "movfm"),
    "freedesc": ("freedesc", "movins"),
    "weights": ("weights", "cksma0"), "iscomma": ("iscomma", "snerr"), "n0999": ("n0999", "n9999"),
    "fndfor": ("fndfor", "bltu"), "tryagn": ("tryagn", "getdest"),
    "csys": ("csys", "syscall"), "syscall": ("syscall", "csave"),
    "defaultdev": ("defaultdev", "paoc"),
    "sqr20": ("sqr20", "log2"),
    "incfac": ("incfac", "overr"), "tanpro": ("tan", "tantail"),
    "n9999": ("n9999", "bootconst"),
}

# Segments of the inline assembler (src/inline.s), placed like blocks.
SEGMENTS = {"ENCODE", "LOOKUP", "ADDRESS", "ASM", "OPERAND", "NUMBER",
            "OP_letter0", "ROOM", "EXPORT"}

# The plan: blocks, reservations and assembler segments in front of stock
# entry points, so that every routine lands on its V2 address. An integer
# reserves bytes. Wherever an assembler segment is listed, BASIC continues in
# a new ca65 segment after it. "$tail" follows the last KERNAL patch;
# "$files" holds independent BASIC blocks after the KERNAL file routines.
# `python3 tools/native.py --measure` prints the room of every slot and
# `--pack` re-solves the assignment with OR-Tools.
TAIL_SLOT = "$tail"
FILE_SLOT = "$files"
slots = {
    FILE_SLOT: ["negfac", 2],
    "bltu": ["log2", "pi2", "ENCODE"],
    "list": ["copychar", "rmulc"],
    "for": ["setend"],
    "dircn1": ["readint"],
    "return": [2],  # shorter backwards GOTO path ends at GORTS
    "let": ["LOOKUP"],
    "printn": ["n9999", "EXPORT"],
    "strout": ["n0999"],
    "outspc": ["n32768"],
    "frmnum": ["NUMBER"],
    "eval": ["backchar"],
    "qdot": ["conversions"],
    "notop": ["cksma0", 1],
    "orop": ["accum16"],
    "ptrget": ["lineheader", "ROOM"],
    "flpint": ["shiftr", "weights"],
    "isary": ["syscall"],
    "fre": ["bvtrs"],
    "frestr": ["ADDRESS"],
    "gtbytc": ["fingo"],
    "fsub": ["getdest"],
    "fadd": ["inputchan"],
    "log": ["defaultdev", "ASM"],
    "conupk": [3],
    "fdiv": ["swapinput", 1],
    "movfm": ["mov3f", "tryagn", "sqr20"],
    "qint": ["freedesc"],
    "int": ["logcn2"],
    "finlog": [1],
    "inprt": ["stxtpt"],
    "sqr": ["OPERAND"],
    "fpwrt1": ["sqr05"],
    "rnd": ["number_error"],
    # 5tookitoptimized.bas calls QSETNR directly. The shorter CIA reads
    # leave nine bytes after RND(0)'s unconditional JMP to STRNEX.
    "qsetnr": ["convert"],
    # Llamato's font loaders enter PLSV at $E1D4. Exchanging the 24-byte
    # SYS handler and 46-byte FNDFOR restores the whole file command block.
    "csave": ["fndfor"],
    "cos": ["exignt", "csys"],
    "tantail": ["incfac", "tanpro"],
    "atn": ["fmaptr"],
    "panic": ["iscomma"],
    TAIL_SLOT: ["cat", "raddc", "OP_letter0"],
}
# Blocks that only work in one slot: ERRDIR reaches the RTS inside the
# vector table with a relative branch.
# MOV3F ends in a short branch to MOVTEMP behind MOVFM, so it has to share
# the ca65 segment with it: no assembler segment may follow it in the slot.
FIXED = {"bvtrs": "fre", "mov3f": "movfm"}
# The stock entry point that a slot's room is measured to, when the native
# routine in front of it has another length than in V2.
# The TI$ parser is entered by the BASIC-BOSS runtime at $A9E3, behind
# the string descriptor check of LET.
# LIST with an upper bound falls through to LSTEND; odd powers of a
# negative number fall through to NEGOP. Insert only before the branch
# targets LIST and FPWRT1, never on either fall-through path.
PIN_OF = {"bltu": "bltuc", "for": "newstt", "dircn1": "gone", "let": "tistring", "isary": "fcerr",
          "fpwrt1": "negop", "panic": "ready"}


# V2 addresses called by published machine code: the reproducers in
# tests/corpus, the MOSpeed and BASIC-BOSS runtimes and the KERNAL.
PINNED = dict(
    usrloc=0xa058, bltuc=0xa3bf, getstk=0xa3fb, reason=0xa408, error=0xa437, nerrox=0xa43a,
    errfin=0xa469, readyx=0xa474, main=0xa480, nmain=0xa483, fini=0xa52a, lnkprg=0xa533,
    inlin=0xa560, crunch=0xa579, ncrnch=0xa57c, mustcr=0xa5ac, reser=0xa5b6, rescon=0xa5b8,
    getbpt=0xa5c7, stuffh=0xa5c9, nthis1=0xa5f9, crdone=0xa609, fndlin=0xa613, runc=0xa659, clear=0xa65e,
    list=0xa69c, lstend=0xa6bb, nqplop=0xa71a, newstt=0xa7ae, gone=0xa7e1, ngone=0xa7e4,
    iscntc=0xa82c, end=0xa831, run=0xa871, gosub=0xa883, goto=0xa8a0, **{"return": 0xa8d2},
    tistring=0xa9e3, printn=0xaa80,
    cmd=0xaa86, print=0xaaa0, strout=0xab1e, strprt=0xab21, outspc=0xab3b, outqst=0xab45, outdo=0xab47,
    frmnum=0xad8a, frmevl=0xad9e, eval=0xae83, neval=0xae86, qdot=0xaead,
    chkcls=0xaef7, chkopn=0xaefa, chkcom=0xaefd, synchr=0xaeff, snerr=0xaf08, readclock=0xaf7b,
    floatclock=0xaf7e, gettim=0xaf84, packclock=0xaf87, orop=0xafe6, andop=0xafe9,
    ptrget=0xb08b, flpint=0xb1aa, ayint=0xb1bf, fcerr=0xb248, fre=0xb37d, givayf=0xb391,
    intfac=0xb395, sngflt=0xb3a2, frestr=0xb6a3,
    gtbytc=0xb79b, getbyt=0xb79e, val=0xb7ad, getnum=0xb7eb, getadr=0xb7f7, peek=0xb80d,
    poke=0xb824, fsub=0xb850, fsubt=0xb853, fadd=0xb867, faddt=0xb86a, log=0xb9ea, fmult=0xba28,
    fmultt=0xba2b, multiply=0xba30, conupk=0xba8c, fdiv=0xbb0f, fdivt=0xbb12, movfm=0xbba2,
    mov2f=0xbbc7, mov1f=0xbbca, movtemp=0xbbcc, movvf=0xbbd0, movmf=0xbbd4, storefac=0xbbd7,
    movfa=0xbbfc,
    movaf=0xbc0c, round=0xbc1b,
    sign=0xbc2b, sgn=0xbc39, float=0xbc3c, floatc=0xbc49, floatb=0xbc4f, abs=0xbc58,
    fcomp=0xbc5b, qint=0xbc9b, int=0xbccc, fin=0xbcf3, finlog=0xbd7e, inprt=0xbdc2, linprt=0xbdcd, fout=0xbddd,
    foutc=0xbddf, sqr=0xbf71, fpwrt=0xbf7b, negop=0xbfb4, exp=0xbfed, rnd=0xe097, qsetnr=0xe0be,
    csave=0xe156, cverf=0xe165, cload=0xe168, copen=0xe1be, cclos=0xe1c7, plsv=0xe1d4,
    cos=0xe264, sin=0xe26b, tantail=0xe2d0, atn=0xe30e, ready=0xe386, nerror=0xe38b,
    init=0xe394, initat=0xe3a2, clrln=0xe9ff)


def place_basic(text, trial=False):
    """Move independent blocks into the slots in front of stock entry points.

    All ranges refer to the same, already rewritten source. A trial run
    instead parks every block behind the skeleton of its own ROM area (same
    ca65 segment, so references still resolve) and parks the segments of the
    inline assembler at the very end. One link then gives the size of each
    block, the natural position of every routine and the room of every slot.
    """
    labels = {m[1]: m.start() for m in re.finditer(r"^(\w+)\b", text, re.M)}
    edits, resumed = [], 0

    def emit(items):
        nonlocal resumed
        blocks = [f'\n    .res {item}, $aa\n' for item in items if isinstance(item, int)]
        for item in items:
            if item in BLOCKS:
                start, stop = BLOCKS[item]
                lo, hi = labels[start], labels[stop]
                blocks.append(text[lo:hi])
                edits.append((lo, hi, 1, ""))
        blocks += [f'\n    .segment "{item}"\n' for item in items if item in SEGMENTS]
        return "".join(blocks)

    if trial:
        split = text.index('.segment "HIBASIC"')
        parked = [[], []]
        for item, (start, stop) in BLOCKS.items():
            lo, hi = labels[start], labels[stop]
            parked[lo > split].append(f"\n;@@B {item}\n" + text[lo:hi] + f"\n;@@E {item}\n")
            edits.append((lo, hi, 1, ""))
        edits.append((split, split, 1, "\nparkedlow:\n" + "".join(parked[0])))
        tail = "\nparked:\n" + "".join(parked[1]) + "".join(
            f'\n    .segment "{item}"\n' for item in sorted(SEGMENTS))
    else:
        for slot, items in slots.items():
            if slot not in (TAIL_SLOT, FILE_SLOT):
                blocks = emit(items)
                if any(item in SEGMENTS for item in items):
                    resumed += 1
                    blocks += f'\n    .segment "S{resumed}"\n'
                edits.append((labels[slot], labels[slot], 1, blocks))
        tail = emit(slots[TAIL_SLOT]) if slots.get(TAIL_SLOT) else ""
        tail += ('\n    .pushseg\n    .segment "FILETAIL"\n'
                 + emit(slots[FILE_SLOT]) + '\n    .popseg\n')
    last = len(text)
    for lo, hi, _, code in sorted(edits, reverse=True):
        assert lo <= hi <= last
        text = text[:lo] + code + text[hi:]
        last = lo
    if tail:
        # KPATCH (from the KERNAL sources) precedes this part of the area.
        text += '\n;@@TAIL\n' + tail
    return text


def kernal(text):
    return rewrite(text,
        (".res 28, $aa", ""),
        ("ldy #0|sty blnon|jsr dspp", "lsr blnon|jsr dspp"),
        ("jsr finput|cpx lsxp", "cpx lsxp|beq :+|jsr findst|cpx lsxp|:"),
        # PRT preserves A, including for Return.
        ("clp21 lda #$d", "clp21"),
        # Share the IEC sequence used in OPEN/SAVE/CLOSE.
        ("lda fa|jsr listn|lda sa", "jsr listenfa"),
        ("openi lda sa", "listenfa lda fa|jsr listn|lda sa|rts|openi lda sa"),
        ("lda fa|jsr talk|lda sa|jsr tksa", "jsr talkfa"),
        # JLTLK compares LA against LAT,X without changing A. The
        # matching byte can be used directly, as can the new LA on OPEN.
        ("jz100 lda lat,x|sta la", "jz100 sta la"),
        ("op110 inc ldtnd|lda la|sta lat,x", "op110 inc ldtnd|sta lat,x"),
        # Copying the last slot to itself is harmless.
        ("cpx ldtnd|beq jx170|ldy ldtnd", "ldy ldtnd"),
        ("jsr openi|bcc op175", "jsr openi|rts"),
        # GN232 always clears carry. OPENI already checks FNLEN before LISTN.
        ("jsr gn232|bcs bn33|cmp #00", "jsr gn232|cmp #00"),
        ("lda fnlen|beq op45|ldy #0", "ldy #0"),
        ("clsei2 clc|rts", "clsei2 clc|sv115 rts"),
        # Screen, keyboard and both RS-232 devices open without a name.
        ("op150 cmp #2|bne op152|jmp opn232", "op150 cmp #2|beq opn232"),
        # ASL doubles the low nibble; neither table read alters carry.
        ("lda baudo-2,x|jmp opn027", "lda baudo-2,x|bcc opn027"),
        # Both prompts end in PLAY ON TAPE. Print the two prefixes
        # independently; MSG preserves the ordinary BSOUT interface.
        ('ms7 .byt $d,"PRESS PLAY ON TAP",$c5|ms8 .byt "PRESS RECORD & PLAY ON TAP",$c5',
         'ms7 .byt $d,"PRESS",$a0|ms8: .byt "PRESS RECORD &",$a0|msplay .byt "PLAY ON TAP",$c5'),
    )


def skeleton_segments():
    """Ordered top-level ca65 segments of the generated BASIC source,
    split before the KERNAL part (HIBASIC) and before the assembler.
    KPATCH, which comes from the KERNAL sources, is inserted at its marker."""
    low, high, depth, current, started, in_high = [], [], 0, None, False, False
    for line in (out / "basic.s").read_text().splitlines():
        if ";@@ASSEMBLER" in line:
            break
        if ";@@TAIL" in line:
            high.append("KPATCH")
            continue
        code = line.split(";")[0]
        if ".pushseg" in code:
            depth += 1
        elif ".popseg" in code:
            depth -= 1
        elif match := re.search(r'\.segment\s+"(\w+)"', code):
            if depth == 0 and match[1] != current:
                current = match[1]
                started |= current == "LOBASIC"
                in_high |= current == "HIBASIC"
                if started:
                    (high if in_high else low).append(current)
    return low, high


# These boundaries keep the keyboard, IEC, RS-232 and tape IRQ code at
# stock addresses. Each area is bounded independently by ld65.
# The editor starts at the stock $E500: programs enter its internals through
# SYS (58629 SCREEN, 58692 clear screen, 58726 home, 58732 set cursor).
file_area = (0xeebb, 0xf69b, "RS232 MESSAGES CHANNEL INMSG OP_bases SHORTMSG PI FR4 NEGHF BOOTMSG")
kernal_areas = [
    (0xe500, 0xe716, "EDITOR TEN"),
    (0xe716, 0xe9ff, "PRINTCHAR OP_letter1 WEIGHTSLO KEYS ERRMSG WEIGHTSMID"),
    (0xe9ff, 0xea13, "CLEARLINE"),
    (0xea13, 0xea31, "DISPLAY"),
    (0xea31, 0xed09, "KEYBOARD ARRAYSIZE OP_patterns"),
    (0xed09, 0xeebb, "SERIAL"),
    file_area,
    (0xf69b, 0xf72c, "TIME ERROR"),
    (0xf72c, 0xf8e2, "TAPE RADICES CHECKSUM SPECIAL"),
    (0xf8e2, 0xfce2, "TAPEIRQ"),
    (0xfce2, 0xfe43, "INIT"),
    (0xfe43, 0xff80, "RS232NMI IRQFILE"),
    (0xff80, 0x10000, "JMPTBL VECTORS"),
]


def basic_areas():
    """The two BASIC ROM areas: their segments in order of emission."""
    low, high = skeleton_segments()
    return [(0xa000, 0xc000, " ".join(low)), (0xe000, 0xe500, " ".join(high))]


def listing_lines():
    """Code lines of the trial listing up to the assembler: the ca65
    segment, the offset, the source without byte columns and the line."""
    stack, segment = [], None
    for line in (out / "basic.lst").read_text().splitlines():
        if ";@@ASSEMBLER" in line:
            break
        match = re.match(r"\s*([0-9A-F]{6})r +\d +(.*)$", line)
        if not match:
            continue
        offset, code = int(match[1], 16), match[2]
        if ".pushseg" in code:
            stack.append(segment)
        elif ".popseg" in code:
            segment = stack.pop()
        elif match := re.search(r'\.segment\s+"(\w+)"', code):
            segment = match[1]
        # The source follows up to six byte columns.
        source = code.strip()
        for _ in range(6):
            if re.match(r"^(?:[0-9A-F]{2}|rr)\s", source):
                source = source[3:].lstrip()
        yield segment, offset, source, line


def listing():
    """Labels and relative branches of the trial listing, with the ca65
    segment and offset of each. Placeholders stand for branches that only
    the plan brings into range; they are returned separately with their
    target."""
    labels, branches, parked = {}, [], []
    for segment, offset, source, line in listing_lines():
        if match := re.match(r"(\w+)\b", source):
            labels.setdefault(match[1], (segment, offset))
        if match := re.match(r"(?:\w+\s+)?(?:b(?:cc|cs|eq|mi|ne|pl|vc|vs))\s+(\w+)\s*$", source):
            branches.append((segment, offset, match[1]))
        # Placeholders only lack range because their target block is
        # parked; the plan keeps those targets within range (see FIXED).
        elif match := re.search(r";@@R b\w\w (\w+)", line):
            parked.append((segment, offset, match[1]))
    return labels, branches, parked


def branch_limits(labels, branches):
    """Relative branches that cross a slot's insertion point.

    Returns slot -> (a ca65 segment may start there, bytes that may be
    inserted there). A branch across the boundary forbids a segment switch
    and limits how much code may be inserted in front of the pin. The trial
    has moved every block out of the way, so spans are natural.
    """
    limits = {}
    for slot in slots:
        if slot in (TAIL_SLOT, FILE_SLOT):
            # FILETAIL is a single ca65 segment, so it only takes blocks.
            limits[slot] = slot == TAIL_SLOT, 8192
            continue
        segment, at = labels[slot]
        room = []
        for branch, where, target in branches:
            if target not in labels or branch != segment or labels[target][0] != segment:
                continue
            dest = labels[target][1]
            # Insert before the label. The displacement is relative to the
            # next instruction, with different limits in each direction.
            if where < at <= dest:
                room.append(127 - (dest - where - 2))
            elif dest < at <= where:
                room.append(128 + (dest - where - 2))
        # The trial parks MOV3F away from its BNE target, so the loop
        # above cannot see that branch across the MOVFM insertion point.
        limits[slot] = not room and slot != FIXED["mov3f"], min(room, default=8192)
    return limits


def block_ranges():
    """Every marked block of the trial listing: its ca65 segment and
    half-open offset range. The markers are comment lines without bytes;
    they take the segment and offset of the preceding code line."""
    ranges, current, segment, stack = {}, 0, None, []
    for line in (out / "basic.lst").read_text().splitlines():
        if match := re.match(r"\s*([0-9A-F]{6})r", line):
            current = int(match[1], 16)
            if ".pushseg" in line:
                stack.append(segment)
            elif ".popseg" in line:
                segment = stack.pop()
            elif match := re.search(r'\.segment\s+"(\w+)"', line):
                segment = match[1]
        if match := re.search(r";@@B (\w+)", line):
            ranges[match[1]] = [segment, current, None]
        elif match := re.search(r";@@E (\w+)", line):
            ranges[match[1]][2] = current
    return ranges


def block_sizes():
    """Size of every marked block, from the assembler listing."""
    return {item: hi - lo for item, (_, lo, hi) in block_ranges().items()}


def capacities():
    """Room in front of every slot, from a trial link of the bare skeleton.

    Between two neighbouring pins the skeleton is at most as long as in V2;
    the difference is the room that blocks and reservations fill up.
    """
    sources("basic", trial=True)
    sources("kernal")
    size = block_sizes()
    areas = basic_areas()
    segments = link([(start, 0xd000 if start == 0xa000 else 0xf000, names)
                     for start, _, names in areas] + kernal_areas)
    natural = {name: where[0] for name, where in read_labels(out / "rom.lbl").items()}
    stock = {name: places[0] for name, places in read_labels(root / "build/rom.lbl").items()}
    stock.update(PINNED)
    for item in SEGMENTS:
        if item in segments:
            size[item] = segments[item][0]
    layout, place = [], {}
    for (start, _, names), stop in zip(areas, (0xc000, 0xe500)):
        order = sorted((s for s in slots if s != TAIL_SLOT and s in natural
                        and start <= natural[s] < stop), key=lambda s: natural[s])
        layout.append((start, stop, order, natural["parkedlow" if stop == 0xc000 else "parked"]))
    for start, stop, order, end in layout:
        pins = sorted({PIN_OF.get(s, s) for s in order}
                      | {s for s in PINNED if s in natural and start <= natural[s] < stop},
                      key=lambda s: natural[s])
        owner = {PIN_OF.get(s, s): s for s in order}
        # Behind the last KERNAL patch, in front of the assembler tables.
        chain = [(start, start)] + [(stock[s], natural[s]) for s in pins]
        chain.append((stop - segments["KPATCH"][0], end) if stop == 0xe500 else (stop, end))
        for i, pin in enumerate(pins + [TAIL_SLOT] * (stop == 0xe500)):
            room = chain[i + 1][0] - chain[i][0] - chain[i + 1][1] + chain[i][1]
            slot = owner.get(pin, pin)
            if slot in slots:
                place[slot] = room
                print(f"{slot:9} room {room:5}")
    start, stop, names = file_area
    place[FILE_SLOT] = stop - start - sum(segments[k][0] for k in names.split())
    print(f"{FILE_SLOT:9} room {place[FILE_SLOT]:5}")
    return place, size, segments


def reach(labels, parked, place):
    """Blocks that end in a relative branch into the skeleton, and the
    slots from where the stock target is within reach of the whole slot.

    In the trial the block is parked far away, so the branch is a
    placeholder. The target is a pinned label: wherever in the slot the
    block lands, a two-byte branch must stay inside +127/-128 of it. The
    slot's pin sits at its V2 address once the plan is applied."""
    ranges, allowed = block_ranges(), {}
    stock = {name: where[0] for name, where in read_labels(root / "build/rom.lbl").items()}
    stock.update(PINNED)

    def block_at(segment, offset):
        return next((i for i, (seg, lo, hi) in ranges.items()
                     if seg == segment and lo <= offset < hi), None)

    for segment, where, target in parked:
        if block_at(segment, where) is None or block_at(*labels[target]) is not None:
            continue        # a branch into or out of a block: see FIXED
        assert target in PINNED, ("pinned target expected", target)
        base = 0xa000 if segment == "LOBASIC" else 0xe000
        at = PINNED[target] - base
        item = block_at(segment, where)
        possible = set()
        for slot in place:
            if slot in (TAIL_SLOT, FILE_SLOT) or labels[slot][0] != segment:
                continue
            pin = PIN_OF.get(slot, slot)
            end = stock[pin] - base - (labels[pin][1] - labels[slot][1])
            _, lo, hi = ranges[item]
            first = end - place[slot] + (where - lo) + 2
            last = end - (hi - where) + 2
            if at - first <= 127 and at - last >= -128:
                possible.add(slot)
        allowed[item] = allowed.get(item, possible) & possible
        assert allowed[item], ("nowhere within reach", item, target)
    return allowed


def pack():
    """Re-solve which blocks and assembler segments go into which slot
    (needs OR-Tools) and print the resulting plan."""
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        sys.exit("python3 -m pip install --target build/solver ortools && "
                 "PYTHONPATH=build/solver python3 tools/native.py --pack")
    place, items, _ = capacities()
    labels, branches, parked = listing()
    limits = branch_limits(labels, branches)
    for slot in place:
        place[slot] = min(place[slot], limits[slot][1])
    reach_ = reach(labels, parked, place)
    for slot in place:
        print(f"{slot:9} switch {'ok ' if limits[slot][0] else 'no '} room {place[slot]:4}")
    print("room", sum(place.values()), "items", sum(items.values()))
    model, x = cp_model.CpModel(), {}
    for item, length in items.items():
        for slot, cap in place.items():
            if cap >= length and (item not in FIXED or FIXED[item] == slot) \
                    and (item not in SEGMENTS or limits[slot][0]) \
                    and (item not in reach_ or slot in reach_[item]):
                x[item, slot] = model.NewBoolVar(f"{item}_{slot}")
    for slot, cap in place.items():
        model.Add(sum(items[i] * x[i, slot] for i in items if (i, slot) in x) <= cap)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 60
    solver.parameters.num_search_workers = 8
    for item in items:
        model.AddExactlyOne(x[item, slot] for slot in place if (item, slot) in x)
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        sys.exit(f"No complete placement: {solver.StatusName(status)}")
    print(solver.StatusName(status), "placed", len(items), "items")
    print("slots = {")
    for slot in slots:
        chosen = [i for i in items if (i, slot) in x and solver.Value(x[i, slot])]
        chosen.sort(key=lambda i: (i in SEGMENTS, i in FIXED))   # chain last, then segments
        pad = place[slot] - sum(items[i] for i in chosen)
        plan = [repr(i) for i in chosen] + ([str(pad)] if pad > 0 else [])
        print(f"    {slot!r}: [{', '.join(plan)}],")
    print("}")


def verify_calls(symbols):
    for label, address in PINNED.items():
        assert symbols["." + label] == address, (label, hex(symbols["." + label]))
    assert symbols[".mltpl2"] >> 8 == symbols[".mulnext"] >> 8
    # Callers also enter mid-routine or patch individual instructions.
    # Compare those sites with the original ROM, including their operands.
    stock = (root / "build/basic.bin").read_bytes()
    native = (out / "basic.bin").read_bytes()
    # The assembler uses BIT on this byte to test the addressing mode.
    assert native[symbols[".pi2"] - 0xa000 + 2] == 0x0f
    for lo, hi in (
        (0xa5b3, 0xa5b6), (0xa5bc, 0xa5bf),  # Hi-Res BASIC keyword patches
        (0xa5fa, 0xa5fd), (0xa5ff, 0xa602),
        (0xa7e1, 0xa7e4),                    # GONE jumps through the user's IGONE vector
        (0xa81d, 0xa832),                    # BASIC RESTORE, ISCNTC, STOP and END
        (0xa871, 0xa8a0),                    # RUN, GOSUB and their shared RUNC2
        (0xa9e7, 0xa9ed),                    # MOSpeed: TI$ after length check
        (0xab25, 0xab29),                    # print X bytes at INDEX
        (0xaf7b, 0xaf92),                    # READCLOCK, FLOATCLOCK, PACKCLOCK
        (0xb7b5, 0xb7dd),                    # VAL with length in A; extval patches $B7DA
        (0xbb14, 0xbb17),                    # division after the zero check
        (0xbba2, 0xbc1b),                    # MOVFM through MOVAF, including BEQ at $BBCE
    ):
        region = slice(lo - 0xa000, hi - 0xa000)
        assert native[region] == stock[region], f"BASIC ${lo:04X}-${hi-1:04X}"
    # Two V2 shortcuts inspect only the low byte of a return address.
    # ca65's offsets are relative to the current segment. Read its linked
    # base from the map, including the temporary data segments in BASIC.
    bases = {m[1]: int(m[2], 16) for m in re.finditer(
        r"^(\w+) +([0-9A-F]{6}) +[0-9A-F]{6} +[0-9A-F]{6} ",
        (out / "rom.map").read_text(), re.M)}
    listing = (out / "basic.lst").read_text()
    pattern = r"^([0-9A-F]{6})r +1 +20 rr rr .*\bjsr (pushf1?|pushlimit|ptrget|ptrgt[123])\b"
    callers, stack = [], []
    segment = None
    for line in listing.splitlines():
        if match := re.search(r'\.segment "(\w+)"', line):
            segment = match[1]
        elif ".pushseg" in line:
            stack.append(segment)
        elif ".popseg" in line:
            segment = stack.pop()
        elif match := re.match(pattern, line):
            callers.append((bases[segment] + int(match[1], 16) + 2, match[2]))
    assert len(callers) == 8, callers
    for ret, target in callers:
        if target.startswith("push"):
            assert ret & 255 != 255, "PUSHF cannot increment the return page"
        elif ret + 1 != symbols[".isvret"]:
            assert (ret + 1) & 255 != symbols[".isvret"] & 255, "PTRGET caller collision"


def verify_kernal(symbols):
    fixed = dict(key=0xea31, scnkey=0xea87, talk=0xed09, rsrcvr=0xef59,
                 udtim=0xf69b, stt1=0xf8e2, read=0xf92c, wrtz=0xfc6a,
                 start=0xfce2, nmi=0xfe43, t2nmi=0xfed6, puls=0xff48,
                 # Editor entries reached from BASIC: SCREEN 58629, PLOT 65520,
                 # the cursor update after POKE 211/214 (58732 = $E56C, which
                 # PLOT calls at $E510), clear screen 58692, home cursor 58726,
                 # screen init 58648, I/O init 64931.
                 iobase=0xe500, scrorg=0xe505, plot=0xe50a, plot10=0xe513,
                 cint=0xe518, ioinit=0xfda3,
                 clsr=0xe544, nxtd=0xe566, stupt=0xe56c,
                 vpan=0xe59a, panic=0xe5a0, lp2=0xe5b4, loop3=0xe5cd,
                 prt=0xe716, scrol=0xe8ea, scro0=0xe8f6, dspp=0xea13, dspp2=0xea1c, scolor=0xea24)
    for label, address in fixed.items():
        assert symbols["." + label] == address, label
    stock = (root / "build/kernal.bin").read_bytes()
    native = (out / "kernal.bin").read_bytes()
    # XAM2's scroll patch, IEC, tape interrupt handlers, signature and hardware vectors.
    for lo, hi in [(0xe8f6, 0xe900), (0xed09, 0xeebb), (0xf8e2, 0xfce2), (0xfff6, 0x10000)]:
        region = slice(lo - 0xe000, hi - 0xe000)
        assert native[region] == stock[region], hex(lo)
    # Only the destinations of these direct JMPs may move.
    moved = {0xffd5: "loadsp", 0xffd8: "savesp", 0xffed: "scrorg",
             0xfff0: "plot", 0xfff3: "iobase"}
    table = bytearray(stock[0x1f80:0x1ff6])
    for address, label in moved.items():
        index = address - 0xff80 + 1
        table[index:index+2] = symbols["." + label].to_bytes(2, "little")
    assert native[0x1f80:0x1ff6] == table, "KERNAL jump table"


def set_checksum(bank, offset):
    image = out / (bank + ".bin")
    data = bytearray(image.read_bytes())
    assert len(data) == 8192 and 0 <= offset < 8192 and data[offset] == 0
    old = bank == "basic"
    target = 0xa0 if old else 0xe0
    # ADC feeds carry into the next byte: modulo 255 if the last carry
    # is folded back in. BASIC discards that carry. When the last byte
    # exceeds the target, reaching the target requires a final overflow.
    carry = int(old and data[-1] > target)
    data[offset] = (target + carry - sum(data)) % 255
    image.write_bytes(data)
    result = subprocess.check_output(
        ["python3", rom / "checksum.py", "--old" if old else "--new", image],
        text=True).strip()
    assert int(result.split()[-1], 16) == target, result
    print(result)


def build():
    sources("basic")
    sources("kernal")
    areas = basic_areas() + [(a, b, names + (" FILETAIL" if a == file_area[0] else ""))
                             for a, b, names in kernal_areas]
    segments = link(areas)
    free = 0
    for start, stop, names in areas:
        space = stop - start - sum(segments[n][0] for n in names.split())
        free += space
        print(f"${start:04X}: {space:4d} free  {names}")
    required = sum(size for name, (size, _) in segments.items()
                   if name in SEGMENTS or name.startswith(("OP_", "KEYS")))
    print(f"Inline assembler: {required} bytes, free after linking: {free} bytes")
    symbols = {name: int(addr, 16) for _, addr, name in
               (line.split() for line in (out / "rom.lbl").read_text().splitlines())}
    verify_calls(symbols)
    verify_kernal(symbols)
    set_checksum("basic", symbols[".cksma0"] - 0xa000)
    set_checksum("kernal", symbols[".chke0"] - 0xe000)


if __name__ == "__main__":
    # The oversized trial link must never replace a bootable ROM pair.
    if "--measure" in sys.argv or "--pack" in sys.argv:
        out = root / "build/native-trial"
        out.mkdir(parents=True, exist_ok=True)
    if "--measure" in sys.argv:
        capacities()
    elif "--pack" in sys.argv:
        pack()
    else:
        build()
