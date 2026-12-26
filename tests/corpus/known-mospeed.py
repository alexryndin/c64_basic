"""MOSpeed-compiled BASIC games (EgonOlsen71, Unlicense) on both ROM pairs.

Kidelyneen, Vittorio and Martian Invasion Redux are published as BASIC stubs
(`0 SYS 2072`) followed by machine code from the MOSpeed compiler. Its
runtime calls routines of the BASIC ROM at their stock addresses: MOVFM
$BBA2, MOVMF, GIVAYF $B391, GETADR $B7F7, FRMEVL $AD9E, FADD and others.
Those have moved in the native ROM.

Kidelyneen is taken as the example. The stock pair prints the title and
runs; the native pair is back at READY. instead of the title.

This is a reproducer of a known difference, not a test: it exits with 1
while the two machines differ. Run it from the repository root with
`python3 tests/corpus/known-mospeed.py`.
"""
import sys
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, "tests")
sys.path.insert(0, "tests/corpus")
from games import display  # noqa: E402
from monitor import Machine  # noqa: E402
from vice import workspace  # noqa: E402

SOURCE = ("EgonOlsen71/Kidelyneen/05a10bd1437f491b5555136e26f5c651945c0666/build/kidelyneen_AD.d64",
          "9a151c24619ddc49506f1cca53297c63a6f2c42185f803b091b2f77637eb3bfd")
OUT = Path("build/known/mospeed")


def image():
    source = Path(".deps/games/board-kidelyneen.d64")
    if not source.exists():
        source.parent.mkdir(parents=True, exist_ok=True)
        with urlopen("https://raw.githubusercontent.com/" + SOURCE[0], timeout=60) as response:
            source.write_bytes(response.read())
    assert sha256(source.read_bytes()).hexdigest() == SOURCE[1], "unexpected SHA-256"
    return source


def play(rom, disk):
    """Wait until the game clears the boot screen, give it ten seconds, return the screen."""
    m = Machine(rom, disk=disk, keybuf='load"kidelyneen",8\\nrun\\n', limit=150,
                log=OUT / f"monitor-{rom or 'stock'}.log")
    try:
        for _ in range(80):           # the drive needs about half a minute for the load
            m.wait_frames(60)
            ram = m.dump(OUT / "look.bin")
            if "COMMODORE 64 BASIC V2" not in display(ram):
                break
        else:
            raise RuntimeError("the boot screen was never cleared")
        m.wait_frames(600)
        ram = m.dump(OUT / f"{rom or 'stock'}.bin")
        return " ".join(display(ram).split())
    finally:
        m.close()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    disk = image()
    stock, native = play("", disk), play("native", disk)
    for name, screen in (("stock", stock), ("native", native)):
        print(f"{name:7}: {screen[-150:]}")
    sys.exit(0 if stock == native else 1)
