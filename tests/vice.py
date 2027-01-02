from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path("tools").resolve()))
from opcodes import rows

# Separate monitor scripts, RAM snapshots and VICE state for concurrent builds.
session = tempfile.TemporaryDirectory(dir="build")
workspace = Path(session.name).resolve()
# VICE needs a non-empty TAP to start recording. Use 2048 short pulses.
BLANK_TAP = b"C64-TAPE-RAW" + bytes([1, 0, 0, 0]) + (2048).to_bytes(4, "little") + b"\x30" * 2048


def environment():
    home = workspace / "home"
    for folder in [".local/state/vice", ".config/vice"]:
        (home / folder).mkdir(parents=True, exist_ok=True)
    return dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                XDG_STATE_HOME=str(home / ".local/state"))


def firmware(name):
    return ["-basic", str(Path("build", name, "basic.bin").resolve()),
            "-kernal", str(Path("build", name, "kernal.bin").resolve())]


def symbol(name, label):
    lines = Path("build", name, "rom.lbl").read_text().splitlines()
    found = [int(line.split()[1], 16) for line in lines if line.endswith(" ." + label)]
    assert found, label
    if len(found) > 1 and name:
        # A local label may share its name with an entry point (the native
        # ROM has two "next"); the entry point stayed near its stock address.
        found.sort(key=lambda address: abs(address - symbol("", label)))
    return found[0]


def cia_sample(rom):
    # Only RND(0) jumps to STRNEX after reading the CIA. RND(1) and RND(-N)
    # fall through to the same label with the result of a calculation.
    address = symbol(rom, "rndsample") if rom else symbol("", "qsetnr") - 3
    offset = address - 0xe000
    kernal = Path("build", rom, "kernal.bin").read_bytes()
    assert kernal[offset:offset+3] == b"\x4c" + symbol(rom, "strnex").to_bytes(2, "little")
    return address


def check_cold_boot(extension="cart"):
    # No monitor or RAM loader. Only the assembled 6510
    # program can signal success by writing 42 to VICE's debug port.
    program = ("10 !org $c000\n20 !lda #42\n30 !sta $d7ff\n40 !rts\n"
               "50 !end\n60 sys49152\nrun\n")
    for standard in ("-pal", "-ntsc"):
        media = (firmware("native") if extension == "native" else
                 ["+easyflashcrtwrite", "-cartcrt", "build/inline.crt"])
        args = ["x64sc", "-default", "-console", standard, "+sound", "-warp", *media, "-debugcart",
                "-limitcycles", "7000000", "-keybuf", program.replace("\n", "\\n")]
        result = subprocess.run(args, env=environment(), capture_output=True, timeout=15)
        assert result.returncode == 42, (standard, result.stdout, result.stderr)
    print(f"{extension}: PAL and NTSC cold boots OK")


def run(program, interactive=False, extension="cart", rom="basic.bin", disk=None,
        tape=None, record=False, extra_args=(), stop_at=None, cycle_limit=None,
        artifacts=Path("build"), standard=None):
    args = ["x64sc", "-default", "-basic", str((Path("build") / rom).resolve()),
            "-kernal", str(Path("build/kernal.bin").resolve())]
    monitor = []
    start = 0xa474
    if extension == "native":
        args = ["x64sc", "-default", *firmware(extension)]
        start = symbol(extension, "readyx")
    elif extension == "cart":
        # VICE 3.10's flash writeback resets the CRT subtype and title.
        args += ["+easyflashcrtwrite", "-cartcrt", str(Path("build/inline.crt").resolve())]
    elif extension == "ram":
        monitor.append('bload "build/inline.bin" 0 9b00')
        program = "sys39680\nclr\n" + program
    elif extension:
        raise ValueError(extension)
    standard = standard or os.getenv("C64_TEST_VIDEO")
    if standard:
        if standard not in ("pal", "ntsc"):
            raise ValueError(standard)
        args.append("-" + standard)
    if disk:
        args += ["-8", str(disk)]
    if tape:
        args += ["+trapdevice1", "-1", str(tape)]
        monitor.append("tapectrl 4" if record else "tapectrl 1")
    args += extra_args
    if not interactive:
        args += ["-console", "-nativemonitor", "+sound", "-warp", "-limitcycles",
                 str(cycle_limit or (100000000 if tape else 30000000))]
        if stop_at is None:
            stop_at = 0xcfff
            program += "sys53247\n"
        monitor.append(f"break {stop_at:04x}")
    if monitor:
        monitor += ["delete 1", "x"]
        if tape:
            monitor.append("tapectrl 0")
        if not interactive:
            monitor += [f'bsave "{workspace}/dump.bin" 0 0000 ffff', "quit"]
        script = workspace / "start.mon"
        script.write_text("\n".join(monitor) + "\n")
        args += ["-initbreak", hex(start), "-moncommands", str(script)]
    args += ["-keybuf", program.lower().replace("\n", "\\n")]
    env = environment()
    if interactive:
        subprocess.run(args, env=env, check=True)
        return
    dump = workspace / "dump.bin"
    dump.unlink(missing_ok=True)
    result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=30 if tape or extra_args else 15)
    (artifacts / "vice.log").write_bytes(result.stdout)
    if result.returncode or not dump.exists():
        raise RuntimeError(result.stdout.decode(errors="replace")[-1800:])
    ram = dump.read_bytes()
    (artifacts / "dump.bin").write_bytes(ram)
    assert len(ram) == 65536
    if standard:
        assert ram[0x2a6] == (standard == "pal"), (standard, ram[0x2a6])
    screen = "".join(chr(c+64 if c < 32 else c) for c in ram[1024:2024])
    return ram, screen


