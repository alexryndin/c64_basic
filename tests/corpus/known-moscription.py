"""MOScription: shuffle a deck, read eight help files and restore the board."""
from pathlib import Path
import shutil
import sys

sys.path.insert(0, "tests")
import games  # noqa: E402
from monitor import Machine  # noqa: E402
from vice import workspace  # noqa: E402

IMAGE = "moscription.d64"
games.SOURCES[IMAGE] = (
    "EgonOlsen71/moscription/2ec42c5921cdf375b6d109dbafeaea3b086b29dc/build/moscription_AD.d64",
    "69246717aa1f13e06748006d175a5e2f67efac518bfe980cfef1aba74781bf67")


def play(rom, samples=None):
    dest = Path("build/known/moscription") / (rom or "stock")
    dest.mkdir(parents=True, exist_ok=True)
    disk = workspace / IMAGE
    shutil.copyfile(games.disk_image(IMAGE), disk)
    states = []
    with Machine(rom, disk=disk, keybuf='load"game",8\\nrun\\n', limit=180,
                 log=dest / "monitor.log") as m:
        if samples is not None:
            m.replay = {k: iter(v) for k, v in samples.items()}
        m.until(0xa871)
        start = m.cycles
        m.sources["clock"] = 0xaf87
        m.registers["clock"] = ("a", "x", "y")
        # 1 jumps back to the first page. X returns to the game.
        prompts = ["AI LEVEL: 1", "GET READY!", None]
        prompts += [f"({page}/8)" for page in range(1, 9)] + ["(1/8)", None]
        for i, (prompt, key) in enumerate(zip(prompts, b"SSHCCCCCCC1X\0", strict=True)):
            m.until(0x770d)
            m.cmd("bank io")
            io = m.dump(dest / f"{i}.bin")
            m.cmd("bank ram")
            assert io[0x770d:0x7710] == b"\x20\xe4\xff"
            assert (io[0xd011] & 127, io[0xd016], io[0xd018], io[0xdd00] & 3) == (27, 200, 57, 0)
            assert io[0x98] == 0 and io[0xd015] == 0
            text = games.display(io, 0xcc00)
            if prompt:
                assert prompt in text, (rom, i, prompt, text)
            if i >= 3 and prompt:
                assert text.endswith("C TO CONTINUE, X TO EXIT, 1-8 FOR PAGE")
            colour = bytes(c & 15 for c in io[0xd800:0xdbe8] + io[0xd020:0xd024])
            states.append((io[0xcc00:0xcfe8], colour, io[0xe000:0xe800],
                           io[0x400:0xcc00], io[0x8b:0x90]))
            if key:
                m.keys(bytes([key]))
                assert f" A:{key:02X} " in m.until(0x7710)
        assert len({s[0] for s in states[3:11]}) == 8
        assert states[3][:3] == states[11][:3]  # first page, read twice
        assert states[2][:3] == states[12][:3]  # original deck, colours and font
        m.check_replay()
        return states, m.samples, m.cycles - start


def compare():
    stock, samples, original = play("")
    assert {k: len(v) for k, v in samples.items()} == {"clock": 22, "rnd": 9}
    native, _, cycles = play("native", samples)
    for i, (a, b) in enumerate(zip(stock, native, strict=True)):
        assert a == b, (i, [j for j in range(len(a)) if a[j] != b[j]])
    print(f"MOScription: {len(stock)} stops, eight help pages, "
          f"{original/games.PAL_HZ:.3f}s {cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


TESTS = [compare]
