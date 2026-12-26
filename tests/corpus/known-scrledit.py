"""davervw/scrledit (Unlicense): the Scrolling BASIC Editor (COMPUTE!'s Gazette 1/88).
The repository holds only the Fast Assembler source; the assembled program is on
davervw/hires-c64's disk as "scrledit": a three-line BASIC stub whose SYS 2130 moves
TXTTAB to $0D00, prints a credit through the stock routine at $AB1E (.strout) and hooks the
BASIC/KERNAL vectors KEYLOG ($028F), IRQ ($0314), NMI ($0318) and IMAIN ($0302).
Here only the installation and the IMAIN hook are driven; the F1/F3/F5/F7 keys
are read from the keyboard matrix by the IRQ hook and cannot be injected.
EXPECTED TO FAIL on the native ROM pair (stock passes): the program is bound to stock
ROM addresses.  Evidence is written to build/known/scrledit/.
"""
import sys; sys.path.insert(0, "tests"); import games
from games import Step

games.SOURCES["apps-hires.d64"] = (
    "davervw/hires-c64/18e49039e24bb0c5bf1bfc35ee3b90261921e66b/build/hires.d64",
    "10e43220aa792a71f7e1d5bd0505069713356ff26ea032e402fdfb50b2e188fb")

LINES = "".join(f"{n} PRINT {n}\r" for n in range(10, 400, 10))     # 39 lines


def scrledit():
    yield Step("csys", 30, text="READY. RUN")
    yield Step("readyx", 30, LINES + "LIST\r", "*SCROLLEDIT* COPYRIGHT 1988 COMPUTE!")
    yield Step("list", 65310, "400 PRINT 400\r410 PRINT 410\rLIST\r", "390 PRINT 390")
    yield Step("list", 65310, "NEW\r", "410 PRINT 410 LIST")
    yield Step("readyx", 65310, "PRINT PEEK(43)\r", "410 PRINT 410")
    yield Step("print", 65310, "A=PEEK(44)\r", "READY. PRINT PEEK(43)")
    yield Step("let", 65310, "?A\r", "PRINT PEEK(43) 1 READY. A=PEEK(44)")
    yield Step("print", 65310, text="A=PEEK(44) READY. ?A")


TESTS = [
    ("apps-hires.d64", scrledit, dict(boot='load"scrledit",8\\nrun\\n')),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
