"""Build paired, directly executable BASIC and KERNAL ROMs from the pinned sources."""
from pathlib import Path
import re
import subprocess

root = Path.cwd()
out = root / "build/native"
rom = root / ".deps/c64rom"
bin_dir = root / ".deps/cc65/bin"
src = root / "src/native"
out.mkdir(parents=True, exist_ok=True)


def sources(part):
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
        text = place_basic(basic(text))
        text += '\nNATIVE = 1\n.include "assembler.s"\n'
    else:
        text = kernal(text)
    (out / f"{part}.s").write_text(text)
    subprocess.run([bin_dir / "ca65", "-g", "-I", src, "-I", root / "build",
                    "-I", root / "src", "--bin-include-dir", root / "build", f"{part}.s",
                    "-l", f"{part}.lst"], cwd=out, check=True)


def layout(areas):
    # Keep upstream RAM/zero page definitions. Place code into ROM only.
    config = (rom / "rom.cfg").read_text()
    memory = config.split("# ROM A000")[0]
    segments = "SEGMENTS {" + config.split("SEGMENTS {")[1].split("LOBASIC:")[0]
    for start, stop, names in areas:
        area = f"R{start:04X}"
        bank = "basic" if start < 0xc000 else "kernal"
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
    sizes = {m[1]: int(m[2], 16) for m in re.finditer(
        r"^(\w+) +[0-9A-F]{6} +[0-9A-F]{6} +([0-9A-F]{6}) ",
        (out / "rom.map").read_text(), re.M)}
    return sizes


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
        ("next bne getfor|ldy #0|beq stxfor",
         "getdest jsr ptrget|sta forpnt|sty forpnt+1|rts|next bne getfor|lda #0|sta forpnt+1|beq nextloop"),
        ("neval lda #0|sta valtyp", "neval ldx #0|stx valtyp"),
        ("ora #128|sta subflg|jsr ptrgt2", "tax|ora #128|sta subflg|sta varnam|txa|jsr ptrgt2"),
        ("inloop jsr getdest|lda txtptr|ldy txtptr+1|sta vartxt|sty vartxt+1|ldx inpptr|ldy inpptr+1|stx txtptr|sty txtptr+1|jsr chrgot",
         "inloop jsr getdest|jsr swapinput"),
        ("sta buf-5,y|lda buf-5,y|beq crdone", "sta buf-5,y|cmp #0|beq crdone"),
        ("lda #$ff|sta valtyp|bne turnon", "dec valtyp|bne turnon"),
        ("sec|ora subflg|sbc #40", "ora subflg|cmp #40"),
        ("ldx #errtm|errgo4 jmp error", "ldx #errtm|bne errgo5"),
        ("jsr chrgot|tax|cpx #datatk|bne datlop|jmp datbk1",
         "jsr chrgot|cmp #datatk|bne datlop|beq datbk1"),
        ("jsr frestr|ldx index1|ldy index1+1|jmp $ffbd", "jsr frestr|jmp $ffbd"),
        ("lda txtptr|ldy txtptr+1|adc #0|bcc nowge1|iny|nowge1 jsr strlt2", "jsr getstr|jsr strlt2"),
        ("strtxt lda txtptr|ldy txtptr+1|adc #0|bcc strtx2|iny|strtx2 jsr strlit",
         "strtxt jsr getstr|jsr strlit"),
        ("eval jmp (ieval)", "getstr lda txtptr|ldy txtptr+1|adc #0|bcc :+|iny|: rts|eval jmp (ieval)"),
        ("jsr fout|jsr strlit|jsr strprt", "jsr fout|jsr strout"),
        ("jsr iodone|jmp data", "jsr iodone|nodata jmp data"),
        ("jsr chkcom|jsr getbyt", "jsr combyt"),
        # Share common parser sequences. CHRGET returns carry clear for a digit.
        ("jsr chrget|jsr linget", "jsr linenum"),
        ("linget ldx #0", "linenum jsr chrget|linget ldx #0"),
        ("sec|lda curlin|sbc linnum|lda curlin+1", "lda curlin|cmp linnum|lda curlin+1"),
        # AYINT exits through QINT, which returns Y=0 even for zero.
        ("jsr round|jsr ayint|ldy #0|lda facmo", "jsr round|jsr ayint|lda facmo"),
        ("cpx #$80|beq fout37|bcs fout7", "cpx #$81|bcs fout7"),
        ("bne getagn|jsr datan|jmp addon", "bne getagn|beq nodata"),
        ("jsr chrgot|cmp #44", "jsr iscomma"),
        ("snerr ldx #errsn", "iscomma jsr chrgot|cmp #44|rts|snerr ldx #errsn"),
        ("lda #$b2|jsr synchr", "jsr equal"),
        ("chkcls lda #41", "chkcls lda #41|.byte $2c|equal lda #$b2"),
        ("ldx txtptr|bne frmev1|dec txtptr+1|frmev1 dec txtptr", "jsr backchar"),
        ("ldx txtptr|bne finre2|dec txtptr+1|finre2 dec txtptr",
         "jsr backchar"),
        ("frmevl jsr backchar", "backchar ldx txtptr|bne :+|dec txtptr+1|: dec txtptr|rts|frmevl jsr backchar"),
        # Common signed mantissa and return paths.
        ("tax|lda #$ff|sta bits|jsr negfch|txa", "tay|lda #$ff|sta bits|jsr negfch|tya"),
        ("sta facsgn|eor argsgn|sta arisgn|lda facexp|jmp faddt",
         "sta facsgn|addsign jsr signs|jmp faddt"),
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
        ("tan jsr mov1f|lda #0|sta tansgn", "tan jsr mov1f|sty tansgn"),
        ("jsr movfm|lda #0|sta facsgn", "jsr movfm|sty facsgn"),
        ("ldx #<tempf3|ldy #>tempf3|jsr movmf", "jsr mov3f"),
        ("ldx #<tempf3|ldy #>tempf3|jsr gmovmf", "jsr mov3f"),
        ("mov2f ldx #tempf2", "mov3f ldx #tempf3|.byte $2c|mov2f ldx #tempf2"),
        # Reuse constants already present at the end of polynomials.
        ("fone .byt $81,$00,$00,$00,$00", "fone = expcon+36"),
        ("twopi .byt $83,$49,$0f,$da,$a2", "twopi = sincon+26"),
        ("nop|beq dircon", "beq dircon"),
        # Conditions at these jumps are known from the immediately
        # preceding instruction. Keep the labels visible in the listing.
        ("bne dircn1|jmp endcon", "beq endcon"),
        ("jsr clearc|jmp runc2", "jsr clearc|beq runc2"),
        # CRFIN only complements A; STRPR2 immediately discards it.
        ("iny|cmp #13|bne strpr2|jsr crfin|jmp strpr2", "iny|bne strpr2"),
        ("ldy #>fhalf|jmp fadd", "ldy #>fhalf|bmi fadd"),
        ("jsr clschn|lda #0|sta channl", "jsr iorele"),
        ("lda #<fcerr|ldy #>fcerr|sta usrpok+1|sty usrpok+2|lda #<givayf|ldy #>givayf|sta adray2|sty adray2+1|lda #<flpint|ldy #>flpint|sta adray1|sty adray1+1",
         "ldx #3|: lda conversions,x|sta adray1,x|dex|bpl :-"),
        ("initv ldx #initv-bvtrs-1", ".byte 0,0,0,0,$4c|.word fcerr|initv ldx #initv-bvtrs-1"),
        ("sta jmper|sta usrpok", "sta jmper"),
        ("chke0 .byt $00", "conversions .word flpint,givayf|chke0 .byt $00"),
        ("jsr ppach|bcs erexit|rts", "pha|jsr $ffc9|tax|pla|bcc :+|txa|bcs erexit|: rts"),
        ("ppach pha|jsr $ffc9|tax|pla|bcc ppach0|txa|ppach0 rts", ""),
        ("ldx #5|lda varnam|bpl notfl1|dex|notfl1 lda varnam+1|bpl stoml1|dex|dex",
         "jsr itemsize"),
    )