def check_messages():
    # SYS reads the X register from 781. $A437 invokes the BASIC error vector.
    for first in range(1, 31, 3):
        program = "".join(f"POKE781,{i}:SYS42039\n" for i in range(first, first+3))
        stock, screen = run(program, extension=False)
        compact, actual = run(program, extension=False, rom="compact.bin")
        assert screen.count("ERROR") == 3, screen
        assert compact[0xa000:0xc000] == Path("build/compact.bin").read_bytes()
        assert stock[1024:2024] == compact[1024:2024], (first, screen, actual)
    print("All 30 error vector messages match the original screen")


def check_opcodes(extension):
    forms = {"s": "", "r": " TARGET", "i": " #$42", "z": " $42",
             "x": " $42,X", "w": " $42,Y", "y": " ($42,X)", "p": " ($42),Y",
             "a": " $1234", "X": " $1234,X", "Y": " $1234,Y", "j": " ($1234)"}
    cases = [(name, mode) for name, row in rows.items() for mode in row]
    assert len(cases) == 151
    for pos in range(0, len(cases), 15):
        lines = [name + forms[mode] for name, mode in cases[pos:pos+15]]
        source = "\n".join(lines + ["TARGET:", "RTS", ""])
        reference = workspace / "reference.s"
        reference.write_text(source)
        subprocess.run([".deps/cc65/bin/ca65", reference, "-o",
                        reference.with_suffix(".o")], check=True)
        subprocess.run([".deps/cc65/bin/ld65", "-t", "none", "-S", "0xc000",
                        reference.with_suffix(".o"), "-o", reference.with_suffix(".bin")], check=True)
        expected = reference.with_suffix(".bin").read_bytes()
        program = "10 !ORG $C000\n" + "".join(
            f"{i} ! {line}\n" for i, line in enumerate(source.splitlines(), 20))
        ram, screen = run(program + "99 !END\nRUN\n", extension=extension)
        actual = ram[0xc000:0xc000+len(expected)]
        assert actual == expected and "ERROR" not in screen, (source, screen, actual.hex(), expected.hex())
    print(f"{extension}: 151 official opcode encodings match ca65")


def check_basic(extensions=("cart", "ram")):
    program = """10 FOR I=1 TO 5:S=S+I:NEXT
20 DATA 4,"TEST":READ N,A$
30 IF S<>15 THEN STOP
40 GOSUB 60:END
60 PRINT A$;S*N:RETURN
LIST
RUN
"""
    snapshots = []
    for extension in (False, *extensions):
        ram, screen = run(program, extension=extension)
        assert "TEST 60" in screen and "ERROR" not in screen, screen
        snapshots.append(ram[0x801:int.from_bytes(ram[45:47], "little")])
    assert len(set(snapshots)) == 1
    print("BASIC V2 token stream and program results match")


def check_labels(extension="cart"):
    ram, screen = run("""10 !ORG $C000
50 ! BNE LOOP
30 ! LOOP:
20 ! JMP START
40 ! INX
60 ! START:
70 ! LDX #%11
80 ! LDA $0400,X
90 ! AND #255 ; AND:OR
100 ! RTS
110 !END
RUN
LIST
""", extension=extension)
    assert ram[0xc000:0xc00e] == bytes.fromhex("4c06c0 e8 d0fd a203 bd0004 29ff 60"), screen
    assert "90 ! AND #255 ; AND:OR" in screen
    print("LIST, out-of-order input, forward and backward references OK")


def check_hello(ram, screen):
    assert ram[0xc009:0xc00b] == b"\xe0\x10", screen  # CPX #16
    assert ram[0xc00e:0xc01e] == b"HELLO FROM 6510\r", screen
    assert "RUN HELLO FROM 6510 READY." in " ".join(screen.split()), screen


