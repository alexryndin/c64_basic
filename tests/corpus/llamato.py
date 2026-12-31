"""Llamato/c64-demos (AGPL-3.0): all five BASIC V2 listings.

conway.bas runs Conway's game of life on whatever is on the text screen when RUN
is typed, i.e. on the boot messages: 1000 cells, eight PEEKs each, `AND`, colour
RAM pokes, an endless FOR / GOTO loop.  No RND, no TI, no input.
diskerror.bas reads the command channel of the drive: OPEN 15,8,15, INPUT# of the
status, PRINT, CLOSE 15.
clprg and clraw parse the filename and device via SYS57812 and call the
KERNAL LOAD vector at $FFD5. printcharset displays all 256 screen codes.
"""
import subprocess
import sys

sys.path.insert(0, "tests")
import games

CONWAY = "arcade-conway.bas"
games.SOURCES[CONWAY] = ("Llamato/c64-demos/347237e3a338f9c1e59802cf82a6baedba0428ab/conway/conway.bas",
                         "ffc2d8d924878f44167c750f5ad70413f9f88e24291a1ba1b5ef387c67e28d17")
DISKERROR = "arcade-diskerror.bas"
games.SOURCES[DISKERROR] = ("Llamato/c64-demos/347237e3a338f9c1e59802cf82a6baedba0428ab/charsets/diskerror.bas",
                            "7a58e5c6387022c2bbdd233bbcc478aab74202b135852f8565b85bb4f50506d6")
CHARSETS = "Llamato/c64-demos/347237e3a338f9c1e59802cf82a6baedba0428ab/charsets/"
games.SOURCES["clprg.bas"] = (CHARSETS + "clprg.bas",
                             "71c70c6268d447693b8934735ce24782c19e5c637f67818963529a6aea005004")
games.SOURCES["clraw.bas"] = (CHARSETS + "clraw.bas",
                             "883185280e40f6c62c1ad13e5dcce7ee91ec3feae9ec06c22d9bb704f3d5a183")
games.SOURCES["printcharset.bas"] = (CHARSETS + "printcharset.bas",
                                    "57051801c553df4a4bedf3d221e2aafb6cb7270d138e11ecef903957a5ba8508")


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


def charset(name):
    image = games.disk_image(name)
    # A PRG starts with a two-byte address; the raw loader deliberately
    # skips the first two bytes of the font and loads the rest at $3802.
    raw = name == "clraw.bas"
    pattern = bytes((17*i + i//17) & 255 for i in range(2048))
    file = games.workspace / "pattern"
    file.write_bytes(pattern if raw else b"\x00\x40" + pattern)
    subprocess.run(["c1541", image, "-write", file, "pattern"],
                   stdout=subprocess.DEVNULL, check=True)
    steps = [games.Step("input", 10, "8\r"), games.Step("input", 20, "PATTERN\r"),
             games.Step("csys", 40), games.Step("csys", 80), games.Step("endcon", 100)]
    stock, native = [games.replay(rom, image, steps)[1] for rom in ("", "native")]
    for step, a, b in zip(steps, stock, native, strict=True):
        assert games.state(a, name) == games.state(b, name), (name, step)
    for states in (stock, native):
        before, after = states[-2:]
        assert (before[183], before[186], before[185]) == (7, 8, 0)
        assert before[780:783] == bytes((0, 2 if raw else 0, 56))
        expected = before[0x3800:0x3802] + pattern[2:] if raw else pattern
        assert after[0x3800:0x4000] == expected, name
        assert after[55:57] == b"\x00\x38" and after[0xd018] & 14 == 14
    print(f"{name}: PLSV $E1D4 and LOAD $FFD5, {len(steps)} states and 2048 font bytes OK")


def printcharset():
    for states in games.compare("printcharset.bas", lambda: [games.Step("endcon", 30)]):
        assert states[0][1064:1320] == bytes(range(256))


TESTS = [
    (CONWAY, conway, dict(limit=260)),
    (DISKERROR, diskerror),
    lambda: charset("clprg.bas"),
    lambda: charset("clraw.bas"),
    printcharset,
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