def place_basic(text):
    """Fill the gaps before legacy entry points with independent routines.

    Keep the interpreter in a single ca65 segment for relative branches.
    All half-open ranges refer to the same, already rewritten source.
    """
    slots = {
        # BLTUC: charset copy routines pass LOWTR, HIGHTR and HIGHDS.
        "bltu": [("poke", "fnwait"), ("sign", "fin"), ("n32768", "weights")],
        # NEWSTT and NGONE: extensions that hook the $0308 vector.
        "ngone": [("restor", "iscntc"), ("nmil", "inprt")],
        # SYNCHR, CHKCOM and SNERR: argument parsing.
        "let": [("log2", "log"), ("movaf", "sign"), ("cksma0", "sqr")],
        "eval": [("iscomma", "snerr")],
        # FCERR and GTBYTC: range checking and byte arguments.
        "ptrget": [("mov3f", "movfa"), ("inprt", "fout")],
        "chrd": [("conupk", "muldiv"), ("movfm", "mov3f")],
        # Keep the inner multiplication loop on one page.
        "muldiv": [("shiftr", "fone")],
    }
    labels = {m[1]: m.start() for m in re.finditer(r"^(\w+)\b", text, re.M)}
    edits = []
    for dest, ranges in slots.items():
        blocks = []
        for start, stop in ranges:
            lo, hi = labels[start], labels[stop]
            blocks.append(text[lo:hi])
            edits.append((lo, hi, ""))
        edits.append((labels[dest], labels[dest], "".join(blocks)))
    last = len(text)
    for lo, hi, code in sorted(edits, reverse=True):
        assert lo <= hi <= last
        text = text[:lo] + code + text[hi:]
        last = lo
    return text


