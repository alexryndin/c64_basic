"""EgonOlsen71's MOSpeed games: compare the first screen and read a key.

The BASIC stubs launch a decompressor. Break at the call to GETIN in the
running program; offsets in the packed file are not execution addresses.
The runtime calls BASIC routines including MOVFM, STOREFAC, GIVAYF and
the second halves of GETTIM and READCLOCK.
"""
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "tests")
import games  # noqa: E402
from monitor import Machine  # noqa: E402
from vice import workspace  # noqa: E402

games.SOURCES["board-kidelyneen.d64"] = (
    "EgonOlsen71/Kidelyneen/05a10bd1437f491b5555136e26f5c651945c0666/build/kidelyneen_AD.d64",
    "9a151c24619ddc49506f1cca53297c63a6f2c42185f803b091b2f77637eb3bfd")
LOADER = "kidelyneen-loader.bas"
games.SOURCES[LOADER] = (
    "EgonOlsen71/Kidelyneen/05a10bd1437f491b5555136e26f5c651945c0666/basic/loader.bas",
    "f2a56261aa791b4bd01d59fe1e125cdf331f4f0bfff9e47986de507c459ea0d8")
games.SOURCES["board-c64games.d64"] = (
    "EgonOlsen71/c64games/9de1f2366adc52be25819de7f433e6f14d317a90/various_games.d64",
    "2f7b59fff0e6f80b7396d2a2efe888cedea43de39747119e377abbec24444a85")
games.SOURCES["board-marsinvasion.d64"] = (
    "EgonOlsen71/MartianInvasionRedux/40677f34dc731ff8779c2212dd2b32bb9f115b01/"
    "dist/Martian%20Invasion%20Redux.d64",
    "f4c6209dd5ba0f172ac42010837d279dbe8834755abef617ff80c04e0017cef9")
OUT = Path("build/known/mospeed")
PROGRAMS = [
    ("board-kidelyneen.d64", "kidelyneen", 0x6126, "COMPILED WITH MOSPEED"),
    ("board-c64games.d64", "vittorio", 0x7447, "VITTORIO!"),
    ("board-c64games.d64", "mostris", 0x27a4, "SCORE: 0"),
    ("board-c64games.d64", "uberswap", 0x5521, "UBERSWAP"),
    ("board-marsinvasion.d64", "marsinvasion rx", 0x4784, "FIRE KEY TO PLAY"),
]


def play(rom, image, program, stop, text, samples=None):
    disk = workspace / "mospeed.d64"
    shutil.copyfile(games.source_file(image), disk)
    prefix = OUT / f"{program}-{rom or 'stock'}"
    with Machine(rom, disk=disk, keybuf=f'load"{program}",8\\nrun\\n', limit=150,
                 log=prefix.with_suffix(".log")) as m:
        if samples is not None:
            m.replay = {key: iter(values) for key, values in samples.items()}
        if program in ("mostris", "uberswap"):
            m.until(0x0818)
            m.sources["clock"] = 0xaf87
            m.registers["clock"] = ("a", "x", "y")
        if program == "uberswap":
            # The board depends on the raster line. Two LDY $D012 sites
            # are fixed. The third is a self-modifying PEEK: replay only
            # the raster reads, leaving all other PEEK results untouched.
            m.sources.update(row=0x0bf5, column=0x0c4b, peek=0x5757)
            m.conditions["peek"] = "(@ram:$5755 == $12) && (@ram:$5756 == $d0)"
            for name in ("row", "column", "peek"):
                m.registers[name] = ("y",)
        m.until(stop)
        assert m.memory(stop, stop+2) == b"\x20\xe4\xff", program
        screen = m.screen_snapshot(prefix.with_suffix(".bin"), text)
        # Vittorio used to hang with KERNAL switched out after the title.
        # Check the mapped GETIN vector and the return to the game with 'S'.
        m.cmd("bank cpu")
        assert m.memory(0xffe4, 0xffe6) == b"\x6c\x2a\x03", program
        m.cmd("bank ram")
        m.keys(b"S")
        returned = m.until(stop + 3)
        assert " A:53 " in returned, (program, returned[-160:])
        m.check_replay()
        return screen, m.samples


