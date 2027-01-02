"""Edit, break, repair and run the same assembly program without resetting VICE."""
import argparse
from contextlib import contextmanager
from pathlib import Path
from random import Random

from games import display
from monitor import Machine
from vice import run, workspace


PROGRAM = """5 DIM B%(12):B%(12)=317:A$="HE"+"LLO":POKE50176,0
6 FOR I=1 TO 2
8 GOSUB 100:NEXT I:END
100 !ORG $C0FA
110 ! ENTRY:D
120 ! LDA #K
130 ! BNE DONE
140 ! TEXT "ABC"
150 ! DONE:
160 ! RTS
170 ! K=42
175 ! BIG=256
180 ! FINISH:E
190 !END
200 SYS D:POKE50176,PEEK(780):POKE50177,E-D:POKE50178,I
210 IF B%(12)<>317 OR A$<>"HELLO" THEN STOP
220 RETURN
"""
ORIGINAL = {int(s.split()[0]): s for s in PROGRAM.splitlines()}
INITIAL = bytes.fromhex("a9 2a d0 03 41 42 43 60")
ENTRY, MARK, RESULT = 0xc0fa, 0xc300, 0xc400
ERRORS = {11: "SYNTAX", 14: "ILLEGAL QUANTITY", 16: "OUT OF MEMORY"}

# Line to change, replacement, error number, offending line. An empty
# replacement deletes a line. Line 7 forces a three-byte gap before pass one.
FAULTS = [
    (7, "POKE51,(PEEK(49)+3)AND255:POKE52,PEEK(50)-(PEEK(49)>252)", 16, 110),
    (100, "!ORG $CFFF", 14, 120),
    (110, "! ENTRY:D(2)", 11, 110),
    (120, "! LDX #BIG", 14, 120),
    (120, "! LDA (BIG,X)", 14, 120),
    (120, "! LDA (BIG),Y", 14, 120),
    (120, "! STA #K", 11, 120),
    (120, "! JMP MISSING", 11, 120),
    (130, "! BEQ $C17E", 14, 130),  # +128
    (130, "! BPL $C07D", 14, 130),  # -129
    (140, '! TEXT "OPEN', 11, 140),
    (140, '! TEXT "X",K-256', 14, 140),
    (150, "! DONE:TI", 11, 150),
    (170, "! K=256", 14, 120),
    (180, "! ENTRY:", 11, 180),
    (190, "", 11, 200),
]


def edits(seed, rounds):
    """Return each input and the bytes it should write over the previous run."""
    rng = Random(seed)
    code = INITIAL
    yield PROGRAM, None, code
    for _ in range(rounds):
        for line, replacement, error, where in rng.sample(FAULTS, len(FAULTS)):
            # A second-pass TEXT error leaves the preceding fields and
            # the already resolved branch in memory. An invalid instruction
            # leaves its opcode and operand intact.
            prefix = code[:2] + b"\xd0\x02X" if where == 140 and error == 14 else b""
            yield f"{line} {replacement}".rstrip()+"\n", (error, where), prefix
            value = rng.randint(1, 255)
            data = "".join(rng.choices("ABCXYZ0123456 ;:", k=rng.randrange(49)))
            restore = "" if line in (140, 170) else ORIGINAL.get(line, str(line)) + "\n"
            code = bytes([0xa9, value, 0xd0, len(data)]) + data.encode() + b"\x60"
            yield restore + f'140 ! TEXT "{data}"\n170 ! K={value}\n', None, code
    yield ORIGINAL[140] + "\n" + ORIGINAL[170] + "\n", None, INITIAL


