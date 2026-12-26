"""davervw/slides-c64 (program MIT, sample slides all rights reserved): `build/slides.d64`.

The first file on the disk is `A MENU`, a BASIC V2 program that reads the KERNAL
revision byte $ff80, calls SCREEN through the jump table (SYS 65517), prints the
other programs from DATA strings in a `DIM`ed string array and lets the cursor
keys, SPACE and RETURN choose one (the chosen line is reprinted in reverse video
with cursor codes and `LEFT$`).  RETURN makes the menu print LOAD"name",8 and RUN
into the keyboard buffer and end, so the C64 loads and runs the chosen program by
itself.  The programs that use `lores.ml` (`LORES DEMO`, `PRESENTATION0`, `BIG
EDITOR`, `TWO TITLES`) fail on the native ROM pair: the machine code calls FRMEVL
at its stock address $ad9e to evaluate its parameters, see slides-lores.py.
`DISPLAY FILE` is pure BASIC: INPUT, `OPEN 1,8,3,name+",r,s"`, `GET#1`, `ST`, `ASC`,
`POS(0)`, `PRINT SPC()`.
"""
import sys

sys.path.insert(0, "tests")
import games

NAME = "arcade-slides.d64"
games.SOURCES[NAME] = ("davervw/slides-c64/3e52e48ee7598c8bf16a4f61ebb0465dffd63112/build/slides.d64",
                       "8df2c8ecf06423daf587e89486a4222e6f8981e821d181253ffd0abc68dcad3d")


def menu(keys):
    """First stop in the flush loop of the menu, then one stop per menu key: the
    keys (PETSCII cursor codes, RETURN) are typed into the keyboard queue."""
    yield games.Step("get", 180, text="LORES DEMO")
    for codes in keys:
        yield games.Step("get", 220, text="PRESENTATION0",
                         commands=("> 0277 " + codes, f"> 00c6 {len(codes.split()):02x}"))


def slides_menu():
    # Down, down twice, up, home ($13), space (five down), right ($1d), left ($9d).
    return menu(["11", "11 11", "91", "13", "20", "1d", "9d"])


def slides_display():
    # Four cursor-downs and RETURN run DISPLAY FILE (index 4).
    steps = menu(["11 11 11 11 0d"])
    for step in steps:
        yield step
    # The program asks for a file; LICENSE is a sequential file on the disk.
    yield games.Step("input", 140, "LICENSE\r", "FILENAME")
    # It is printed char by char (105 emulated seconds with the real drive) until
    # end of file: `IF (ST AND 64) = 64 THEN END`.
    yield games.Step("endcon", 170, text="THE SOFTWARE IS PROVIDED")


TESTS = [
    (NAME, slides_menu),
    (NAME, slides_display),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)


# Differences between the ROM pairs that this file does not test;
# each has a reproducer next to it that exits with 1 while it exists.
KNOWN = [
    "LORES DEMO and the slide show: loires.ml evaluates the argument of SYS 49161 with "
    "JSR $AD9E, the stock FRMEVL. On native that address is the tail of FRMNUM, so the "
    "program stops with ?TYPE MISMATCH ERROR IN 35 "
    "(python3 tests/corpus/known-slides-lores.py).",
]