def compare():
    OUT.mkdir(parents=True, exist_ok=True)
    for case in PROGRAMS:
        stock, samples = play("", *case)
        native, _ = play("native", *case, samples=samples)
        name = case[1]
        assert stock == native, f"{name}: screen or colour differs, see {OUT}"
        print(f"MOSpeed {name}: identical screen, GETIN returned 'S', "
              f"{sum(map(len, samples.values()))} inputs replayed")


def load_game(rom, samples=None):
    """Run the uncompiled loader and follow its keyboard queue into the game."""
    image, _, stop, text = PROGRAMS[0]
    disk = workspace / "kid.d64"
    shutil.copyfile(games.source_file(image), disk)
    subprocess.run(["c1541", disk, "-write", games.program(LOADER), "basicloader"],
                   stdout=subprocess.DEVNULL, check=True)
    # The disk's compiled loader normally unpacks a picture here. Supply a
    # known bitmap, screen, colour RAM and background byte to the BASIC source.
    pattern = bytes((17*i + i//17) & 255 for i in range(10001))
    picture = workspace / "picture"
    picture.write_bytes(pattern)
    prefix = OUT / f"loader-{rom or 'stock'}"
    states = []
    with Machine(rom, disk=disk, keybuf='load"basicloader",8\\nrun\\n',
                 limit=160, log=prefix.with_suffix(".log")) as m:
        def capture():
            m.cmd("bank io")
            io = m.dump(f"{prefix}-{len(states)}.bin")
            m.cmd("bank ram")
            state = games.state(io, LOADER)
            state["seed"] = io[0x8b:0x90]
            state["keyboard"] = io[631:631+io[198]]
            state["VIC"] = (io[0xd011] & 127, io[0xd016], io[0xd018], io[0xdd00] & 3)
            states.append(state)
            return io

        if samples is not None:
            m.replay = {key: iter(values) for key, values in samples.items()}
        m.until(games.symbol(rom, "run"))
        start = m.cycles
        m.cmd(f'bload "{picture}" 0 6000')
        m.at_line(90, address=games.symbol(rom, "csys"))
        code = m.memory(0xc002, 0xc0a5)
        for port in (0x7f, 0x6f):  # idle, then fire on joystick 2
            m.at_line(110, address=games.symbol(rom, "getcon") + 2)
            io = capture()
            assert io[20:22] == b"\x00\xdc" and states[-1]["VIC"] == (0x3b, 0xd8, 0x1d, 3)
            assert io[0x2000:0x3f40] == pattern[:8000]
            assert io[1024:2024] == pattern[8000:9000]
            colours = pattern[9000:10000] + b"\0" + pattern[-1:]
            assert states[-1]["colour"] == bytes(c & 15 for c in colours)
            m.set_register("a", port)
        m.at_line(180, address=games.symbol(rom, "endcon"))
        assert 'LOAD"KIDELYNEEN", 8 ,1' in games.display(capture())
        assert states[-1]["keyboard"] == b"\rRUN:\r"
        m.until(games.symbol(rom, "cload"))
        assert not capture()[0xd011] & 0x20 and states[-1]["keyboard"] == b"RUN:\r"
        m.until(games.symbol(rom, "run"))
        assert capture()[198] == 0
        m.sources["clock"] = 0xaf87  # PACKCLOCK after RDTIM
        m.registers["clock"] = ("a", "x", "y")
        m.until(stop)
        assert m.memory(stop, stop+2) == b"\x20\xe4\xff"
        assert text in games.display(capture())
        m.check_replay()
        return (code, states), m.samples, m.cycles - start


def compare_loader():
    OUT.mkdir(parents=True, exist_ok=True)
    stock, samples, original = load_game("")
    assert {k: len(v) for k, v in samples.items()} == {"clock": 2, "rnd": 1}
    native, _, cycles = load_game("native", samples)
    assert stock == native, f"Kidelyneen BASIC loader: state differs, see {OUT}"
    print(f"{LOADER}: {len(stock[1])} states, joystick, LOAD/RUN and MOSpeed GETIN, "
          f"{original/games.PAL_HZ:.3f}s {cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


TESTS = [compare, compare_loader]


if __name__ == "__main__":
    compare()
    compare_loader()