@contextmanager
def session(build, video, dest, edits, limit):
    dest.mkdir(parents=True, exist_ok=True)
    # A separate SYS to an RTS marks each return to direct mode, even when
    # an assembler error prevented BASIC from reaching the actual SYS D.
    commands = "SYS39680\nCLR\n" if build == "ram" else ""
    commands += f"POKE{MARK},96\n"
    commands += "".join(text + f"RUN\nSYS{MARK}\n" for text in edits)
    (dest / "session.bas").write_text(commands)
    args = ["-" + video]
    if build == "cart":
        args += ["+easyflashcrtwrite", "-cartcrt", "build/inline.crt"]
    with Machine("native" if build == "native" else "", extra_args=args,
                 keybuf=commands.lower().replace("\n", "\\n"), limit=limit,
                 log=dest / "monitor.log") as m:
        if build == "ram":
            m.cmd('bload "build/inline.bin" 0 9b00')
        m.cmd("fill c000 cfff a5")
        yield m


def initial_ram():
    expected = bytearray([0xa5])*4096
    expected[MARK-0xc000] = 0x60
    return expected


def check(build, video, seed, rounds):
    dest = Path("build/asm-recovery") / f"{build}-{video}-{seed}"
    steps = list(edits(seed, rounds))
    expected = initial_ram()
    with session(build, video, dest, (text for text, _, _ in steps), 60+len(steps)*3) as m:
        for i, (edit, error, code) in enumerate(steps):
            context = (build, video, seed, i, edit, dest)
            if error:
                number, line = error
                pc, out = m.until_any((ENTRY, MARK, 0xa437))
                assert pc == 0xa437 and m.line() == line and f" X:{number:02X} " in out, (context, out)
                expected[RESULT-0xc000] = 0
            else:
                for _ in range(2):
                    pc, out = m.until_any((ENTRY, MARK, 0xa437))
                    assert pc == ENTRY and m.line() == 200, (context, out)
                expected[RESULT-0xc000:RESULT-0xc000+3] = bytes([code[1], len(code), 2])
            pc, out = m.until_any((ENTRY, MARK, 0xa437))
            assert pc == MARK, (context, out)
            ram = m.dump(dest / "last.bin")
            assert ram[0x2a6] == (video == "pal"), context
            if error:
                assert f"?{ERRORS[number]} ERROR IN {line} READY." in display(ram), context
            expected[ENTRY-0xc000:ENTRY-0xc000+len(code)] = code
            actual = ram[0xc000:0xd000]
            if actual != expected:
                offset = next(k for k in range(4096) if actual[k] != expected[k])
                raise AssertionError((context, f"${0xc000+offset:04X}", actual[offset], expected[offset]))
            if i == 0:
                cold = ram
            if i == len(steps)-1:
                # Active BASIC data and the reassembled routine must be
                # identical to the first, clean RUN. Ignore stale free RAM.
                end = int.from_bytes(ram[49:51], "little")
                heap = int.from_bytes(ram[51:53], "little")
                top = int.from_bytes(ram[55:57], "little")
                for lo, hi in ((43, 53), (55, 57), (0x801, end), (heap, top), (ENTRY, ENTRY+len(code))):
                    assert cold[lo:hi] == ram[lo:hi], (context, hex(lo), hex(hi))
    print(f"{build} {video}: {len(steps)} RUNs, {len(FAULTS)*rounds} errors and repairs, cold state OK")


def memory_pressure(build, video):
    # Limit BASIC with MEMSIZ/CLR. This listing ends its array at $0CD5
    # before the export and has five live string bytes. Exercise failure
    # before reserving the label, during collection and after moving B%().
    for gap in (3, 7, 10):
        program = f'''1 POKE55,{218+gap}:POKE56,12:CLR
2 DIM B%(512):B%(512)=317:A$="HE"+"LLO"
3 FOR I=1 TO 3:GOSUB 100:NEXT I:END
100 !ORG $C000
110 ! AAHERE:XX
120 ! LDA #42
130 ! RTS
140 !END
150 SYS XX:PRINT XX;PEEK(780);I;B%(512);A$:RETURN
POKE49152,99
RUN
PRINT A$;B%(512);PEEK(49152)
1 POKE55,229:POKE56,12:CLR
RUN
'''
        ram, screen = run(program, extension=build, standard=video, artifacts=workspace)
        text = " ".join(screen.split())
        assert "?OUT OF MEMORY ERROR IN 110 READY. PRINT A$;B%(512);PEEK(49152) HELLO 317 99" in text, text
        assert "RUN 49152 42 1 317 HELLO 49152 42 2 317 HELLO 49152 42 3 317 HELLO READY." in text, text
        # With exactly eleven bytes, XX takes seven and the label fits.
        assert ram[0x31:0x35] == bytes.fromhex("dc 0c e0 0c") and ram[0xc000:0xc003] == b"\xa9*`"


