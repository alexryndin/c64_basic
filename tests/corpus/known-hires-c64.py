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
from pathlib import Path
import shutil
import sys

sys.path.insert(0, "tests")
import games  # noqa: E402
from games import Step  # noqa: E402
from monitor import Machine  # noqa: E402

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


# GET line in each of DEMO1 ... DEMO31. Some programs switch to the next
# one with LOAD, others put a LOAD and a RUN into the keyboard buffer.
LINES = (237, 140, 180, 106, 70, 70, 130, 1190, 192, 129, 70, 200, 1190, 130,
         130, 220, 100, 9999, 212, 92, 60, 7, 10, 220, 120, 1109, 300, 1060,
         1105, 75, 145)
OUT = Path("build/known/hires")


def demo_steps():
    # (program, BASIC line, extra GETs before sampling, key, VIC bank).
    yield 0, 160, 0, b"D", 0
    for number, line in enumerate(LINES, 1):
        if number == 2:  # Pause the animation and resume it.
            yield 2, 140, 0, b" ", 3
            yield 2, 210, 0, b" ", 3
        if number == 27:  # Five successive SHAPE operations wait on line 300.
            for _ in range(4):
                yield 27, line, 0, b"\r", 3
        if number == 31:  # Cycle through all four bitmaps, then return to LICENSE.
            for bank in (3, 2, 1, 0):
                yield 31, line, 0, b"", bank
        bank = {2: 2, 3: 2, 14: 0, 15: 0}.get(number, 3)
        extra = 0
        if number == 1:
            extra = 30
        elif number in (4, 5, 6, 8, 9, 10, 13, 16, 17, 19, 21, 25, 28, 29, 30):
            extra = 4
        yield number, line, extra, b"\r", bank
    yield 0, 160, 0, b"Q", 0


def demos(rom):
    dest = OUT / (rom or "stock")
    dest.mkdir(parents=True, exist_ok=True)
    disk = games.workspace / "hires.d64"
    shutil.copyfile(games.disk_image("apps-hires.d64"), disk)
    states = []
    listings = {}
    with Machine(rom, disk=disk, keybuf='load"loadhires",8\\nrun\\n',
                 limit=1400, log=dest / "monitor.log") as m:
        get = games.symbol(rom, "get")
        m.until(games.symbol(rom, "run"))
        start = m.cycles
        for i, (demo, line, extra, key, bank) in enumerate(demo_steps()):
            m.at_line(line, address=get)
            if extra:
                m.until(get, skip=extra - 1)
            assert m.line() == line, (rom, demo, line, m.line())
            m.cmd("bank io")
            io = m.dump(dest / f"io-{i}.bin")
            m.cmd("bank ram")
            ram = m.dump(dest / f"ram-{i}.bin")
            assert ram[0x304:0x30a] == bytes.fromhex("0dc8d1c728c9")
            bitmap = demo not in (0, 14, 15)
            mode = (3 - (io[0xdd00] & 3), io[0xd011] & 127, io[0xd016], io[0xd018])
            layout = (0x19, 0x79, 0x39, 0x79)[bank]
            expected = (bank, 0x3b, 0xc8, layout) if bitmap else (0, 0x1b, 0xc8, 0x15)
            assert mode == expected, (rom, demo, mode, expected)
            state = games.state(io, "apps-hires.d64")
            # LOAD from within BASIC can leave VARTAB unchanged. Stop at
            # the end link, excluding any tail left by the preceding demo.
            end = 0x801
            while ram[end:end+2] != b"\0\0":
                link = int.from_bytes(ram[end:end+2], "little")
                assert end < link <= 0x9ffe and ram[link-1] == 0, (demo, end, link)
                end = link
            program = ram[0x801:end+2]
            assert listings.setdefault(demo, program) == program, (rom, demo)
            state["seed"] = ram[0x8b:0x90]
            state["text pointer"] = ram[0x7a:0x7c]
            state["memory limit"] = ram[0x37:0x39]
            if demo:
                # The $DC00 screen lies under I/O; reading bank io would
                # compare CIA registers instead of the VIC's screen RAM.
                regions = [(0x8c00, 0xa000), (0xdc00, 0xe000)]
                if demo == 31:
                    regions += [(0x0400, 0x2000), (0x5c00, 0x6000)]
                for screen, base in regions:
                    state[f"screen ${screen:04X}"] = ram[screen:screen+1000]
                    state[f"bitmap ${base:04X}"] = ram[base:base+8000]
                if bitmap:
                    base = bank * 0x4000 + 0x2000
                    assert any(ram[base:base+8000]), (rom, demo, bank)
            else:
                assert "PRESS HIGHLIGHTED KEY IN MENU" in games.display(io)
            states.append(state)
            if key:
                m.keys(key)
        m.at_line(200, address=games.symbol(rom, "end"))
        assert len(states) == 43 and len(set(listings.values())) == 32
        assert not m.samples, m.samples
        return states, m.cycles - start


def compare_demos():
    stock, original = demos("")
    native, cycles = demos("native")
    for i, (a, b) in enumerate(zip(stock, native, strict=True)):
        for name in a:
            assert a[name] == b[name], (i, name, OUT)
    print(f"Hi-Res BASIC: {len(LINES)} demos, {len(stock)} stops, four VIC banks, "
          f"{original/games.PAL_HZ:.3f}s {cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


TESTS = [compare, compare_demos]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
