"""davervw/hires-c64 (MIT): Hi-Res BASIC Extensions.  LOADHIRES is a four-line BASIC
stub with 5 KB of machine code appended; `sys peek(43)+256*peek(44)+98` moves it to
$C000-$D42B, hooks the BASIC vectors at $0304-$0309 (crunch, list, execute) and adds
the tokens HIRES, COLOR, PLOT, RECT, PATTERN, SHAPE.  It calls about fifteen internal
addresses of the stock BASIC ROM ($AEF7-$AEFF, $B79B, $B7EB, $B7F7, $AD8A, $AD9E,
$AB47, $A57C).  LOAD"SPLASH",8 then chains to LICENSE, whose menu (GET at line 160)
offers H, D, R, Q; Q returns to direct mode.
The commands end through END and the hooked error vector. The extension
keeps its bitmap only if the vector receives A = $81. Check the VIC-II
mode and the bitmap under KERNAL after HIRES and PLOT.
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
    # VICE's I/O bank exposes the VIC-II and RAM underneath the KERNAL.
    yield Step("end", 200, "HIRES 1 CLR\rA=PEEK(53272)\r", commands=("bank io",))
    yield Step("let", 65480, "PLOT 1,10,10\rB=PEEK(53272)\r", "READY. HIRES 1 CLR")
    yield Step("let", 65480, "HIRES 0\rPRINT \"BACK\"\r", "READY. PLOT 1,10,10",
               commands=("bank cpu",))
    yield Step("print", 65480, text='READY. HIRES 0 READY. PRINT "BACK"')
    yield Step("print", 65480, text='PRINT "BACK" BACK')


def compare():
    snapshots = games.compare("apps-hires.d64", hires, boot='load"loadhires",8\\nrun\\n')
    bitmap = bytearray(8000)
    # (10, 10): second character row, second column, scanline 2, bit 5.
    bitmap[320 + 8 + 2] = 0x20
    for name, dumps in zip(("stock", "native"), snapshots):
        cleared, plotted, text = dumps[5:8]
        assert cleared[0xe000:0xff40] == bytes(8000), name
        assert plotted[0xe000:0xff40] == bitmap, name
        assert all(ram[0xd011] & 0x20 and ram[0xd018] == 0x79 for ram in (cleared, plotted)), name
        assert not text[0xd011] & 0x20, name


TESTS = [compare]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