def symbol_pages(build, video):
    # HELLO occupies $8002..$8006. The first entry straddles the EasyFlash
    # boundary: its source pointer is in RAM below ROML, its value under ROML.
    names = [chr(65+i//26)+chr(65+i%26)+"SHORTSUFFIX" for i in range(129)]
    program = [
        "1 POKE55,7:POKE56,128:CLR",
        '5 DIM A%(128):A%(128)=317:V$="HE"+"LLO"',
        "10 !ORG $C0FE", "20 ! ENTRY:D", "30 ! LDA #"+names[0], "31 ! RTS",
        *(f"{100+i} ! {name}={i+1}" for i, name in enumerate(names)),
        *(f"{300+i} ! TEXT {name}" for i, name in enumerate(reversed(names))),
        "495 ! JMP ENTRY", "500 ! FINISH:E", "510 !END",
        "520 SYS D:PRINT D;E;PEEK(780);A%(128);V$",
    ]
    # Replace the last constant with a duplicate of the first, then repair
    # it with a different value and force a fresh lookup.
    commands = ["\n".join(program)+"\n", f"228 ! {names[0]}=255\n", f"228 ! {names[-1]}=255\n"]
    dest = Path("build/asm-recovery") / f"symbols-{build}-{video}"
    expected = initial_ram()
    with session(build, video, dest, commands, 300) as m:
        for step, last in enumerate((129, None, 255)):
            pc, out = m.until_any((0xc0fe, MARK, 0xa437))
            if last is None:
                assert pc == 0xa437 and m.line() == 228 and " X:0B " in out, out
            else:
                assert pc == 0xc0fe and m.line() == 520, out
            pc, out = m.until_any((0xc0fe, MARK, 0xa437))
            assert pc == MARK, out
            ram = m.dump(dest / f"{step}.bin")
            assert ram[0x2a6] == (video == "pal")
            assert ram[0x33:0x35] == b"\x02\x80" and ram[0x8002:0x8007] == b"HELLO"
            if last is not None:
                expected[0xfe:0x185] = bytes([0xa9, 1, 0x60, last, *range(128, 0, -1), 0x4c, 0xfe, 0xc0])
            assert ram[0xc000:0xd000] == expected, (build, video, step)
            if last is None:
                assert "RUN ?SYNTAX ERROR IN 228 READY." in display(ram)
                continue
            assert display(ram).endswith(f"RUN 49406 49541 1 317 HELLO READY. SYS{MARK}")
            values = [0xc0fe, *range(1, 129), last, 0xc185]
            for i, (name, value) in enumerate(zip(["ENTRY", *names, "FINISH"], values, strict=True)):
                slot = 0x8002 - 4*(i+1)
                ptr = int.from_bytes(ram[slot:slot+2], "little")
                delimiter = ":" if name in ("ENTRY", "FINISH") else "="
                assert ram[ptr:ptr+len(name)+1] == (name+delimiter).encode(), (step, name, ptr)
                assert ram[slot+2:slot+4] == value.to_bytes(2, "little"), (step, name, value)
    print(f"{build} {video}: 131 symbols across $8000, late duplicate and recovery OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=6510)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("rounds must be positive")
    for build in ("native", "cart", "ram"):
        for video in ("pal", "ntsc"):
            memory_pressure(build, video)
            symbol_pages(build, video)
            check(build, video, args.seed, args.rounds)
