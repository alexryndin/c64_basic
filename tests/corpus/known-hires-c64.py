"""davervw/hires-c64 (MIT): Hi-Res BASIC Extensions.  LOADHIRES is a four-line BASIC
stub with 5 KB of machine code appended; `sys peek(43)+256*peek(44)+98` moves it to
$C000-$D42B, hooks the BASIC vectors at $0304-$0309 (crunch, list, execute) and adds
the tokens HIRES, COLOR, PLOT, RECT, PATTERN, SHAPE.  It calls about fifteen internal
addresses of the stock BASIC ROM ($AEF7-$AEFF, $B79B, $B7EB, $B7F7, $AD8A, $AD9E,
$AB47, $A57C).  LOAD"SPLASH",8 then chains to LICENSE, whose menu (GET at line 160)
offers H, D, R, Q; Q resets the machine.
EXPECTED TO FAIL on the native ROM pair (stock passes): the program is bound to stock
ROM addresses.  Evidence is written to build/known/hires-c64/.
"""
import sys; sys.path.insert(0, "tests"); import games
from games import Step

games.SOURCES["apps-hires.d64"] = (
    "davervw/hires-c64/18e49039e24bb0c5bf1bfc35ee3b90261921e66b/build/hires.d64",
    "10e43220aa792a71f7e1d5bd0505069713356ff26ea032e402fdfb50b2e188fb")


def hires():
    yield Step("csys", 30, text="HIRES BY DAVE VAN WAGNER 2019")
    yield Step("cload", 40, text="DAVEVW.COM")           # vectors $0304-$0309 now point to $C80D/$C7D1/$C928
    yield Step("get", 160, "R\r", "PRESS HIGHLIGHTED KEY IN MENU", at_line=True)
    yield Step("get", 160, "Q\r", "PRESS HIGHLIGHTED KEY IN MENU", at_line=True)
    # Q clears the screen and ENDs; the extension stays installed in direct mode.
    # Every command is the last one of its keys; the stop is the entry of the next
    # LET (or PRINT) statement, where the previous command's result is visible.
    yield Step("end", 200, "HIRES 1 CLR\rA=PEEK(53272)\r", text="")
    yield Step("let", 65480, "PLOT 1,10,10\rB=PEEK(53272)\r", "READY. HIRES 1 CLR")
    yield Step("let", 65480, "HIRES 0\rPRINT \"BACK\"\r", "READY. PLOT 1,10,10")
    yield Step("print", 65480, text='READY. HIRES 0 READY. PRINT "BACK"')
    yield Step("print", 65480, text='PRINT "BACK" BACK')


TESTS = [
    ("apps-hires.d64", hires, dict(boot='load"loadhires",8\\nrun\\n')),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