def check_text(extension):
    def execute(program):
        return run(program, extension=extension)

    check_hello(*execute(Path("examples/text.bas").read_text() + "RUN\n"))

    # Put the source under cartridge ROML. TEXT: is still a valid label.
    # Both branches span the literal, the empty string and a second directive.
    ram, screen = execute('''POKE43,1:POKE44,128:POKE32768,0:NEW
10 !ORG $C0FC
20 ! TEXT:
30 ! BNE LAST
40 ! TEXT "  PRINT: THEN ;  " ; END
50 ! TEXT ""
60 !TEXT"!END"
70 ! LAST:
80 ! BEQ TEXT
90 !END
RUN
RUN
LIST
''')
    data = b"  PRINT: THEN ;  !END"
    expected = bytes([0xd0, len(data)]) + data + bytes([0xf0, 256 - len(data) - 4])
    assert ram[0xc0fc:0xc0fc+len(expected)] == expected, screen
    assert '40 ! TEXT "  PRINT: THEN ;  " ; END' in screen and "ERROR" not in screen, screen

    # Inject high PETSCII bytes directly into the quoted payload on line 20
    # so neither the host keyboard nor VICE translates them.
    ram, screen = execute('10 !ORG $CFFD\n20 !TEXT"ABC"\n30 !END\n'
                          'P=PEEK(2049)+256*PEEK(2050)+10\n'
                          'POKE P,147:POKE P+1,193:POKE P+2,255\nRUN\n')
    assert ram[0xcffd:0xd000] == b"\x93\xc1\xff" and "ERROR" not in screen, screen
    ram, screen = execute('10 !ORG $CFFF\n20 ! TEXT "AB"\n30 !END\nPOKE53247,42\nRUN\n')
    assert "ILLEGAL QUANTITY ERROR IN 20" in " ".join(screen.split()), screen
    assert ram[0xcfff] == 42, "a first-pass overflow wrote a partial string"
    # Bit 7 terminates a keyword only in the ROM table. In the source,
    # $cf and $c5 must not turn truncated directives into ORG and TEXT.
    for line, source in (
        (10, '10 !O $C000\n20 !RTS\n30 !END\nPOKE2054,207\n'),
        (20, '10 !ORG $C000\n20 !TE"AB"\n30 !END\nPOKEPEEK(2049)+256*PEEK(2050)+6,197\n'),
    ):
        ram, screen = execute(source + "POKE49152,42\nRUN\n")
        assert f"SYNTAX ERROR IN {line}" in " ".join(screen.split()), screen
        assert ram[0xc000] == 42
    print(f"{extension}: TEXT, raw PETSCII, branches, LIST and ROM bounds OK")


