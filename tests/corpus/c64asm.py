"""jyoberle/c64asm (MIT) on both PAL ROM pairs: a two-pass 6502 assembler written in
BASIC V2 that stores its source in the BASIC editor.  The documented bootstrap moves
TXTTAB to $1001 with POKE 44,16 and SYS 42291 (stock $A533, LNKPRG),
loads the assembler above the source with LOAD ...,8 and RUNs it; the
object at $C000 prints HELLO WORLD."""
import subprocess
import sys; sys.path.insert(0, "tests"); import games
from games import Step

NAME = "apps-c64asm.d64"
games.SOURCES["apps-asmex.bas"] = (
    "jyoberle/c64asm/5ea08d35479c0e9a87fb277fca01cd165b80e913/asmex.asm",
    "1bb93d50138ccdb57a2a619a3bf95c8e2093a1a8be3225f57b11f10b65d581f4")
games.SOURCES["apps-c64asm.bas"] = (
    "jyoberle/c64asm/5ea08d35479c0e9a87fb277fca01cd165b80e913/c64asm.bas",
    "b3c8e086086d296dcbdd8d798fcdf4b072a3464137e1ef32efd29db6b5984dd9")

# petcat recognises shifted abbreviations like goS and leF only in mixed case.
games.CONVERTERS["apps-c64asm.bas"] = bytes
_disk_image = games.disk_image


def c64asm_disk(name):
    """One disk with the example source (a BASIC text at $0801) and the assembler."""
    if name != NAME:
        return _disk_image(name)
    disk = games.workspace / NAME
    subprocess.run(["c1541", "-format", "apps,64", "d64", disk,
                    "-write", games.program("apps-asmex.bas"), "asmex",
                    "-write", games.program("apps-c64asm.bas"), "c64asm"],
                   check=True, stdout=subprocess.DEVNULL)
    return disk


games.disk_image = c64asm_disk

BOOT = 'run\\nload"asmex",8\\n'   # the harness starts at a RUN: the empty machine's
DIRECT = 65280   # CURLIN ($FF00) in direct mode
AFTER = 65458    # CURLIN ($FFB2) in direct mode after the assembler ran


def c64asm():
    yield Step("cload", DIRECT, "POKE44,16:SYS42291:POKE46,PEEK(35):POKE45,PEEK(781)+2:CLR:NEW\r",
               'LOAD"ASMEX",8')
    # No stop between POKE 44,16 and the end of that line: with TXTTAB moved and
    # VARTAB still at the old end of text the pointers are inconsistent, which
    # games.state() rejects.  The dumps below show that both machines leave the
    # same state behind: TXTTAB $1001, three link bytes 00 00 00, VARTAB $1003,
    # MEMSIZ $A000. PEEK(781) reads the saved X register.
    yield Step("poke", DIRECT, 'LOAD"C64ASM",8\r',
               text="POKE44,16:SYS42291:POKE46,PEEK(35):POKE45,PEEK(781)+2:CLR:NEW")
    yield Step("cload", DIRECT, "RUN\r", 'LOAD"C64ASM",8')
    yield Step("run", DIRECT, text="SEARCHING FOR C64ASM LOADING READY. RUN")
    # The assembler's four passes over the source at $0801.
    yield Step("newstt", 220, text="READY. RUN", at_line=True)    # labels ...
    yield Step("newstt", 300, text="READY. RUN", at_line=True)    # ... "*=$c000" ...
    yield Step("newstt", 460, text="READY. RUN", at_line=True)    # ... code ...
    yield Step("newstt", 680, "SYS49152\r", text="READY. RUN", at_line=True)   # ... done
    # The object at $C000 is not inside any region games.state() compares, so its
    # bytes are read into variables.  Every command fits the ten-key queue: no
    # chunking, each statement runs completely after its stop.
    yield Step("csys", AFTER, "P=49152\r", "END OF ASSEMBLY PHASE READY. SYS49152")
    yield Step("let", AFTER, "Q=PEEK(P)\r", "HELLO WORLD READY. P=49152")
    yield Step("let", AFTER, "S=P+1\r", "READY. Q=PEEK(P)")
    yield Step("let", AFTER, "R=PEEK(S)\r", "READY. S=P+1")
    yield Step("let", AFTER, "?P,Q,R\r", "READY. R=PEEK(S)")
    yield Step("print", AFTER, "END\r", "READY. ?P,Q,R")
    yield Step("end", AFTER, text="49152 32 4 READY. END")


TESTS = [
    (NAME, c64asm, dict(boot=BOOT)),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
