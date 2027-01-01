"""Mikael Bonnier's C64 Aritm: INPUT#1, RND(-TIME), RND(0) and timed feedback."""
from pathlib import Path
import re

import games
from monitor import Machine

NAME = "aritm-c64.bas"
games.SOURCES[NAME] = (
    "mobluse/aritmjs/863e12a32830722acc041359a611cf364f97ea04/aritm-c64.bas",
    "89a2b59ab4e335790686f61b0efb9d894ca4481c8d6409f8e0fe8d76f978dc74")


def play(rom, samples=None):
    dest = Path("build/aritm") / ("replay" if samples else rom or "stock")
    dest.mkdir(parents=True, exist_ok=True)
    states = []
    with Machine(rom, disk=games.disk_image(NAME), keybuf='load"*",8\\nrun\\n',
                 limit=90, log=dest / "monitor.log") as m:
        m.until(0xa871)
        start = m.cycles
        m.sources["clock"] = 0xaf87  # PACKCLOCK, after RDTIM
        m.registers["clock"] = ("a", "x", "y")
        if samples:
            m.replay = {k: iter(v) for k, v in samples.items()}
        # Answer incorrectly, then correctly. Pause and resume the next
        # question; exit via the expanded menu.
        steps = [(3140, "CHOOSE 1-4:", "1"), (2790, "1*ADDITION 1", "0"),
                 (1980, "100 PROBLEMS LEFT", "99"), (1980, "101 PROBLEMS LEFT", None),
                 (1980, "100 PROBLEMS LEFT", "-1"), (3140, "1 CONTINUE", "1"),
                 (1980, "100 PROBLEMS LEFT", "-1"), (3140, "CHOOSE 1-5:", "5"),
                 (2990, "ARITM", "")]
        for i, (line, prompt, answer) in enumerate(steps):
            pc, _ = m.until_any((0xa560, 0xa831, 0xa437, 0xa474))
            assert pc == (0xa831 if line == 2990 else 0xa560) and m.line() == line
            m.cmd("bank io")
            io = m.dump(dest / f"{i}.bin")
            m.cmd("bank ram")
            text = games.display(io)
            assert prompt in text, (rom, line, text)
            assert io[0x314:0x316] == b"\x31\xea"  # IRQ still running
            assert (io[0x98], io[0x259], io[0x263]) == (1, 1, 0)  # OPEN 1,0
            state = games.state(io, NAME)
            state["seed"] = io[0x8b:0x90]
            states.append(state)
            if answer is None:
                a, b = re.search(r"(\d+)\+(\d+) =$", text).groups()
                answer = str(int(a) + int(b))
            if answer:
                m.keys(answer.encode() + b"\r")
        assert states[4]["screen"] == states[6]["screen"]
        m.check_replay()
        if not samples:
            ticks = [int(y + x + a, 16) for a, x, y in m.samples["clock"]]
            assert ticks[0] > 0 and ticks[-1] - ticks[1] >= 90
            assert len(m.samples["rnd"]) == 1
        return states, m.samples, m.cycles - start


def compare():
    stock, samples, original = play("")
    play("native")  # also solve the native machine's own random problem
    native, _, cycles = play("native", samples)
    for i, (a, b) in enumerate(zip(stock, native, strict=True)):
        for region in a:
            assert a[region] == b[region], (i, region)
    print(f"Aritm: {len(stock)} stops, {len(samples['clock'])} TI reads, "
          f"{original/games.PAL_HZ:.3f}s {cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


TESTS = [compare]