def check_blocks(extension):
    def assemble(lines, expected=None, *, org=0xc0fc, error=None):
        body = "".join(f"{i} ! {line}\n" for i, line in enumerate(lines, 20))
        program = f"10 !ORG ${org:04X}\n{body}99 !END\n"
        ram, screen = run(program + f"POKE{org},42:POKE{org+1},42\nRUN\n", extension=extension)
        if error:
            assert f"?{error} ERROR IN 20" in " ".join(screen.split()), (body, screen)
            # A bad operand must leave the entire failing instruction alone.
            assert ram[org:org+2] == bytes([42, 42]), (body, ram[org:org+2])
        else:
            actual = ram[org:org+len(expected)]
            assert actual == expected and "ERROR" not in screen, (body, actual.hex(), screen)

    # Forward and backward differences, including a borrow across a page.
    for org in (0xc000, 0xc0fc):
        assemble(["TEXT MSGEND-MESSAGE", "MESSAGE:", 'TEXT $93,$05,"HELLO",$0D',
                  "MSGEND:", "LDX #MSGEND-MESSAGE", "TEXT 0,$22,%10101010,$FF"],
                 bytes.fromhex("08 93 05 48 45 4c 4c 4f 0d a2 08 00 22 aa ff"), org=org)
    assemble(["LDX #MSGEND-MESSAGE", "LDA MESSAGE-1,X", "TEXT MSGEND-MESSAGE",
              "MESSAGE:", 'TEXT 0,"A,;:",$FF ; comment', "MSGEND:", "TEXT MSGEND-MESSAGE"],
             bytes.fromhex("a2 06 bd 01 c1 06 00 41 2c 3b 3a ff 06"))
    assemble(["BNE SKIP", 'TEXT ""," A ",%1100', "SKIP:", "TEXT SKIP-SKIP", "BEQ SKIP"],
             bytes.fromhex("d0 04 20 41 20 0c 00 f0 fd"))
    assemble(["BNE SKIP-1", 'TEXT "#",$00,$FF', "SKIP:", "LDA SKIP-256,Y"],
             bytes.fromhex("d0 02 23 00 ff b9 01 c0"))
    assemble(["TEXT $C100-START,END-START", "START:", "LDA #$FF", "END:"],
             bytes.fromhex("02 02 a9 ff"))
    # A small difference still takes two address bytes. Plain literals
    # retain zero-page selection. Count the instructions themselves, too.
    assemble(["LDA E-S", "S:", "LDA $FF", "LDA $100", "E:", "LDA E-S", "TEXT E-S"],
             bytes.fromhex("ad 05 00 a5 ff ad 00 01 ad 05 00 05"))
    assemble(["TEXT $FFFF-65535,256-1", "LDY #$100 - %1", "JMP $FFFF-0"],
             bytes.fromhex("00 ff a0 ff 4c ff ff"))
    for n in (0, 1, 255, 256):
        data = ['TEXT "' + "A" * min(50, n-i) + '"' for i in range(0, n, 50)]
        block = ["S:", *data, "E:"]
        if n == 256:
            assemble(["TEXT E-S", *block], error="ILLEGAL QUANTITY")
            assemble(["LDX #E-S", *block], error="ILLEGAL QUANTITY")
            assemble(["LDA E-S", *block], b"\xad\x00\x01" + b"A"*n)
        else:
            assemble(["TEXT E-S", *block, "LDX #E-S"], bytes([n]) + b"A"*n + bytes([0xa2, n]))
    for base in (0, 128):
        lines = ["TEXT " + ",".join(f"${n:02X}" for n in range(i, i+16))
                 for i in range(base, base+128, 16)]
        assemble(lines, bytes(range(base, base+128)))
    assemble(["TEXT 0,1,$FF"], b"\0\1\xff", org=0xcffd)
    assemble(["TEXT 0,1,$FF"], org=0xcffe, error="ILLEGAL QUANTITY")
    # CHRGET skips spaces within numbers. TEXT can abut its first
    # operand. A comma still separates fields and quoted spaces survive.
    assemble(["ONE=1", "TEXT 1 2", "TEXTONE", "LDA #4 2", "LDA #$2 A",
              'TEXT 1,2,"A B"'], bytes.fromhex("0c 01 a9 2a a9 2a 01 02 41 20 42"))
    for field in ("0,", "0,,1", ",1", '"A",', '"A"0', '1,"OPEN', "E-MISSING",
                  "MISSING-E", "0-", "-1", "2-1-1", "1+2"):
        assemble(["TEXT " + field, "E:"], error="SYNTAX")
    for line in ("JMP ($2000-1)", "STX $0100-1,Y", "LDA #E-MISSING"):
        assemble([line, "E:"], error="SYNTAX")
    for line in ("TEXT 256", "TEXT 0-$FFFF", "TEXT 65535-1", "TEXT S-E", "TEXT S",
                 "LDA #256", "LDA #0-1", "LDA S-E", "LDA $10-$11,X"):
        assemble([line, "S:", "TEXT 5", "E:"], error="ILLEGAL QUANTITY")
    print(f"{extension}: all 256 bytes, mixed TEXT, block lengths, addressing and errors OK")


def check_native_control_flow():
    # BRK invokes the KERNAL warm start. Edit the same program and run
    # a second time without reinstalling anything or resetting the machine.
    ram, screen = run('10 !ORG $C000\n20 !BRK\n30 !NOP\n40 !RTS\n50 !END\n'
                      '60 SYS49152\nRUN\nLIST\n20 !LDA #42\nRUN\nPRINT PEEK(780)\n',
                      extension="native")
    assert "20 !BRK" in screen and "PRINT PEEK(780) 42" in " ".join(screen.split()), screen
    assert ram[0xc000:0xc004] == bytes.fromhex("a92a ea 60")
    # Extremes of a signed displacement, absolute fallback for short
    # addresses, the final writable byte and a second block in a loop.
    ram, screen = run('10 !ORG $C000\n20 !BNE $C081\n30 !BEQ $BF84\n'
                      '40 !LDA $01,Y\n50 !JMP $FF\n60 !END\n'
                      '70 FOR I=1 TO 2:GOSUB 100:NEXT:PRINT I:END\n'
                      '100 !ORG $CFFF\n110 !RTS\n120 !END\n130 RETURN\nRUN\n',
                      extension="native")
    assert ram[0xc000:0xc00a] == bytes.fromhex("d07f f080 b90100 4cff00"), screen
    assert ram[0xcfff] == 0x60 and "RUN 3 READY." in " ".join(screen.split()), screen
    _, screen = run('!ORG $C000\n', extension="native")
    assert "ILLEGAL DIRECT ERROR" in " ".join(screen.split()), screen
    print("native: warm start, multiple blocks, FOR/GOSUB and branch limits OK")


