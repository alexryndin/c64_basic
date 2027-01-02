"""Export selected assembler labels to numeric BASIC variables in VICE."""
from pathlib import Path
import subprocess
import sys
import tempfile

from vice import run

# DD exists before the block. The assembler creates AA and EE while
# preserving the arrays that share their names and both return addresses.
program = '''5 DIM AA$(80),EE%(150):AA$(80)="HE"+"LLO":EE%(150)=2345:DD=-5
6 FOR I=1 TO 2:GOSUB 90:NEXT:END
90 GOSUB 100:RETURN
100 !ORG $C000
110 ! INCREMENT:AA
120 ! I:
130 ! CLC
140 ! ADC #ONE
150 ! RTS
160 ! DOUBLE:DD
170 ! ASL
180 ! RTS
190 ! FINISH:EE
195 ! ONE=1
200 !END
210 PRINT AA;DD;EE;EE-AA
220 POKE 780,21:SYS DD:PRINT PEEK(780);AA$(80);EE%(150);I
230 POKE 780,20:SYS AA:PRINT PEEK(780):RETURN
'''


def check_exports(extension):
    def assemble(text, expected, disk=None):
        ram, screen = run(text, extension=extension, disk=disk)
        output = " ".join(screen.split())
        assert expected in output and ("ERROR" in expected or "ERROR" not in output), (text, expected, screen)
        return ram

    # Existing and new variables, also with the block above ROML and after an edit.
    for prefix in ("", "POKE43,1:POKE44,128:POKE32768,0:NEW\n"):
        for edit, added in (("", 0), ("155 ! NOP\n", 1)):
            text = prefix + program + "RUN\n" + edit + "RUN\n"
            line = f"49152 {49156+added} {49158+added} {6+added} 42 HELLO 2345"
            ram = assemble(text, line + " 1 21 " + line + " 2 21 READY.")
            assert ram[0xc000:0xc006+added] == bytes.fromhex("18 69 01 60" + " ea"*added + " 0a 60")
    print(f"{extension}: two SYS, forward constant, arrays, local I, FOR, GOSUB, edit and RUN OK")

    # Export into XX next to arrays of both other types. After each STOP,
    # CONT must return via the live GOSUB and resume READ at the next field.
    assemble('1 DIM XX%(20),XX$(20):XX%(20)=-1432:XX$(20)="AB"+"CD"\n'
             '2 DATA 17,25,61,83\n'
             '3 READ A,B:FOR I=1 TO 2:GOSUB 100:READ Q:PRINT Q;:NEXT\n'
             '4 PRINT XX%(20);XX$(20):END\n'
             '100 !ORG $C0FE\n110 ! EX:XXLONG\n120 ! LDA #42\n130 ! RTS\n140 !END\n'
             '150 SYS XX:PRINT PEEK(780);I;A+B;:STOP\n160 RETURN\nRUN\nCONT\nCONT\n',
             "RUN 42 1 42 BREAK IN 150 READY. CONT 61 42 2 42 BREAK IN 150 READY. "
             "CONT 83 -1432 ABCD READY.")

    block = "10 !ORG $C000\n20 ! BASE:AA\n" + "".join(f'{n} ! TEXT "' + "A"*64 + '"\n' for n in range(30, 35))
    assemble(block + "40 ! ENTRY:DD\n50 ! LDA #42\n60 ! RTS\n70 ! FINISH:EE\n80 !END\n"
                    "90 SYS DD:PRINT DD;EE-AA;PEEK(780)\nRUN\n", "RUN 49472 323 42 READY.")
    assemble("10 !ORG $CFFF\n20 ! RTS\n30 ! LAST:E\n40 !END\n50 PRINT E\nRUN\n", "RUN 53248 READY.")
    # Empty blocks can still name any 16-bit address, including zero.
    for value in (0, 1, 255, 256, 32767, 32768, 65535):
        assemble(f"10 !ORG ${value:04X}\n20 ! ENTRY:ABCD\n30 !END\n40 PRINT AB\nRUN\n",
                 f"RUN {value} READY.")
    print(f"{extension}: 323-byte block, end at $D000, unsigned addresses and BASIC alias OK")

    # Only plain numeric names: no system variables, strings, integers or arrays.
    for target in ("TI", "ST", "TI$", "A$", "A%", "A(2)", "A,$", "(A)", "AA+1", "A A", "1", "A1",
                   "@", "A:", "A=1", "STATUS", "TIME"):
        assemble(f"10 !ORG $C000\n20 ! ENTRY:{target}\n30 ! RTS\n40 !END\nRUN\n", "SYNTAX ERROR IN 20")
    for line in ("ONE=1:D", "ONE :D", "@D", ":D"):
        assemble(f"10 !ORG $C000\n20 ! {line}\n30 !END\nRUN\n", "SYNTAX ERROR IN 20")
    for line in ("ENTRY:", "ENTRY:B", "ENTRY=1"):
        assemble(f"10 !ORG $C000\n20 ! ENTRY:A\n30 ! {line}\n40 !END\nRUN\n", "SYNTAX ERROR IN 30")
    # A bad suffix stops pass one before any assignments or emission.
    # PTRGET rejects reserved names on pass two, after earlier exports.
    for target, address, byte in (("A(2)", 0, 42), ("TI", 49152, 0xea), ("ST", 49152, 0xea)):
        ram = assemble("5 POKE49152,42\n10 !ORG $C000\n15 ! FIRST:D\n20 ! NOP\n"
                       f"30 ! ENTRY:{target}\n40 !END\nRUN\nPRINT D\n",
                       f"?SYNTAX ERROR IN 30 READY. PRINT D {address} READY.")
        assert ram[0xc000] == byte

    # A new variable needs seven bytes next to the four-byte label.
    # At seven bytes, PTRGET collects strings. Stop before a lookup
    # could read an overwritten entry or follow the changed FRETOP.
    for free in (3, 4, 7, 8, 10, 11, 12):
        text = (f"5 POKE51,PEEK(49)+{free}:POKE52,PEEK(50)\n10 !ORG $C000\n20 ! ENTRY:D\n"
                "30 ! LDA #42\n40 ! RTS\n45 ! JMP ENTRY\n50 !END\n60 PRINT D:SYS D:PRINT PEEK(780)\nRUN\n")
        assemble(text, "RUN 49152 42 READY." if free >= 11 else "OUT OF MEMORY ERROR IN 20")
    assemble("5 D=1:POKE51,PEEK(49)+4:POKE52,PEEK(50)\n10 !ORG $C000\n20 ! ENTRY:D\n"
             "30 ! RTS\n40 !END\n50 PRINT D\nRUN\n", "RUN 49152 READY.")
    # Force collection with a live string, a discarded one and an array
    # that must move. The error leaves all the BASIC data usable.
    ram = assemble('1 DIM B%(129):B%(129)=3251:A$="HE"+"LLO"\n2 C$="LO"+"ST":C$=""\n'
                   "5 POKE51,PEEK(49)+7:POKE52,PEEK(50)\n10 !ORG $C000\n20 ! ENTRY:D\n"
                   "30 ! JMP ENTRY\n40 !END\nRUN\nPRINT A$;B%(129);D\n",
                   "?OUT OF MEMORY ERROR IN 20 READY. PRINT A$;B%(129);D HELLO 3251 0 READY.")
    assert int.from_bytes(ram[51:53], "little") == int.from_bytes(ram[55:57], "little") - 5

    # The full label is an operand, the suffix is a separate BASIC name.
    assemble("10 !ORG $C000\n20 ! ENTRY:D\n30 ! JMP D\n40 !END\nRUN\n", "SYNTAX ERROR IN 30")
    assemble("10 !ORG $C000\n20 ! LDA COLOR\n30 ! STA $D020\n40 ! RTS\n"
             "50 ! COLOR:C ; BYTE ADDRESS\n60 ! TEXT 0\n70 !END\n"
             "80 POKE C,2:SYS 49152:PRINT C;PEEK(53280)AND15\nRUN\n", "RUN 49159 2 READY.")
    ram = assemble("10 !ORG $C000\n20 ! JMP EXPORT\n30 ! EXAMPLE:D\n40 ! NOP\n50 ! EXPORT:D\n"
                   "60 ! LDA #42\n70 ! RTS\n80 ! TEXT EXPORT-EXAMPLE\n90 !END\n"
                   "100 SYS D:PRINT D;PEEK(780)\nRUN\n", "RUN 49156 42 READY.")
    assert ram[0xc000:0xc008] == bytes.fromhex("4c 04 c0 ea a9 2a 60 01")
    print(f"{extension}: invalid targets, ST/TI, existing and new variables under memory pressure OK")

    with tempfile.TemporaryDirectory(dir="build") as folder:
        disk = Path(folder).resolve() / "export.d64"
        subprocess.run(["c1541", "-format", "export,01", "d64", str(disk)], check=True,
                       stdout=subprocess.DEVNULL)
        saved = assemble(program + 'SAVE"EX",8\n', "READY.", disk)
        loaded = assemble('LOAD"EX",8\nLIST\nRUN\n', "RUN 49152 49156 49158 6 42 HELLO 2345 1", disk)
        stop = int.from_bytes(saved[45:47], "little")
        assert saved[0x801:stop] == loaded[0x801:stop]
    print(f"{extension}: SAVE / LOAD OK")

    # Reassemble after inserting an instruction or five lines of data.
    example = Path("examples/export.bas").read_text()
    padding = "".join(f'{n} ! TEXT "' + "A"*64 + '"\n' for n in range(51, 56))
    for edit, added in (("", 0), ("45 ! NOP\n", 1), (padding, 320)):
        assemble(example + "RUN\n" + edit + "RUN\nPRINT A;D;E\n",
                 f"RUN {6+added} 42 READY. PRINT A;D;E 49152 {49156+added} {49158+added} READY.")
    print(f"{extension}: export example OK")


if __name__ == "__main__":
    for mode in sys.argv[1:] or ("native", "cart", "ram"):
        check_exports(mode)
