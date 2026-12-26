"""Skyscrape64 (croys/Skyscrape64, MIT): BASIC V2 platformer, development snapshot SS9.

The title screen copies the character ROM to $3000 with an 18-byte routine at $C000
(entered with the KERNAL and I/O banked out, no ROM call), then redefines seven
characters.  The game loop is pure BASIC: one GET per step, Z/X walk, M jump, N wait,
a lift drawn every second step.  No RND, no TI.  SS9 is unfinished: hitting a girder
executes STOP.  The deterministic path is the title, the start, walking in both
directions, waiting, and the crash; see skyscrape-colour.py for the jump routine,
which stores a timing dependent PEEK of colour RAM in a variable.
"""
import sys

sys.path.insert(0, "tests")
import games

NAME = "arcade-skyscrape.prg"
games.SOURCES[NAME] = ("croys/Skyscrape64/ef6d27cae427089bffed0184d969dcd9e6dbe641/SS9",
                       "3616c82c8f68417e04f97664e371a7a98abe606a037bd07015196c098659d4c8")

# The program moves the top of BASIC to $3000 (MEMSIZ and FRETOP) for its character
# set.  games.state() compares everything from FRETOP to $A000 as "strings", which here
# is mostly VICE's power-on RAM pattern (it differs between the ROM pairs because the
# weak-SRAM emulation follows the reset code).  Compare the real string heap (FRETOP
# up to MEMSIZ), the character set at $3000-$3FFF that the program fills, and the
# poked copy routine at $C000.  Everything else is as in games.state().
state = games.state


def skyscrape_state(ram, name):
    regions = state(ram, name)
    if name == NAME:
        heap, top = int.from_bytes(ram[51:53], "little"), int.from_bytes(ram[55:57], "little")
        regions["strings"] = ram[heap:top]
        regions["charset"] = ram[0x3000:0x4000]
        regions["copy routine"] = ram[0xC000:0xC012]
    return regions


games.state = skyscrape_state


def skyscrape():
    # Builder column when the GET is reached; it starts at row 20, column 0, facing
    # left (D=-1).  Level rows 4..21 are printed at a column offset of 4; the text is
    # the screen row with the builder (M or Z), whitespace collapsed.
    yield games.Step("get", 370, " ", "PRESS A KEY")
    yield games.Step("get", 1170, "X", "SCORE 00000")          # column 0: walk right
    yield games.Step("get", 1170, text="M")                   # column 1
    yield games.Step("get", 1170, "Z", "M [")                  # column 2: turn, back to 1
    yield games.Step("get", 1170, "N", "Z")                   # column 1: wait
    yield games.Step("get", 1170, text="Z")                   # column 0 (clamped)
    yield games.Step("get", 1170, "X", "Z")                   # turn again, column 1
    yield games.Step("get", 1170, text="M", skip=2)           # columns 2, 3
    yield games.Step("get", 1170, text="M[")                  # column 4, before the block
    # The next step walks into the block at column 5: STOP, "BREAK IN 1225".
    yield games.Step("readyx", 1225, text="BREAK IN 1225")


TESTS = [
    (NAME, skyscrape),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)


# Differences between the ROM pairs that this file does not test;
# each has a reproducer next to it that exits with 1 while it exists.
KNOWN = [
    "jumps: the program keeps PEEKs of colour RAM, whose upper nibble is open bus; "
    "the values differ with the animation phase while the screen stays the same "
    "(python3 tests/corpus/known-skyscrape-colour.py).",
]