def check_native_extension():
    # Install a tiny BASIC extension like the ones on 1980s game disks.
    # Hook IGONE, parse "#expression,expression" at the stock entry points,
    # and pass ordinary statements to NGONE. No downloaded games needed.
    ram, screen = run("""10 !ORG $C000
20 ! LDY #1
30 ! LDA ($7A),Y
40 ! CMP #$23
50 ! BEQ CUSTOM
60 ! JMP $A7E4
70 ! CUSTOM:
80 ! JSR $73
90 ! JSR $B79B
100 ! STX $C100
110 ! JSR $AEFD
120 ! JSR $B79E
130 ! STX $C101
140 ! JMP $A7AE
150 !END
160 !ORG $C080
170 ! LDA #0
180 ! STA $0308
190 ! LDA #$C0
200 ! STA $0309
210 ! RTS
220 !END
230 SYS 49280
240 #3+4,6*7:PRINT PEEK(49408);PEEK(49409)
250 #1
260 #1,256
RUN
RUN 260
""", extension="native")
    text = " ".join(screen.split())
    assert ram[0x308:0x30a] == b"\x00\xc0"
    assert "RUN 7 42 ?SYNTAX ERROR IN 250" in text, text
    assert "?ILLEGAL QUANTITY ERROR IN 260" in text, text
    print("native: $0308 extension, byte arguments and errors OK")


def check_hex(extension="native"):
    program = """10 POKE [D020],[02]
20 POKE [C000],[AB]:PRINT PEEK([C000])
30 A=[FF]+1:PRINT A;[FFFF];[1000]*2;[7FFF]+1;[CDEF];[DEF];[FDEF]
40 IF A=[100] THEN PRINT "OK"
50 DATA [01],[02],[03],42,[FF],[CDEF]:READ B,C,D,E,F,G:PRINT B;C;D;E;F;G
60 PRINT VAL("[CDEF]");-[FF];-[FFFF];[FFFF]+1
"""
    ram, screen = run(program + "RUN\nRUN\n", extension=extension)
    text = " ".join(screen.split())
    assert ram[0xd020] & 15 == 2 and ram[0xc000] == 0xab, screen
    assert text.count("171 256 65535 8192 32768 52719 3567 65007 OK 1 2 3 42 255 52719 "
                      "52719 -255 -65535 65536") == 2, text
    # The first RUN ended with READY. before the second one started.
    assert "65536 READY. RUN 171" in text, text
    _, screen = run(program + "LIST\n", extension=extension)
    text = " ".join(screen.split())
    assert "20 POKE [C000],[AB]:PRINT PEEK([C000]) 30 A=[FF]+1" in text, text
    assert "50 DATA [01],[02],[03],42,[FF],[CDEF]" in text, text
    _, screen = run('PRINT [FFFF];1E-25;2^3;[00000];[DEF0];[8000]\n'
                    'PRINT -[FF]^2;(-[FF])^2;+[F]+1;2*[AB];-[0]\n', extension=extension)
    text = " ".join(screen.split())
    assert "65535 1E-25 8 0 57072 32768 READY." in text, text
    assert "-65025 65025 16 342 0 READY." in text, text
    # A nested PEEK and its argument must not overwrite POKE's address.
    ram, screen = run('10 !ORG $C000\n20 !INC $C0FF\n30 !RTS\n40 !END\n'
                      '50 POKE [C100],[A0]:POKE [C0FF],PEEK([C100])+[A]:SYS [C000]\n'
                      '60 PRINT PEEK([C0FF])\nRUN\n', extension=extension)
    assert ram[0xc0ff:0xc101] == b"\xab\xa0" and "RUN 171 READY." in " ".join(screen.split()), screen
    # Closing brackets separate F from OR, AB from STEP, DA from TAB.
    _, screen = run('10 FOR I=1 TO [AB]STEP2:N=N+1:NEXT\n'
                    '20 PRINT N;[FF]OR1;[FF]AND1;[DA]TAB(22)"OK"\nRUN\n', extension=extension)
    assert "RUN 86 255 1 218 OK READY." in " ".join(screen.split()), screen
    # No partial POKE or SYS before an error (#13). Both possible
    # destinations of the former $7F0FOR1 have observable, safe stubs.
    stubs = ('10 POKE 49152,0:POKE 49153,0\n'
             '20 FOR I=0 TO 3:READ A,B:POKE2032+I,A:POKE32527+I,B:NEXT\n'
             '30 DATA 238,238,0,1,192,192,96,96\n')
    for statement in ('SYS [7F0F]OR1', 'SYS [7F0FOR1', 'SYS $7F0FOR1',
                      'POKE [C000],[FFOR1', 'POKE [C000],$FFOR1'):
        ram, screen = run(stubs + '40 ' + statement + '\nRUN\n', extension=extension)
        if statement == 'SYS [7F0F]OR1':
            assert ram[0xc000:0xc002] == b'\0\1' and "ERROR" not in screen, screen
        else:
            assert ram[0xc000:0xc002] == b'\0\0' and "?SYNTAX ERROR IN 40" in " ".join(screen.split()), screen
    _, screen = run('10 DATA -[FF],+[10],[FFFF],[CDEF],-[8000],[10]\n'
                    '20 READ A,B,C,D,E%,F$:PRINT A;B;C;D;E%;F$\n'
                    '30 INPUT X,Y,Z:PRINT X;Y;Z\nRUN\n-[FFFF],+[10],[8000]\n', extension=extension)
    text = " ".join(screen.split())
    assert "RUN -255 16 65535 52719 -32768 [10]" in text and "-65535 16 32768 READY." in text, text
    _, screen = run('10 DATA [01] [02],[03]\n20 READ A,B\nRUN\n', extension=extension)
    assert "?SYNTAX ERROR IN 10" in " ".join(screen.split()), screen
    # VAL temporarily writes a zero after its argument. Check all program
    # bytes, including the closing quotes, after errors and a second RUN.
    values = ('10 PRINT VAL("[]");VAL("[10000]");VAL("-[1FFFF]");VAL("[FFG]")\n'
              '20 PRINT VAL("-[FF]");VAL("+[10]");VAL("12[34]");VAL("[FF]G")\n')
    before, _ = run(values, extension=extension)
    after, screen = run(values + 'RUN\nRUN\nLIST\n', extension=extension)
    end = int.from_bytes(before[45:47], "little")
    assert after[0x801:end] == before[0x801:end], screen
    text = " ".join(screen.split())
    assert text.count("RUN 0 0 0 0 -255 16 12 255 READY.") == 2, text
    assert 'LIST 10 PRINT VAL("[]");VAL("[10000]");' in text, text
    # $96 expands to DEF only in tokenized expressions.
    _, screen = run('10 X$=CHR$(150):PRINT VAL("["+X$+"]");VAL("[C"+X$+"]");VAL("$FF")\n'
                    '20 PRINT VAL("-[FF]"+X$);VAL("[FFFF]"+X$);VAL("[CDEF]");[CDEF]\n'
                    '30 INPUT A:PRINT A\nRUN\n[G]\n-[DEF]\n', extension=extension)
    text = " ".join(screen.split())
    assert "RUN 0 0 0 -255 65535 52719 52719" in text, text
    assert "?REDO FROM START ? -[DEF] -3567 READY." in text, text
    for literal, error in [("[]", "SYNTAX"), ("[G]", "SYNTAX"), ("[FF", "SYNTAX"),
                           ("[10000]", "ILLEGAL QUANTITY"), ("[100DEF]", "ILLEGAL QUANTITY"),
                           ("[1000DEF]", "ILLEGAL QUANTITY")]:
        _, screen = run(f'10 PRINT {literal}\nRUN\n', extension=extension)
        assert f"?{error} ERROR IN 10" in " ".join(screen.split()), screen
    # The tokenized program survives SAVE and LOAD with the hex spelling.
    with tempfile.TemporaryDirectory(dir="build") as directory:
        disk = Path(directory).resolve() / "hex.d64"
        subprocess.run(["c1541", "-format", "hex,01", "d64", str(disk)],
                       check=True, stdout=subprocess.DEVNULL)
        before, _ = run(program + 'SAVE"HEX",8\n', disk=disk, extension=extension)
        after, screen = run('LOAD"HEX",8\nRUN\n', disk=disk, extension=extension)
        end = int.from_bytes(before[45:47], "little")
        assert before[0x801:end] == after[0x801:end] and "171 256 65535" in " ".join(screen.split()), screen
        # A stock tokenizer also emits the DEF token inside [CDEF].
        prg = disk.with_suffix(".prg")
        subprocess.run(["petcat", "-w2", "-o", prg], check=True,
                       input=b'10 print [cdef];[ff]or1;[ff]and1\n')
        assert b"[C\x96]" in prg.read_bytes()
        subprocess.run(["c1541", disk, "-write", prg, "pet"], check=True, stdout=subprocess.DEVNULL)
        _, screen = run('LOAD"PET",8\nLIST\nRUN\n', disk=disk, extension=extension)
        assert "PRINT [CDEF];[FF]OR1;[FF]AND1 READY. RUN 52719 255 1 READY." in " ".join(screen.split()), screen
    print(f"{extension}: signed hex in expressions, POKE/PEEK, SYS, DATA, INPUT, VAL and SAVE/LOAD OK")


