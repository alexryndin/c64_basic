"""Llamato/c64-demos (AGPL-3.0): the two complete BASIC V2 programs of the repository.

The demos themselves are 6510 assembly; `conway/conway.bas` and
`charsets/diskerror.bas` are plain BASIC (the other `.bas` files are four to ten
line fragments that call KERNAL internals and were not run).

conway.bas runs Conway's game of life on whatever is on the text screen when RUN
is typed, i.e. on the boot messages: 1000 cells, eight PEEKs each, `AND`, colour
RAM pokes, an endless FOR / GOTO loop.  No RND, no TI, no input.
diskerror.bas reads the command channel of the drive: OPEN 15,8,15, INPUT# of the
status, PRINT, CLOSE 15.
"""
import sys

sys.path.insert(0, "tests")
import games

CONWAY = "arcade-conway.bas"
games.SOURCES[CONWAY] = ("Llamato/c64-demos/347237e3a338f9c1e59802cf82a6baedba0428ab/conway/conway.bas",
                         "ffc2d8d924878f44167c750f5ad70413f9f88e24291a1ba1b5ef387c67e28d17")
DISKERROR = "arcade-diskerror.bas"
games.SOURCES[DISKERROR] = ("Llamato/c64-demos/347237e3a338f9c1e59802cf82a6baedba0428ab/charsets/diskerror.bas",
                            "7a58e5c6387022c2bbdd233bbcc478aab74202b135852f8565b85bb4f50506d6")


def conway():
    # A cell costs 0.19 emulated seconds on stock, a generation 190.  Each cell runs
    # the ten IF statements of lines 40-130, so counting IF entries counts cells:
    # the stops are the start, cells 50, 250 and 950 of the first generation, and
    # its end.  (The label `next` is not used: in build/native/rom.lbl the first
    # `.next` is $bda3, not the statement entry $ad27.)
    yield games.Step("for", 20, text="COMMODORE 64 BASIC V2")
    yield games.Step("if", 40, text="COMMODORE 64 BASIC V2", at_line=True)
    yield games.Step("if", 40, text="SEARCHING FOR *", skip=499)
    yield games.Step("if", 40, text="AMSSYSTSM", skip=1999)
    yield games.Step("if", 40, text="RSS S SSS SS", skip=6999)
    yield games.Step("goto", 160, text="S")


def diskerror():
    yield games.Step("readyx", 40, text="OK")


TESTS = [
    (CONWAY, conway, dict(limit=260)),
    (DISKERROR, diskerror),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
