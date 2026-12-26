"""mad4j/c64-codeart (GPL-3.0): `codeart.bas`, random patterns with two characters.

Pure BASIC V2: the character generator is pointed at $3000 (`POKE 53272`), two
characters (screen codes 0 and 1) are defined from DATA, and an endless loop prints
`CHR$(64.5+RND(1))`, which is 64 or 65, all over the screen.  No input, no TI; the
sequence comes from `RND(1)` with the cold start seed, so every screen is the same.
"""
import sys

sys.path.insert(0, "tests")
import games

NAME = "arcade-codeart.bas"
games.SOURCES[NAME] = ("mad4j/c64-codeart/60a75ee49fe04a532fbb7919d13d7a91691f0f02/codeart.bas",
                       "08fe5ddafca5308000adb63a1bbb4226a8e8f09e76b76dc3e33fa5ba6fd83c92")

# The two characters defined at $3000 are program state; the rest of that 4 KB is
# VICE's power-on pattern (it follows the reset code) and is not compared.
state = games.state


def codeart_state(ram, name):
    regions = state(ram, name)
    if name == NAME:
        regions["characters"] = ram[0x3000:0x3010]
    return regions


games.state = codeart_state


def codeart():
    # One PRINT per character: stop after 1, 101, 501, 1001 and 2001 characters;
    # the text is the last printed row.
    yield games.Step("print", 210, text="", at_line=True)
    yield games.Step("print", 210, text="@A@AAAAA@A", skip=99)
    yield games.Step("print", 210, text="@A@AAA@AAA", skip=399)
    yield games.Step("print", 210, text="AA@AAAA@AA@A@@A@A@A@", skip=499)
    yield games.Step("print", 210, text="AA@A@AAA@AAA@@@@@AAAAAA@AA@@@@@AAAAAAA@A", skip=999)


TESTS = [
    (NAME, codeart),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