def check_memory(extension="cart"):
    def execute(program):
        return run(program, extension=extension)

    ram, screen = execute("")
    assert "38911 BASIC BYTES FREE" in screen
    assert ram[0x37:0x39] == b"\x00\xa0"
    assert ram[0x2b:0x2d] == b"\x01\x08"
    if extension == "native":
        def vectors(address, names):
            for i, name in enumerate(names.split()):
                start = address + 2*i
                assert int.from_bytes(ram[start:start+2], "little") == symbol(extension, name), name

        vectors(0x003, "flpint givayf")
        vectors(0x300, "nerror nmain ncrnch nqplop ngone neval")
        vectors(0x314, "key timb nnmi nopen nclose nchkin nckout nclrch nbasin nbsout "
                       "nstop ngetin nclall timb nload nsave")
        assert ram[0xb2:0xb4] == b"\x3c\x03"  # Datasette buffer
        assert ram[0xa000:0xc000] == Path("build/native/basic.bin").read_bytes()
        assert ram[0xe000:] == Path("build/native/kernal.bin").read_bytes()
    else:
        assert ram[0x304:0x306] != b"\x7c\xa5"
        assert ram[0x308:0x30a] != b"\xe4\xa7"
    # Move the entire BASIC source (and therefore the symbol table) under ROML.
    program = """POKE43,1:POKE44,128:POKE32768,0:NEW
10 !ORG $C000
20 ! JMP LONGERLABEL
30 ! LONG:
40 ! NOP
50 ! LONGERLABEL:
60 ! LDA #$44
70 ! STA $0400
80 ! BNE LONG
90 ! RTS
100 !END
110 PRINT "DONE"
RUN
RUN
"""
    ram, screen = execute(program)
    assert ram[0x2b:0x2d] == b"\x01\x80"
    assert ram[0xc000:0xc00c] == bytes.fromhex("4c04c0 ea a944 8d0004 d0f8 60"), screen
    assert screen.count("DONE") == 3 and "ERROR" not in screen, screen
    # More than 128 labels; cross a page boundary in the table.
    labels = "".join(f"{30+i} !L{chr(65+i//26)}{chr(65+i%26)}:\n" for i in range(131))
    ram, screen = execute("10 !ORG $C000\n20 !JMP LFA\n" + labels
                      + "200 !RTS\n210 !END\nRUN\n")
    assert ram[0xc000:0xc004] == bytes.fromhex("4c03c060"), screen
    block = """10 !ORG $C000
20 ! START:
30 ! LDA #$02
40 ! BNE START
50 !END
"""
    ram, screen = execute('5 DIM A%(16000):A%(16000)=32767:A$="MEMORY"+" OK"\n'
                      + block + "60 PRINT A$;A%(16000)\nRUN\n")
    assert ram[0x32] >= 128 and ram[0x37:0x39] == b"\x00\xa0"
    assert ram[0xc000:0xc004] == bytes.fromhex("a902 d0fc")
    assert "MEMORY OK 32767" in screen, screen
    for available in (3, 4):
        ram, screen = execute(f"5 POKE51,PEEK(49)+{available}:POKE52,PEEK(50)\n"
                          + block + "RUN\n")
        if available == 3:
            assert "OUT OF MEMORY ERROR IN 20" in " ".join(screen.split()), screen
        else:
            assert ram[0xc000:0xc004] == bytes.fromhex("a902 d0fc"), screen
    print(f"{extension}: upper RAM, repeated RUN, arrays, strings and symbol bounds OK")


