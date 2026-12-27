"""eldendo/c64_simple_commandline_calculator (MIT) on both PAL ROM pairs: a command-line
calculator whose INSTALL step copies the BASIC ROM into the RAM underneath it with
POKE A,PEEK A, patches VAL at the stock address $B7DA (JSR $BCF3 -> JSR $AD8A,
FRMNUM) and banks the RAM copy in with POKE 1,54. Check that the modified
interpreter can evaluate expressions on both machines.
"""
import sys; sys.path.insert(0, "tests"); import games
from games import Step

games.SOURCES["apps-extval.bas"] = (
    "eldendo/c64_simple_commandline_calculator/17ed1c89d518eaa632a0a481563dcf821bc3fe5d/extval.bas",
    "5e9a5eca77cb5304ed669e373a6604b3014f8348feb06e09a4770a470e85403b")


def extval():
    yield Step("poke", 10080, text="COPYING BASIC ROM TO UNDERLYING RAM", at_line=True)
    yield Step("poke", 10130, text="DONE MODIFYING BASIC IN RAM", at_line=True)
    yield Step("poke", 10180, text="SWITCHING TO RAM", at_line=True)
    yield Step("input", 210, "2*(3+4)/2-1\r", "EXTENDED VAL INSTALLED")
    yield Step("input", 210, "3+4*2\r", "CALC? 2*(3+4)/2-1 6")
    yield Step("input", 210, "10/4\r", "CALC? 3+4*2 11")
    yield Step("input", 210, "EXIT\r", "CALC? 10/4 2.5")
    yield Step("end", 220, text="CALC? EXIT BYE")


TESTS = [
    ("apps-extval.bas", extval, dict(limit=400)),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
