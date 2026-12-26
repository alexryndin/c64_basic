"""oshaboy/neofetch.d64 (ISC/0BSD) on both PAL ROM pairs: a five-line BASIC program
that loads a ready-made screen and colour RAM with LOAD ...,8,1 and relies on the
stock rule that a LOAD inside a running program restarts the program at its first
line with the variables kept (L counts the three passes)."""
import gzip
import sys; sys.path.insert(0, "tests"); import games
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from games import Step

NAME = "apps-neofetch.d64"
GZ = ("oshaboy/neofetch.d64/73955aa83900869825cada8f6354de5336411e34/neofetch.d64.gz",
      "700c08242aec321a5af202b8c7c71e14ac78fb4da48d047692a627c126072d7b",  # as published
      "ede0c76dbc8662ab69f2740f215746f211bcab766fe0e013cce5db5aefb85898")  # after gunzip

_disk_image = games.disk_image


def neofetch_disk(name):
    if name != NAME:
        return _disk_image(name)
    target = Path(".deps/games", name)
    if not target.exists():
        with urlopen("https://raw.githubusercontent.com/" + GZ[0], timeout=30) as response:
            packed = response.read()
        if sha256(packed).hexdigest() != GZ[1]:
            raise ValueError(f"{name}.gz: unexpected SHA-256")
        data = gzip.decompress(packed)
        if sha256(data).hexdigest() != GZ[2]:
            raise ValueError(f"{name}: unexpected SHA-256 after gunzip")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    elif sha256(target.read_bytes()).hexdigest() != GZ[2]:
        raise ValueError(f"{name}: unexpected SHA-256")
    return target


games.disk_image = neofetch_disk


def neofetch():
    yield Step("newstt", 10, text="RUN", at_line=True)                # pass 1
    yield Step("load", 20, text="RUN", at_line=True)
    yield Step("newstt", 10, text="C64@COMMODORE", at_line=True)      # pass 2, TEXT in screen RAM
    yield Step("load", 30, text="C64@COMMODORE", at_line=True)
    yield Step("newstt", 10, text="MOS 6567 (VIC-II)", at_line=True)  # pass 3, COLOR in colour RAM
    # Last statement of the program.  Keys typed here are consumed by the screen
    # editor after READY.; every following stop is the entry of the statement named
    # by `routine` in direct mode, where the previous command's output is visible
    # and the keys of the next command are queued.  Between two stops exactly one
    # statement of the named kind runs, so no hit counting is needed; the command
    # that is stopped at must be the last one in `keys`, because earlier lines
    # already run while the harness queues the remaining chunks (and PRINT reaches
    # its entry once more after every item, so a queued command must be longer than
    # ten keys).  Colour RAM has open upper bits in VICE: PEEK(55296) returns a
    # different value on every run, hence AND 15.  A LOAD ...,8,1 typed in direct
    # mode would leave VARTAB = load end (below TXTTAB for the screen file), which
    # games.state() rejects, so the raw loads are exercised only inside the program.
    yield Step("poke", 50, "PRINT L\r", text="MOS 6567 (VIC-II)", at_line=True)
    yield Step("print", 65330, "PRINT PEEK(1024);PEEK(55296) AND 15\r", "READY. PRINT L")
    yield Step("print", 65330, "LIST\r", "PRINT L 3 READY.")
    yield Step("list", 65330, "POKE 53272,23\r", "AND 15 32 1 READY. LIST")
    yield Step("poke", 65330, "PRINT PEEK(53272)\r", 'THEN LOAD "TEXT",8,1')
    yield Step("print", 65330, "POKE 53272,21\r", "POKE 53272,23 READY. PRINT PEEK(53272)")
    yield Step("poke", 65330, text="PRINT PEEK(53272) 23 READY. POKE 53272,21")


TESTS = [
    (NAME, neofetch),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
