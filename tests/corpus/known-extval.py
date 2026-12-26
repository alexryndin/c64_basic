"""eldendo/c64_simple_commandline_calculator (MIT) on both PAL ROM pairs: a command-line
calculator whose INSTALL step copies the BASIC ROM into the RAM underneath it with
POKE A,PEEK A, patches VAL at the stock address $B7DA (JSR $BCF3 -> JSR $AD8A, bare
FRMEVL) and banks the RAM copy in with POKE 1,54.  The patch is bound to the stock
ROM layout; the native ROM needs about three minutes to get there, too.
EXPECTED TO FAIL on the native ROM pair (stock passes): the program is bound to stock
ROM addresses.  Evidence is written to build/known/extval/.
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
    # On stock ROMs the interpreter now runs from the patched RAM copy and VAL
    # accepts expressions; on native ROMs the patched bytes belong to the tail of
    # VAL (restore TXTPTR), so the interpreter derails right after POKE 1,54 and
    # the INPUT statement is never reached (see build/known/extval).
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
