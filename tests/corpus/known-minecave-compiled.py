"""MineCave as shipped (chaozznl/MineCave, GPL-3.0): compiled BASIC on both ROM pairs.

`minecave.prg` is the output of the BASIC-BOSS compiler: one BASIC line,
`1988 SYS 2085 : REM BASIC-BOSS COMPILER`, followed by machine code that
calls entry points of the BASIC ROM at their stock addresses. The stock pair
plays the game. The native pair prints the intro wrongly and jams after the
difficulty menu. The interpreted source is tested by minecave.py.

This is a reproducer of a known difference, not a test: it exits with 1
while the two machines differ. Run it from the repository root with
`python3 tests/corpus/known-minecave-compiled.py`.
"""
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, "tests")
sys.path.insert(0, "tests/corpus")
from games import display  # noqa: E402
from monitor import Machine  # noqa: E402
from vice import workspace  # noqa: E402

SOURCE = ("chaozznl/MineCave/db69ee90b20195e13fa3c39d11f0d1dff2c88214/minecave.prg",
          "f793cc681b9cc5aa8ecac5bbbd3d781c8e2c93039452d36688e82d2c2e909d1a")
OUT = Path("build/known/minecave-compiled")


def image():
    source = Path(".deps/games/arcade-minecave-compiled.prg")
    if not source.exists():
        with urlopen("https://raw.githubusercontent.com/" + SOURCE[0], timeout=60) as response:
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(response.read())
    assert sha256(source.read_bytes()).hexdigest() == SOURCE[1], "unexpected SHA-256"
    disk = workspace / "minecave-compiled.d64"
    subprocess.run(["c1541", "-format", "minecave,64", "d64", disk, "-write", source, "game"],
                   check=True, stdout=subprocess.DEVNULL)
    return disk


def text(ram):
    return " ".join(display(ram).split())


def settled(machine, changed=lambda screen: False, tries=60):
    """Poll the screen every 100 frames until it stays the same for two polls
    and `changed` holds; return the last dump."""
    previous, same = None, 0
    for _ in range(tries):
        ram = machine.dump(OUT / "look.bin")
        screen = ram[1024:2024]
        same = same + 1 if screen == previous else 0
        if same >= 2 and changed(" ".join(display(ram).split())):
            return ram
        previous = screen
        machine.wait_frames(100)
    raise RuntimeError("the screen never settled on the expected text")


def play(rom, disk):
    """SPACE at the intro, 1 at the difficulty menu, then 300 frames."""
    m = Machine(rom, disk=disk, keybuf='load"*",8\\nrun\\n', limit=200,
                log=OUT / f"monitor-{rom or 'stock'}.log")
    try:
        # 15 KB through the emulated drive take about forty seconds.
        ram = settled(m, lambda screen: "JOYSTICK1" in screen and "PLACE LADDERS" in screen)
        (OUT / f"{rom or 'stock'}-intro.bin").write_bytes(ram)
        m.keys(b" ")
        ram = settled(m, lambda screen: "DIFFICULTY" in screen)
        (OUT / f"{rom or 'stock'}-menu.bin").write_bytes(ram)
        m.keys(b"1")
        m.wait_frames(300)
        m.dump(OUT / f"{rom or 'stock'}-game.bin")
        return tuple(" ".join(display((OUT / f"{rom or 'stock'}-{part}.bin").read_bytes()).split())
                     for part in ("intro", "menu", "game"))
    finally:
        m.close()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    disk = image()
    stock, native = play("", disk), play("native", disk)
    for number, title in enumerate(("intro", "difficulty menu", "after the choice")):
        same = stock[number] == native[number]
        print(f"{title}: {'identical' if same else 'DIFFERENT'}")
        if not same:
            print("  stock: ", " ".join(stock[number].split())[-200:])
            print("  native:", " ".join(native[number].split())[-200:])
    sys.exit(0 if stock == native else 1)