def check_disk(export=False, extension="cart"):
    with tempfile.TemporaryDirectory(dir="build") as directory:
        disk = Path(directory).resolve() / "test.d64"
        subprocess.run(["c1541", "-format", "inline,01", "d64", str(disk)],
                       check=True, stdout=subprocess.DEVNULL)
        program = Path("examples/border.bas").read_text()
        before, screen = run(program + 'SAVE"DEMO",8\n', disk=disk, extension=extension)
        assert "ERROR" not in screen, screen
        after, screen = run('LOAD"DEMO",8\nRUN\n', disk=disk, extension=extension)
        end = int.from_bytes(before[45:47], "little")
        assert before[0x801:end] == after[0x801:end], screen
        assert after[0xc000:0xc006] == bytes.fromhex("a9028d20d060"), screen
        assert "BACK TO BASIC" in screen, screen
        if export:
            native, screen = run('LOAD"DEMO",8\nRUN\n', disk=disk, extension="native")
            assert native[0x801:end] == before[0x801:end], screen
            assert native[0xd020] & 15 == 2 and "BACK TO BASIC" in screen, screen
        text = Path("examples/text.bas").read_text()
        before, _ = run(text + 'SAVE"TEXT",8\n', disk=disk, extension="native" if export else extension)
        end = int.from_bytes(before[45:47], "little")
        for target in (("cart", "native") if export else (extension,)):
            after, screen = run('LOAD"TEXT",8\nLIST\nRUN\nRUN\n', disk=disk, extension=target)
            assert before[0x801:end] == after[0x801:end], screen
            assert '110 ! TEXT "HELLO FROM 6510",$0D' in screen, screen
            assert "70 ! CPX #MSGEND-MESSAGE" in screen, screen
            assert " ".join(screen.split()).count("RUN HELLO FROM 6510 READY.") == 2, screen
            check_hello(after, screen)
        if export:
            for name, result in (("CONSTANTS", "A"), ("JUMPS", "49162 49164 6 42"),
                                 ("EXPORT", "6 42")):
                source = Path(f"examples/{name.lower()}.bas").read_text()
                before, screen = run(source + f'SAVE"{name}",8\n', disk=disk, extension="native")
                assert "ERROR" not in screen, screen
                end = int.from_bytes(before[45:47], "little")
                for target in ("cart", "native"):
                    after, screen = run(f'LOAD"{name}",8\nRUN\n', disk=disk, extension=target)
                    assert before[0x801:end] == after[0x801:end], screen
                    assert f"RUN {result} READY." in " ".join(screen.split()), screen
            shutil.copyfile(disk, "build/demo.d64")
            print("Created build/demo.d64 and verified it on both cartridge and native ROMs")
    print("SAVE and LOAD across cold boots preserve the inline program")


