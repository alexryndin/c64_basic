"""C64 Circuits V10, from the local sidchoudhuri/c64circuits game disk."""
from hashlib import sha256
from pathlib import Path
import shutil
import sys

import games
from monitor import Machine
from vice import symbol, workspace


def moves(io):
    """Read the revealed board from the screen, then enter it using the keyboard."""
    keys = ""
    for row in range(5):
        for col in range(5):
            x = 4 - col if row % 2 else col
            code = io[1024 + (row+4)*40 + x+2] & 127
            keys += " " * (46, 93, 64, 112, 110, 109, 125).index(code)
            if col < 4:
                keys += "A" if row % 2 else "D"
        if row < 4:
            keys += "S"
    return keys


def play(image, rom, samples=None):
    dest = Path("build/circuits") / (rom or "stock")
    dest.mkdir(parents=True, exist_ok=True)
    disk = workspace / "circuits.d64"
    shutil.copyfile(image, disk)
    states = []
    with Machine(rom, disk=disk, keybuf='load"*",8\\nrun\\n', limit=320,
                 log=dest / "monitor.log") as m:
        m.until(0xa871)
        start = m.cycles
        # RND(-(TI*(PEEK(53266)+TI))) in both programs. The loader also
        # compares the third SID oscillator and its mirror to count chips.
        m.sources["clock"] = 0xaf87
        m.registers["clock"] = ("a", "x", "y")
        m.sources["peek"] = symbol(rom, "getcon") + 2
        m.conditions["peek"] = ("((@ram:$14 == $12) && (@ram:$15 == $d0)) || "
                                "((@ram:$15 == $d4) && ((@ram:$14 == $1b) || (@ram:$14 == $3b)))")
        if samples is not None:
            m.replay = {k: iter(v) for k, v in samples.items()}
        get = symbol(rom, "get")

        def step(line, prompt, key):
            pc, _ = m.until_any((get, 0xa437, 0xa474))
            assert pc == get and m.line() == line, (rom, pc, m.line(), line)
            m.cmd("bank io")
            io = m.dump(dest / f"{len(states)}.bin")
            m.cmd("bank ram")
            assert prompt in games.display(io), (line, prompt, games.display(io))
            assert io[55:57] == b"\x00\x90" and io[0x9f06] == 1
            # $9000 and up holds a running IRQ player outside BASIC memory.
            colours = bytes(c & 15 for c in io[0xd800:0xdbe8] + io[0xd020:0xd02f])
            states.append((io[43:57], io[0x8b:0x90], io[0x340:0x9000], colours,
                           io[0x9f00:0x9f07], io[0xd000:0xd011], io[0xd011] & 127,
                           io[0xd015:0xd019], io[0xdd00] & 3))
            if key:
                m.keys(key.encode())
            return io

        step(200, "P - PLAY", "P")
        board = "LVL 1-1 GRID 5X5"
        step(180, board, "\r")
        step(180, "COUNTS OFF:", "X")
        step(180, "SPACE:CYCLE", ".")
        step(180, "SPACE:ADD", "I")
        step(2600, "PRESS ANY KEY TO RETURN", " ")
        step(180, board, "R")
        keys = moves(step(910, "REVEALING...", " "))
        for key in keys + "\r":
            step(180, board, key)
        step(360, "CIRCUIT DONE!", " ")
        for answer in "NY":
            step(180, "LVL 1-2 GRID 5X5", "Q")
            step(1280, "QUIT TO MENU? Y/N", answer)
        step(200, "P - PLAY", "")
        m.check_replay()
        return states, m.samples, m.cycles - start


def compare(image):
    digest = "f00465d42edcd0eac1c5faa9e68954bc454f41b9599d21281b63d393dbb89e9e"
    if sha256(image.read_bytes()).hexdigest() != digest:
        raise ValueError(f"{image}: expected C64 Circuits V10")
    stock, samples, original = play(image, "")
    assert {k: len(v) for k, v in samples.items()} == {"clock": 6, "peek": 25}
    native, _, cycles = play(image, "native", samples)
    for i, (a, b) in enumerate(zip(stock, native, strict=True)):
        assert a == b, (i, [j for j in range(len(a)) if a[j] != b[j]])
    print(f"C64 Circuits: {len(stock)} stops through LVL 1-2 and back to the menu, "
          f"{original/games.PAL_HZ:.3f}s {cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 tests/circuits.py path/to/c64circuits.d64")
    compare(Path(sys.argv[1]))
