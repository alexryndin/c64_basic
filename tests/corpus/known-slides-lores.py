"""davervw/slides-c64 (program MIT, sample slides all rights reserved): big text
printed by machine code that evaluates its arguments through FRMEVL.

`LORES DEMO`, the first entry of the menu, does `LOAD"lores.ml",8,1` and then
calls that machine code as `SYS 49161,"hello"` (big text).  The machine code does
not get its argument from BASIC: `sys_big_text_print: JSR frmevl` with
`frmevl = $ad9e`, the address of the expression evaluator in the stock BASIC ROM,
which reads the quoted string from the program text through TXTPTR.

Stop at the next SYS to compare the resulting screen and BASIC data.
"""
import sys

sys.path.insert(0, "tests")
import games
from slides import NAME


def start():
    yield games.Step("get", 180, text="LORES DEMO")
    yield games.Step("get", 220, "\r", "LORES DEMO")           # RETURN runs LORES DEMO
    # LORES DEMO has loaded lores.ml at $c000 and cleared the screen; the next
    # statement is SYS 49161,"hello".
    yield games.Step("csys", 35, at_line=True)
    yield games.Step("csys", 40, at_line=True)


TESTS = [(NAME, start)]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
