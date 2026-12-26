"""The8BitTheory/dungeonrender (MIT): no C64 program, only a C128 BASIC 7 one.

`basic3and7/dungeon128.d64` holds `DUNGEON128` (tokenized for BASIC 7, load address
$1c01: PRINT CHR$(27) ESC codes for the 80-column VDC, DRAW, 640-pixel coordinates);
the other sources are for the X16 and the MEGA65.  On a C64 the token stream is not
BASIC V2.  On a C64 (plain LOAD moves it to $0801) the first lines run with V2
semantics, a stray C128 token prints "5", and line 35, which in BASIC 7 is a DRAW
command, gives `?SYNTAX ERROR IN 35`.  The scenario compares that state: a small
check that an unknown token stream is handled like the stock ROM does, not a test
of the dungeon renderer, which would need a C128.
"""
import sys

sys.path.insert(0, "tests")
import games

NAME = "arcade-dungeon128.d64"
games.SOURCES[NAME] = ("The8BitTheory/dungeonrender/196e6565304b66f53acb3d2f8c227f5cd4c334d8/basic3and7/dungeon128.d64",
                       "c7a8184ed1b5d42fa06ae7bef282611bed0ddd0a1f01e741151e92a2829d28f1")


def dungeon128():
    yield games.Step("readyx", 35, text="?SYNTAX ERROR IN 35")


TESTS = [
    (NAME, dungeon128),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
