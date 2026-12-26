"""davervw/slides-c64 (program MIT, sample slides all rights reserved): reduced
reproduction of a stock/native difference.

`LORES DEMO`, the first entry of the menu, does `LOAD"lores.ml",8,1` and then
calls that machine code as `SYS 49161,"hello"` (big text).  The machine code does
not get its argument from BASIC: `sys_big_text_print: JSR frmevl` with
`frmevl = $ad9e`, the address of the expression evaluator in the stock BASIC ROM,
which reads the quoted string from the program text through TXTPTR.

On the native ROM pair $ad9e is the tail of `frmnum`: `LDX #$16` (TYPE MISMATCH)
`JMP $ad39`.  So the first `SYS` of the demo ends in `?TYPE MISMATCH  ERROR IN 35`
instead of drawing.  The same code serves `PRESENTATION0`, `BIG EDITOR` and `TWO
TITLES`.  The load of `lores.ml` itself, the clear screen and the colours before the
SYS are identical on both machines.

Usage: python3 slides-lores.py   (exit status 1 when the ROM pairs differ)
Dumps are written to build/known/slides-lores/.

The first file on the disk is `A MENU`, a BASIC V2 program that reads the KERNAL
revision byte $ff80, calls SCREEN through the jump table (SYS 65517), prints the
other programs from DATA strings in a `DIM`ed string array and lets the cursor
keys, SPACE and RETURN choose one (the chosen line is reprinted in reverse video
with cursor codes and `LEFT$`).  RETURN makes the menu print LOAD"name",8 and RUN
into the keyboard buffer and end, so the C64 loads and runs the chosen program by
itself.  The programs that use `lores.ml` (`LORES DEMO`, `PRESENTATION0`, `BIG
EDITOR`, `TWO TITLES`) fail on the native ROM pair: the machine code calls FRMEVL
at its stock address $ad9e to evaluate its parameters, see slides-lores.py.
`DISPLAY FILE` is pure BASIC: INPUT, `OPEN 1,8,3,name+",r,s"`, `GET#1`, `ST`, `ASC`,
`POS(0)`, `PRINT SPC()`.
"""
import sys
from pathlib import Path

sys.path.insert(0, "tests")
import games

NAME = "arcade-slides.d64"
games.SOURCES[NAME] = ("davervw/slides-c64/3e52e48ee7598c8bf16a4f61ebb0465dffd63112/build/slides.d64",
                       "8df2c8ecf06423daf587e89486a4222e6f8981e821d181253ffd0abc68dcad3d")




def start():
    yield games.Step("get", 180, text="LORES DEMO")
    yield games.Step("get", 220, "\r", "LORES DEMO")           # RETURN runs LORES DEMO
    # LORES DEMO has loaded lores.ml at $c000 and cleared the screen; the next
    # statement is SYS 49161,"hello".
    yield games.Step("csys", 35, at_line=True)


def custom():
    image = games.disk_image(NAME)
    common = list(start())
    _, expected, _ = games.replay("", image, common)
    _, actual, _ = games.replay("native", image, common)
    out = Path("build/known/slides-lores")
    out.mkdir(parents=True, exist_ok=True)
    differs = 0
    for number, (step, ref, test) in enumerate(zip(common, expected, actual)):
        (out / f"stock-{number}.bin").write_bytes(ref)
        (out / f"native-{number}.bin").write_bytes(test)
        left, right = games.state(ref, NAME), games.state(test, NAME)
        bad = [region for region in left if left[region] != right[region]]
        differs += bool(bad)
        print(f"stop {number}: {step.routine} line {step.line}: " + ("same" if not bad else "DIFFERS in " + ", ".join(bad)))
    # From here the two machines part ways: stock draws, native reports an error.
    _, stock, _ = games.replay("", image, list(start()) + [games.Step("csys", 40, at_line=True)])
    (out / "stock-3-after-sys.bin").write_bytes(stock[-1])
    print("stock after SYS 49161,\"hello\": screen codes other than space:",
          sorted({byte for byte in stock[-1][0x400:0x7E8] if byte & 0x7F != 0x20}),
          sum(byte & 0x7F != 0x20 for byte in stock[-1][0x400:0x7E8]), "cells")
    _, native, _ = games.replay("native", image, list(start()) + [games.Step("readyx", 35)])
    (out / "native-3-after-sys.bin").write_bytes(native[-1])
    print("native after SYS 49161,\"hello\":", " ".join(games.display(native[-1]).split()))
    raise SystemExit(1 if differs or "TYPE MISMATCH" in games.display(native[-1]) else 0)
TESTS = [custom]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
