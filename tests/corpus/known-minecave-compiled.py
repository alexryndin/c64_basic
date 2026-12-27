"""MineCave as shipped (chaozznl/MineCave, GPL-3.0): compiled BASIC on both ROM pairs.

`minecave.prg` is the output of the BASIC-BOSS compiler: one BASIC line,
`1988 SYS 2085 : REM BASIC-BOSS COMPILER`, followed by machine code that
calls entry points of the BASIC ROM at their stock addresses: MOVFM, GIVAYF,
INTFAC $B395, READCLOCK $AF7B, FADD, FMULTT, FDIVT, ROUND, FLOAT, QINT, INT,
FIN, NEGOP, RND and the TI$ parser at $A9E3 (entered behind the string
descriptor check). The native pair keeps all of them in place, so the game
runs the same way. Until $A9E3 was pinned, the native pair quit to READY.
right after the cave was drawn. The interpreted source is tested by minecave.py.

Run it from the repository root with
`python3 tests/corpus/known-minecave-compiled.py`; it exits with 1 while the
two machines differ.
"""
import sys
from pathlib import Path

sys.path.insert(0, "tests")
import games  # noqa: E402
from monitor import Machine  # noqa: E402

NAME = "arcade-minecave-compiled.prg"
games.SOURCES[NAME] = (
    "chaozznl/MineCave/db69ee90b20195e13fa3c39d11f0d1dff2c88214/minecave.prg",
    "f793cc681b9cc5aa8ecac5bbbd3d781c8e2c93039452d36688e82d2c2e909d1a")
OUT = Path("build/known/minecave-compiled")


def play(rom, disk, samples=None):
    name = rom or "stock"
    with Machine(rom, disk=disk, keybuf='load"*",8\\nrun\\n', limit=130,
                 log=OUT / f"monitor-{name}.log", registers={"clock": ("a", "x", "y")}) as m:
        # RND(-TI) seeds the cave. Record all three bytes immediately after
        # JSR RDTIM, before PACKCLOCK stores them and clears Y.
        m.sources["clock"] = 0xaf87
        if samples is not None:
            m.replay = {key: iter(values) for key, values in samples.items()}
        m.until(0x1379)  # BASIC-BOSS call to GETIN
        intro = m.screen_snapshot(OUT / f"{name}-intro.bin", "PLACE LADDERS")
        m.keys(b" ")
        m.until(0x1379)
        menu = m.screen_snapshot(OUT / f"{name}-menu.bin", "DIFFICULTY")
        m.keys(b"1")
        m.until(0x0c9f)  # return from the TI$ setter at $A9E3
        assert m.memory(0xa0, 0xa2) == bytes(3)
        # Compare at the input loop, past the delay after drawing the cave.
        # Dig down, move left, place a ladder and step off it to the right.
        screens = [intro, menu]
        for stage, key in (("cave", b"S"), ("down", b"A"), ("left", b" "),
                           ("ladder", b"D"), ("right", None)):
            m.until(0x24ce)  # joystick poll
            m.until(0x1379)  # GETIN
            screens.append(m.screen_snapshot(OUT / f"{name}-{stage}.bin", "WWWWW"))
            if key:
                m.keys(key)
        assert screens[2][0][4:8] == b"=:99" and screens[-1][0][4:8] == b"=:98"
        assert screens[-1][0][5*40+32:5*40+34] == b"=^", name
        m.check_replay()
        return screens, m.samples


def compare():
    OUT.mkdir(parents=True, exist_ok=True)
    disk = games.disk_image(NAME)
    stock, samples = play("", disk)
    native, _ = play("native", disk, samples)
    for i, (left, right) in enumerate(zip(stock, native, strict=True)):
        assert left == right, f"MineCave differs at stop {i}, see {OUT}"
    print(f"MineCave BASIC-BOSS: {len(stock)} screens identical, {len(samples['clock'])} clock reads replayed")


TESTS = [compare]


if __name__ == "__main__":
    compare()
