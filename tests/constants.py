"""Exercise assembler symbols and the BASIC jump table example in VICE."""
from pathlib import Path
import sys

from vice import run


def check_constants(extension):
    def assemble(lines, expected="", *, org=0xc000, error=None):
        body = "".join(f"{n} ! {line}\n" for n, line in enumerate(lines, 20))
        program = f"10 !ORG ${org:04X}\n{body}99 !END\nRUN\n"
        ram, screen = run(program, extension=extension)
        if error:
            assert f"?{error}" in " ".join(screen.split()), (body, screen)
        else:
            data = bytes.fromhex(expected)
            actual = ram[org:org+len(data)]
            assert actual == data and "ERROR" not in screen, (body, actual.hex(), screen)

    program = Path("examples/constants.bas").read_text()
    for edit, colour in (("", 2), ("40 ! RED=%110\nLIST\n", 6)):
        ram, screen = run(program + "RUN\n" + edit + "RUN\n", extension=extension)
        assert ram[0xc000:0xc00b] == bytes([0xa9, colour]) + bytes.fromhex("8d20d0 a941 20d2ff 60")
        assert ram[0xd020] & 15 == colour and "RUN A" in " ".join(screen.split()), screen
        if edit:
            assert "40 ! RED=%110" in screen and "60 ! STA BORDER" in screen, screen

    # Full names, including BASIC keywords, share one scope with labels.
    assemble(["A=0", "AB=1", "ABC=$FF", "ABCD=256", "ABCDE=65535",
              "TEXT A,AB,ABC,ABCD-AB", "LDA ABCDE", "LDA ABCDE-AB,X"],
             "00 01 ff ff adffff bdfeff")
    assemble(["DEF=0", "IF=%1", "TEXT=3", "END=$7F", "STA=12", "AND=24",
              "TEXT DEF,IF,TEXT,END,STA,AND"], "00 01 03 7f 0c 18")
    assemble(["CHROUT=$FFD2", "BORDER=$D020", "INK=2", "GETIN=$FFE4", "STOP=$FFE1",
              "JSR CHROUT", "STA BORDER", "LDA #INK", "JSR GETIN", "JSR STOP"],
             "20d2ff 8d20d0 a902 20e4ff 20e1ff")
    assemble(["ST=$FF", "AA=$FE", "TEXT AA,ST", "END", "ORG $C002", "ST=4", "AA=3",
              "TEXT AA,ST"], "fe ff 03 04")
    assemble(["TO= $C004 ; GO", "ONE= 1 ", "BNE TO", "LDA #ONE", "EXIT:", "RTS"],
             "d002 a901 60")
    assemble(["ABC=$FF", "AB=42", "A=0", "CODE:", "LDA #AB", "TEXT DATAEND-CODE,ABC,A",
              "DATAEND:", "BNE CODE"], "a92a 05 ff 00 d0f9", org=0xc0fc)
    assemble(["LDA #NUM", "JSR CHROUT", "LDA Z,X", "NUM=65", "CHROUT=$FFD2", "Z=$FB"],
             "a941 20d2ff bdfb00")

    # An absolute indexed operand can cross a page; zero-page indexing wraps.
    assemble(["Z=$FB", "LDA Z", "LDA Z,X", "LDX Z,Y", "STA Z", "LDA Z,Y", "JMP Z"],
             "adfb00 bdfb00 befb00 8dfb00 b9fb00 4cfb00")
    assemble(["Z=$FB", "LDA Z-1,X", "JMP (Z)", "LDA $FB,X"], "bdfa00 6cfb00 b5fb")
    assemble(["Z=$FE", "STX $FE,Y", "STY $FE,X", "LDA #Z", "TEXT Z", "LDA (Z),Y",
              "LDA (Z,X)"], "96fe 94fe a9fe fe b1fe a1fe")
    assemble(["PTR=$FB", "F=$FF", "G=$100", "H=$FFFF", "LDA (PTR),Y", "LDA (PTR,X)",
              "JMP (G)", "JMP H", "LDX #F", "STA G,X"], "b1fb a1fb 6c0001 4cffff a2ff 9d0001")
    for addr, result in (("Z", 66), ("$FE", 42)):
        _, screen = run("10 !ORG $C000\n20 ! Z=$FE\n30 ! LDX #4\n"
                        f"40 ! LDA {addr},X\n50 ! RTS\n60 !END\n"
                        "70 POKE2,42:POKE258,66:SYS49152:PRINT PEEK(780)\nRUN\n",
                        extension=extension)
        assert f"RUN {result} READY." in " ".join(screen.split()), screen

    for line in ("X=", "X=$", "X=%", "X=-1", "X=0+1", "X=1-1", "X=1,2", "X=0:",
                 "X=ABC", "X=1A", "X=%2", "X =1", "X1=1"):
        assemble([line], error="SYNTAX ERROR IN 20")
    for lines in (["X=1", "X=2"], ["X=1", "X:"], ["X:", "X=2"], ["X:", "X:"],
                  ["Z=1", "LDA X"], ["Y=1", "TEXT YY"], ["ZZZ=1", "LDA #ZZ"],
                  ["Z=$FE", "STX Z,Y"], ["Z=$FE", "STY Z,X"]):
        assemble(lines, error="SYNTAX ERROR IN 21")
    assemble(["X=1", "END", "ORG $C002", "TEXT X"], error="SYNTAX ERROR IN 23")
    for line in ("X=65536", "X=$10000", "X=%10000000000000000"):
        assemble([line], error="ILLEGAL QUANTITY ERROR IN 20")
    for line in ("TEXT X", "LDA #X", "LDA (X),Y", "TEXT X-257"):
        assemble(["X=256", line], error="ILLEGAL QUANTITY ERROR IN 21")
    print(f"{extension}: constants, shared scope, forward references and zero page OK")


def check_jumps(extension):
    program = Path("examples/jumps.bas").read_text()
    # Insert bytes after the first RTS. The second procedure and end marker
    # must both move, including when the new addresses cross a page boundary.
    padding = "".join(f'{n} ! TEXT "' + "A"*64 + '"\n' for n in range(71, 76))
    for edit, added in (("", 0), ("75 ! NOP\n", 1), (padding, 320)):
        ram, screen = run(program + "RUN\n" + edit + "RUN\n"
                          "POKE 780,21:SYS B:PRINT PEEK(780)\n", extension=extension)
        address = 0xc00a + added
        table = b"\x4c" + address.to_bytes(2, "little") + b"\x4c" + (address+2).to_bytes(2, "little")
        assert ram[0xc000:0xc006] == table, screen
        text = " ".join(screen.split())
        assert f"RUN {address} {address+2} {6+added} 42 READY." in text, text
        assert "SYS B:PRINT PEEK(780) 42 READY." in text, text
    print(f"{extension}: jump table, SYS and edits across pages OK")


if __name__ == "__main__":
    for mode in sys.argv[1:] or ("native", "cart", "ram"):
        check_constants(mode)
        check_jumps(mode)
