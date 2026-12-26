"""MineCave (chaozznl/MineCave, GPL-3.0): interpreted source `MineCave.bas`.

The `minecave.prg` shipped in the repository is compiled with the BASIC-BOSS
compiler (one BASIC line, `SYS 2085`, machine code that calls BASIC ROM entry points
at their stock addresses); it does not run on the native ROM pair, see
`known-minecave-compiled.py`.  This is the source as interpreted BASIC V2: 500 lines, integer
variables, `SYS 65520` (KERNAL PLOT) for the status bar, SID pokes for sound, GET of
W A S D (or joystick 1).

The text starts with a `#RetroDevStudio.MetaData` line that `petcat` merges into
line 10, so the boot command replaces line 10 (a REM) by typing `10 rem` before RUN.

Determinism ends early: `X=RND(-TI)` seeds the mine from the jiffy clock (the
scenario pins the argument like the harness does for RND(0)) and the first delay
routine of the main loop stores TI in T0 and T (`3480 T0=TI:FOR T=T0+T*60 TO T:T=TI`),
so nothing after the first turn of the loop can be compared.  Drawing the mine takes
45 emulated seconds on stock; the last stop is at 47.
"""
import sys

sys.path.insert(0, "tests")
import games

NAME = "arcade-minecave.bas"
games.SOURCES[NAME] = ("chaozznl/MineCave/db69ee90b20195e13fa3c39d11f0d1dff2c88214/MineCave.bas",
                       "d9a5c880428ba2b4f23a531b7d97c396fbe38df0972f8d10a92ae73d8e332edb")

BOOT = 'load"*",8\\n10 rem\\nrun\\n'


def minecave():
    # Intro screen (its title has scrolled off by the time the GET is reached), any
    # key; difficulty menu, 1 = easy (eight seconds of oxygen).
    yield games.Step("get", 3900, " ", "MOVE WITH WASD OR JOYSTICK1")
    yield games.Step("get", 4010, "1", "CHOOSE THE DIFFICULTY LEVEL")
    # The shop is drawn and the twenty rows of rock follow at two seconds per row,
    # each cell testing RND(1) (the cold start seed) for the obsidian texture.
    yield games.Step("if", 1170, text="SHOP", at_line=True)
    yield games.Step("if", 1170, text="SHOP", at_line=True)
    # Line 1350 is X=RND(-TI): at the call everything compared is still
    # deterministic.  Give both machines -1234 as the argument (the stop is the RND
    # entry, after -TI was evaluated into the FAC) so that the next stop is
    # deterministic as well.
    yield games.Step("rnd", 1350, text="SHOP", at_line=True, commands=("> 0061 8a 34 80 00 00 ff",))
    # First turn of the main loop: red diamond placed, health, status and oxygen
    # bars printed.  The next statements store TI in T0 and T (line 1600 -> 3480),
    # so this is the last comparable state.
    yield games.Step("if", 1510, text="SHOP", at_line=True)


TESTS = [
    (NAME, minecave, dict(boot=BOOT)),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)


# Differences between the ROM pairs that this file does not test;
# each has a reproducer next to it that exits with 1 while it exists.
KNOWN = [
    "minecave.prg as shipped is compiled with BASIC-BOSS and its runtime calls entry "
    "points of the BASIC ROM at their stock addresses: on native the intro is printed "
    "wrongly and the processor jams after the difficulty menu "
    "(python3 tests/corpus/known-minecave-compiled.py).",
]