def check_errors(rom="basic.bin", extension="cart"):
    ram, screen = run('10 !ORG 49152\n20 !JMP 65535\n30 !JSR $FFFF\n'
                      '40 !LDA %1111111111111111\n50 !LDA #255\n60 !LDA 256\n70 !END\nRUN\n',
                      rom=rom, extension=extension)
    assert ram[0xc000:0xc00e] == bytes.fromhex("4cffff 20ffff adffff a9ff ad0001"), screen
    for body, error in [
        ("20 ! STA #1", "SYNTAX ERROR IN 20"),
        ("20 ! :", "SYNTAX ERROR IN 20"),
        ("20 ! JMP MISSING", "SYNTAX ERROR IN 20"),
        ("20 ! HERE:\n30 ! HERE:", "SYNTAX ERROR IN 30"),
        ("20 ! LDA #256", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! BNE $C082", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! BNE $BF81", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! JMP 65536", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! JMP 65540", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! JMP 66560", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! JMP $10000", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! JMP %10000000000000000", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! JMP %2", "SYNTAX ERROR IN 20"),
        ("20 ! RTS $10", "SYNTAX ERROR IN 20"),
        ("20 ! STA", "SYNTAX ERROR IN 20"),
        ("20 ! BNE #1", "SYNTAX ERROR IN 20"),
        ("20 ! LDB $2000", "SYNTAX ERROR IN 20"),
        ('20 ! TEXT', "SYNTAX ERROR IN 20"),
        ('20 ! TEXT X', "SYNTAX ERROR IN 20"),
        ('20 ! TEXT "OPEN', "SYNTAX ERROR IN 20"),
        ('20 ! TEXT "A"X', "SYNTAX ERROR IN 20"),
        ('20 ! TEXT "A":', "SYNTAX ERROR IN 20"),
        ('20 ! TEX "A"', "SYNTAX ERROR IN 20"),
        ('20 ! TEXTS "A"', "SYNTAX ERROR IN 20"),
        ("20 ! JMP", "SYNTAX ERROR IN 20"),
        ("20 ! JMP ($10,X)", "SYNTAX ERROR IN 20"),
        ("20 ! BNE $10,X", "SYNTAX ERROR IN 20"),
    ]:
        _, screen = run(f"10 !ORG $C000\n{body}\n40 !END\nRUN\n", rom=rom, extension=extension)
        assert error in " ".join(screen.split()), (body, screen)
    _, screen = run("10 !ORG $CFFF\n20 ! LDA #1\n30 !END\nRUN\n", rom=rom, extension=extension)
    assert "ILLEGAL QUANTITY ERROR IN 20" in " ".join(screen.split()), screen
    print(f"{rom}: invalid operands, labels, ranges and output bounds rejected")


def check_example(example, rom="basic.bin", extension="cart"):
    ram, screen = run(example + "run\n", rom=rom, extension=extension)
    assert ram[0xc000:0xc006] == bytes.fromhex("a9 02 8d 20 d0 60"), screen
    assert ram[0xd020] & 15 == 2 and screen.count("BACK TO BASIC") == 2, screen
    print(f"{extension}/{rom}: inline assembly, SYS and return to BASIC OK")


if __name__ == "__main__":
    example = Path("examples/border.bas").read_text()
    if "--native" in sys.argv:
        if "--interactive" in sys.argv:
            run(example + "list\n", interactive=True, extension="native")
        else:
            check_cold_boot("native")
            check_example(example, extension="native")
            check_labels("native")
            check_text("native")
            check_blocks("native")
            check_native_control_flow()
            check_native_extension()
            check_hex()
            check_memory("native")
            check_disk(extension="native")
            check_errors(extension="native")
            check_basic(("native",))
            check_opcodes("native")
        sys.exit(0)
    cartridge = Path("build/inline.crt")
    image = cartridge.read_bytes()
    assert image[0x16:0x1b] == bytes.fromhex("0020 0100 01"), "Expected EasyFlash subtype 1"
    if "--interactive" in sys.argv:
        run(example + "list\n", interactive=True)
    elif "--demo" in sys.argv:
        check_disk(export=True)
    else:
        check_cold_boot()
        for rom in ("basic.bin", "compact.bin"):
            check_example(example, rom)
            check_errors(rom)
        check_basic()
        check_labels()
        check_memory()
        for extension in ("cart", "ram"):
            check_text(extension)
            check_blocks(extension)
            check_disk(extension=extension)
            check_opcodes(extension)
        check_messages()
    assert cartridge.read_bytes() == image, "VICE changed the cartridge image"
