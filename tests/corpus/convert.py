"""Disk images from listings that plain `petcat -w2` cannot tokenise.

games.disk_image() downloads the pinned source and pipes the lower-cased text
through petcat. A few published listings need more (CBM prg Studio codes that
petcat does not know, `{down*25}` repeats, `?` abbreviations). install() wraps
games.disk_image so that the download and the SHA-256 check stay in the
harness and only the text normalisation differs.
"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen

sys.path.insert(0, "tests")
import games  # noqa: E402
from vice import workspace  # noqa: E402

CONVERTERS = {}


def convert(remap=None, repeat=False, question=False, lower=True, extra=None):
    """Build a text normaliser for one listing.

    remap:   petcat code -> replacement text (case-insensitive names)
    repeat:  expand `{down*25}` style repeats
    question:`?` at the start of a statement becomes `print`
    extra:   a function applied to the final text (str -> str)
    """
    remap = {k.lower(): v for k, v in (remap or {}).items()}
    import re

    def run(data):
        text = data.decode("utf-8").replace("\r\n", "\n")
        if lower:
            text = text.lower()
        if repeat:
            text = re.sub(r"\{([a-z0-9 -]+)\*(\d+)\}",
                          lambda m: ("{" + m[1] + "}") * int(m[2]), text)
        if question:
            text = re.sub(r"(?m)^(\s*(?:\d+\s+)*)\?", r"\1print", text)
        for code, value in remap.items():
            text = text.replace("{" + code + "}", value)
        if extra:
            text = extra(text)
        return text.encode("utf-8")
    return run


def install():
    if getattr(games.disk_image, "converted", False):
        return
    original = games.disk_image

    def disk_image(name):
        if name not in CONVERTERS:
            return original(name)
        source = Path(".deps/games", name)
        path, digest = games.SOURCES[name]
        cached = source.exists()
        data = source.read_bytes() if cached else urlopen(
            "https://raw.githubusercontent.com/" + path, timeout=30).read()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"{name}: unexpected SHA-256")
        if not cached:
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(data)
        prg = workspace / (source.stem + ".prg")
        # Like the harness: petcat turns lower-case ASCII into unshifted PETSCII.
        subprocess.run(["petcat", "-w2", "-o", prg], input=CONVERTERS[name](data).lower(), check=True)
        disk = workspace / (source.stem + ".d64")
        subprocess.run(["c1541", "-format", "games,64", "d64", disk, "-write", prg, source.stem],
                       check=True, stdout=subprocess.DEVNULL)
        return disk

    disk_image.converted = True
    games.disk_image = disk_image