def kernal(text):
    return rewrite(text,
        (".res 28, $aa", ""),
        ("ldy #0|sty blnon|jsr dspp", "lsr blnon|jsr dspp"),
        ("jsr finput|cpx lsxp", "cpx lsxp|beq :+|jsr findst|cpx lsxp|:"),
        # Share the IEC sequence used in OPEN/SAVE/CLOSE.
        ("lda fa|jsr listn|lda sa", "jsr listenfa"),
        ("openi lda sa", "listenfa lda fa|jsr listn|lda sa|rts|openi lda sa"),
        # GN232 always clears carry. OPENI already checks FNLEN before LISTN.
        ("jsr gn232|bcs bn33|cmp #00", "jsr gn232|cmp #00"),
        ("lda fnlen|beq op45|ldy #0", "ldy #0"),
        ("ldy #ms6-ms1|jsr msg", "jsr msg"),
        # Both prompts end in PLAY ON TAPE. Print the two prefixes
        # independently; MSG preserves the ordinary BSOUT interface.
        ('ms7 .byt $d,"PRESS PLAY ON TAP",$c5|ms8 .byt "PRESS RECORD & PLAY ON TAP",$c5',
         'ms7 .byt $d,"PRESS",$a0|ms8: .byt "PRESS RECORD &",$a0|msplay .byt "PLAY ON TAP",$c5'),
    )


# These boundaries keep the keyboard, IEC, RS-232 and tape IRQ code at
# stock addresses. Each area is bounded independently by ld65.
# The editor starts at the stock $E500: programs enter its internals through
# SYS (58629 SCREEN, 58692 clear screen, 58726 home, 58732 set cursor).
areas = [
    (0xa000, 0xc000, "LOBASIC LOGCOEF ASM"),
    (0xe000, 0xe500, "HIBASIC KPATCH OP_letter0 ASMTAIL"),
    (0xe500, 0xe9ff, "EDITOR OP_letter1 WEIGHTSLO"),
    (0xe9ff, 0xea31, "CLEARLINE ERRMSG WEIGHTSMID TEN"),
    (0xea31, 0xed09, "KEYBOARD SHORTMSG SPECIAL OP_patterns"),
    (0xed09, 0xeebb, "SERIAL"),
    (0xeebb, 0xf69b, "RS232 MESSAGES CHANNEL INMSG OP_bases KEYS OP_offsets"),
    (0xf69b, 0xf72c, "TIME ERROR"),
    (0xf72c, 0xf8e2, "TAPE RADICES ABSVAL"),
    (0xf8e2, 0xfce2, "TAPEIRQ"),
    (0xfce2, 0xfe43, "INIT"),
    (0xfe43, 0xff80, "RS232NMI IRQFILE"),
    (0xff80, 0x10000, "JMPTBL VECTORS"),
]


def verify_calls(symbols):
    legacy = dict(bltuc=0xa3bf, getstk=0xa3fb, reason=0xa408, error=0xa437,
                  nerrox=0xa43a, errfin=0xa469, readyx=0xa474, main=0xa480,
                  nmain=0xa483, fini=0xa52a, lnkprg=0xa533, inlin=0xa560,
                  crunch=0xa579, ncrnch=0xa57c, newstt=0xa7ae, ngone=0xa7e4,
                  chkcom=0xaefd, synchr=0xaeff, snerr=0xaf08, fcerr=0xb248,
                  gtbytc=0xb79b, getbyt=0xb79e, clrln=0xe9ff)
    for label, address in legacy.items():
        assert symbols["." + label] == address, (label, hex(symbols["." + label]))
    assert symbols[".mltpl2"] >> 8 == symbols[".mulnext"] >> 8
    # Two V2 shortcuts inspect only the low byte of a return address.
    # All callers are in LOBASIC, which starts on a page boundary.
    listing = (out / "basic.lst").read_text()
    pattern = r"^([0-9A-F]{6})r +1 +20 rr rr .*\bjsr (pushf1?|ptrget|ptrgt[123])\b"
    callers = re.findall(pattern, listing, re.M)
    assert len(callers) == 7, callers
    for offset, target in callers:
        ret = 0xa000 + int(offset, 16) + 2
        if target.startswith("pushf"):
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
                 clsr=0xe544, nxtd=0xe566, stupt=0xe56c)
    for label, address in fixed.items():
        assert symbols["." + label] == address, label
    stock = (root / "build/kernal.bin").read_bytes()
    native = (out / "kernal.bin").read_bytes()
    # IEC, tape interrupt handlers, signature and hardware vectors.
    for lo, hi in [(0xed09, 0xeebb), (0xf8e2, 0xfce2), (0xfff6, 0x10000)]:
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
    sizes = link(areas)
    free = 0
    for start, stop, names in areas:
        space = stop - start - sum(sizes[n] for n in names.split())
        free += space
        print(f"${start:04X}: {space:4d} free  {names}")
    required = sum(size for name, size in sizes.items() if name.startswith(("ASM", "OP_", "KEYS")))
    print(f"Inline assembler: {required} bytes, free after linking: {free} bytes")
    symbols = {name: int(addr, 16) for _, addr, name in
               (line.split() for line in (out / "rom.lbl").read_text().splitlines())}
    verify_calls(symbols)
    verify_kernal(symbols)
    set_checksum("basic", symbols[".cksma0"] - 0xa000)
    set_checksum("kernal", symbols[".chke0"] - 0xe000)


if __name__ == "__main__":
    build()
