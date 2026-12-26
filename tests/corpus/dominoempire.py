"""Domino Empire (Justin Baldock, Unlicense): a CBM prg Studio design skeleton
of the board game Kingdomino. It is not a game yet: `gosub xxxx`, `gosub :` and
bare notes-as-code lines. Line 60002 (`po(4) = player order array, cell 1-4 ...`)
is a syntax error as soon as the program starts, on every ROM pair.

The short replay pins that behaviour: GOSUB in line 100, the syntax error in
60002 and the return to the direct mode.
"""
import sys
sys.path.insert(0, "tests")
import games

games.SOURCES["board-domino.bas"] = (
    "JustinBaldock/C64-domino-empire/9ac6df3a665e712571ab52b32f21d915115d9288/cbm-prg-studio/domino-empire.bas",
    "73b61cab5e45f33b6f65a632c4a1f764de09d9fac7e9daaa075bf8b4e30eb938")


def dominoempire():
    yield games.Step("gosub", 100, text='LOAD"*",8 SEARCHING FOR * LOADING READY. RUN')
    yield games.Step("error", 60002, text="READY. RUN")
    yield games.Step("inlin", 60002, text="?SYNTAX ERROR IN 60002 READY.")


TESTS = [
    ("board-domino.bas", dominoempire),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
