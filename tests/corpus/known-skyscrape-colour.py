"""Skyscrape64 (croys/Skyscrape64, MIT), reduced reproduction of a stock/native difference.

The jump routine of SS9 (line 3000) saves the cell under the builder before it draws
the jump figure and restores it afterwards:

    3003 OF=40*Y+4+X:OG=32:OC=0
    3020 OF=40*Y+4+X:OG=PEEK(1024+OF):OC=PEEK(55296+OF)
    3015 POKE 1024+OF,OG:POKE 55296+OF,OC

Colour RAM is a 4-bit wide SRAM: bits 7..4 of a CPU read are the open-bus value left
by the last VIC-II fetch.  VICE emulates that, so OC (the byte of colour RAM read at
that instant) contains a timing dependent upper nibble.  Stock and native reach the
PEEK at different cycles, and after the first or second jump (depending on the exact
timing of the run) the two machines can store different values: e.g. $f2 (bytes
88 72 00 00 00) and $02. Both still draw the same colour.

Usage: python3 tests/corpus/known-skyscrape-colour.py   (exit status 1 when the ROM pairs differ)
With --check, allow only a difference in the high nibble of the byte stored in OC.
Dumps are written to build/known/skyscrape-colour/.
"""
import sys
from pathlib import Path

sys.path.insert(0, "tests")
import games

NAME = "arcade-skyscrape.prg"
games.SOURCES[NAME] = ("croys/Skyscrape64/ef6d27cae427089bffed0184d969dcd9e6dbe641/SS9",
                       "3616c82c8f68417e04f97664e371a7a98abe606a037bd07015196c098659d4c8")


# The program moves the top of BASIC to $3000 (MEMSIZ and FRETOP) for its character
# set.  games.state() compares everything from FRETOP to $A000 as "strings", which here
# is mostly VICE's power-on RAM pattern (it differs between the ROM pairs because the
# weak-SRAM emulation follows the reset code).  Compare the real string heap (FRETOP
# up to MEMSIZ), the character set at $3000-$3FFF that the program fills, and the
# poked copy routine at $C000.  Everything else is as in games.state().
state = games.state


def skyscrape_state(ram, name):
    regions = state(ram, name)
    if name == NAME:
        heap, top = int.from_bytes(ram[51:53], "little"), int.from_bytes(ram[55:57], "little")
        regions["strings"] = ram[heap:top]
        regions["charset"] = ram[0x3000:0x4000]
        regions["copy routine"] = ram[0xC000:0xC012]
    return regions


games.state = skyscrape_state


def packed(value):
    bits = value.bit_length()
    if not bits:
        return bytes(5)
    return bytes([128 + bits]) + ((value << (32 - bits)) & 0x7fffffff).to_bytes(4, "big")


COLOUR = {packed(value): value & 15 for value in range(256)}


def climb():
    yield games.Step("get", 370, " ", "PRESS A KEY")
    yield games.Step("get", 1170, "X", "SCORE 00000")
    yield games.Step("get", 1170, "M")               # first jump at column 1
    yield games.Step("get", 1170, "M", skip=5)       # second jump at column 11
    yield games.Step("get", 1170)                    # landed at column 16
    yield games.Step("get", 1170)
    yield games.Step("get", 1170)


def custom():
    image = games.disk_image(NAME)
    steps = list(climb())
    _, expected, _ = games.replay("", image, steps)
    _, actual, _ = games.replay("native", image, steps)
    out = Path("build/known/skyscrape-colour")
    out.mkdir(parents=True, exist_ok=True)
    differs = 0
    for number, (step, ref, test) in enumerate(zip(steps, expected, actual, strict=True)):
        (out / f"stock-{number}.bin").write_bytes(ref)
        (out / f"native-{number}.bin").write_bytes(test)
        left, right = games.state(ref, NAME), games.state(test, NAME)
        bad = [region for region in left if left[region] != right[region]]
        print(f"stop {number}: {step.routine} line {step.line}: " + ("same" if not bad else "DIFFERS in " + ", ".join(bad)))
        if bad:
            assert bad == ["variables"], (number, bad)
            a, b = left["variables"], right["variables"]
            assert len(a) == len(b)
            for i in range(0, len(a), 7):
                if a[i:i+7] != b[i:i+7]:
                    assert a[i:i+2] == b[i:i+2] == b"OC", (number, i)
                    x, y = a[i+2:i+7], b[i+2:i+7]
                    assert x in COLOUR and y in COLOUR and COLOUR[x] == COLOUR[y], (number, x, y)
                    print(f"  OC: stock {x.hex(' ')}  native {y.hex(' ')}; colour {COLOUR[x]}")
        differs += bool(bad)
    if "--check" in sys.argv:
        print(f"Skyscrape64: {len(steps)} stops OK, {differs} open-bus differences")
    elif differs:
        raise SystemExit(1)
TESTS = [custom]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
