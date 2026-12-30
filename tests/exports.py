"""Pass assembler addresses to BASIC variables with ! @NAME in VICE."""
from pathlib import Path
import subprocess
import sys
import tempfile

from vice import run

# DD exists before the block; the assembler creates AA and EE.
program = '''5 DIM A$(80),B%(150):A$(80)="HE"+"LLO":B%(150)=2345:DD=-5
6 FOR I=1 TO 2:GOSUB 100:NEXT:END
100 !ORG $C000
110 ! @AA
120 ! I:
130 ! CLC
140 ! ADC #ONE
150 ! RTS
160 ! @DD
170 ! ASL
180 ! RTS
190 ! @EE
195 ! ONE=1
200 !END
210 PRINT AA;DD;EE;EE-AA
220 POKE 780,21:SYS DD:PRINT PEEK(780);A$(80);B%(150);I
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

    block = "10 !ORG $C000\n20 ! @AA\n" + "".join(f'{n} ! TEXT "' + "A"*64 + '"\n' for n in range(30, 35))
    assemble(block + "40 ! @DD\n50 ! LDA #42\n60 ! RTS\n70 ! @EE\n80 !END\n"
                    "90 SYS DD:PRINT DD;EE-AA;PEEK(780)\nRUN\n", "RUN 49472 323 42 READY.")
    assemble("10 !ORG $CFFF\n20 ! RTS\n30 ! @E\n40 !END\n50 PRINT E\nRUN\n", "RUN 53248 READY.")
    assemble("10 !ORG $C100\n20 ! @ABCD\n30 ! RTS\n40 !END\n50 PRINT AB\nRUN\n", "RUN 49408 READY.")
    print(f"{extension}: 323-byte block, end at $D000, BASIC name alias OK")

    # Only plain numeric names: no system variables, strings, integers or arrays.
    for target in ("TI", "ST", "TI$", "A$", "A%", "A(2)", "A,$", "(A)", "AA+1", "A A", "1", "A1",
                   "", "@", ";X", "A:"):
        assemble(f"10 !ORG $C000\n20 ! @{target}\n30 ! RTS\n40 !END\nRUN\n", "SYNTAX ERROR IN 20")

    # A new variable needs seven bytes next to the symbol table.
    for free in (3, 4, 7, 8, 10, 11, 12):
        text = (f"5 POKE51,PEEK(49)+{free}:POKE52,PEEK(50)\n10 !ORG $C000\n20 ! @D\n30 ! LDA #42\n"
                "40 ! RTS\n50 !END\n60 PRINT D:SYS D:PRINT PEEK(780)\nRUN\n")
        assemble(text, "RUN 49152 42 READY." if free >= 7 else "OUT OF MEMORY ERROR IN 20")
    # Creating the variable may collect strings and move FRETOP: the fixed
    # table boundary must still end the search for an unknown name.
    assemble("5 POKE51,PEEK(49)+7:POKE52,PEEK(50)\n10 !ORG $C000\n20 ! @D\n30 ! LDA UNKNOWN\n"
             "40 ! RTS\n50 !END\nRUN\n", "SYNTAX ERROR IN 30")
    assemble("5 D=1:POKE51,PEEK(49):POKE52,PEEK(50)\n10 !ORG $C000\n20 ! @D\n30 ! LDA #42\n"
             "40 ! RTS\n50 !END\n60 PRINT D:SYS D:PRINT PEEK(780)\nRUN\n", "RUN 49152 42 READY.")
    for free in (8, 10, 11, 12):
        text = (f"5 POKE51,PEEK(49)+{free}:POKE52,PEEK(50)\n10 !ORG $C000\n15 ! ENTRY:\n20 ! @D\n"
                "30 ! LDA #42\n40 ! RTS\n50 !END\n60 PRINT D:SYS D:PRINT PEEK(780)\nRUN\n")
        assemble(text, "RUN 49152 42 READY." if free >= 11 else "OUT OF MEMORY ERROR IN 20")
    # An exported name is a variable, not a symbol: it cannot be an operand.
    assemble("10 !ORG $C000\n20 ! @D\n30 ! JMP D\n40 !END\nRUN\n", "SYNTAX ERROR IN 30")
    assemble("10 !ORG $C000\n20 ! LDA COLOR\n30 ! STA $D020\n40 ! RTS\n50 ! COLOR:\n"
             "55 ! @C ; BYTE ADDRESS\n60 ! TEXT 0\n70 !END\n"
             "80 POKE C,2:SYS 49152:PRINT C;PEEK(53280)AND15\nRUN\n", "RUN 49159 2 READY.")
    assemble("10 !ORG $C000\n20 ! JMP LAST\n30 ! @D\n40 ! NOP\n50 ! @D\n60 ! LAST:\n"
             "70 ! LDA #42\n80 ! RTS\n90 !END\n100 SYS D:PRINT D;PEEK(780)\nRUN\n", "RUN 49156 42 READY.")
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

    # The demo example: both addresses follow an inserted instruction.
    example = Path("examples/export.bas").read_text()
    assemble(example + "RUN\n", "RUN 49152 49156 42 READY.")
    assemble("45 ! NOP\n" + example + "RUN\n", "RUN 49152 49157 42 READY.")
    print(f"{extension}: export example OK")


if __name__ == "__main__":
    for mode in sys.argv[1:] or ("native", "cart", "ram"):
        check_exports(mode)
