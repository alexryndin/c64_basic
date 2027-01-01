"""DMS64 (donnchawp/DMS64, GPLv3): archive a disk and restore it on the other ROM pair."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random
import shutil
import subprocess

import games
from monitor import Machine
from vice import symbol, workspace


SOURCE = "donnchawp/DMS64/0bc861aca180b22f018c8ed0418ec6fde54cdc6d/"
for file, digest in {
    "dmsreader.bas": "25776e2d9ba839f8bf4add41212e20a4930768301b33db576aa5889d27acbd6b",
    "dmsreader.asm": "dccb62675541eaf0917ff41802b9ecaf4aa4082d50a5c244f5f389807b32d7a1",
    "dmswriter.bas": "2e818128cc69684fc72df5d488dfcda4767f76be9837268ca525f548cc39ec5f",
    "dmswriter.asm": "74b5b069e005c296458a1600b37a0c24038e4e81dc61e92c4e9b38c7b95edfc6",
}.items():
    games.SOURCES[file] = (SOURCE + file, digest)

# Sectors in A.DMS through M.DMS. L and M are on the second side.
PARTS = (63, 63, 63, 63, 63, 42, 38, 57, 38, 54, 54, 51, 34)


def disk(*args):
    subprocess.run(["c1541", *args], check=True, stdout=subprocess.DEVNULL)


def build():
    if not shutil.which("acme"):
        raise SystemExit("DMS64 requires the ACME cross-assembler on PATH")
    image = workspace / "tools.d64"
    args = ["-format", "dmsreader,id", "d64", image]
    for base in ("dmsreader", "dmswriter"):
        binary = workspace / (base + ".bin")
        subprocess.run(["acme", "--cpu", "6510", "--format", "cbm", "--outfile", binary,
                        games.source_file(base + ".asm")], check=True)
        program = workspace / (base + ".prg")
        subprocess.run(["petcat", "-w2", "-o", program, games.source_file(base + ".bas")],
                       check=True)
        args += ["-write", program, program.name, "-write", binary, binary.name]
    disk(*args)
    # Give otherwise blank sectors distinct contents. Preserve the directory,
    # BAM and every nonblank sector, so the reader can boot from this disk.
    data = bytearray(image.read_bytes())
    rng = Random(6510)
    for pos in range(0, len(data), 256):
        if not 357 <= pos // 256 < 376 and not any(data[pos:pos+256]):
            data[pos:pos+256] = rng.randbytes(256)
    source = workspace / "source.d64"
    source.write_bytes(data)
    return image, source


def run(rom, reader, tools, source, sides):
    name = "dmsreader" if reader else "dmswriter"
    dest = Path("build/dms64") / (rom or "stock")
    dest.mkdir(parents=True, exist_ok=True)
    target = workspace / f"restored-{rom or 'stock'}.d64"
    if reader:
        for i, side in enumerate(sides, 1):
            disk("-format", f"side,0{i}", "d64", side)
    else:
        disk("-format", "side,03", "d64", target)
    data = source.read_bytes()
    boot = workspace / f"boot-{rom or 'stock'}.d64"
    shutil.copyfile(source if reader else tools, boot)
    states = []
    with Machine(rom, disk=boot, disk9=sides[0],
                 keybuf=f'load"{name}.prg",8\\nrun\\n', limit=1800, log=dest / f"{name}.log") as m:
        m.until(0xa871)
        start = m.cycles
        for i, device in enumerate((8, 9) if reader else (9, 8)):
            pc, _ = m.until_any((0xa560, 0xa437, 0xa474))
            assert pc == 0xa560 and m.line() == ((5, 6) if reader else (50, 60))[i]
            if not reader and i == 0:
                m.attach(target)
                m.wait_frames(100)  # let the 1541 finish changing media
            m.keys(f"{device}\r".encode())
        peek = symbol(rom, "getcon") + 2
        part = offset = 0
        prompts = []
        while True:
            pc, _ = m.until_any((0xce00, peek, 0xa437, 0xa474, 0xa831))
            if pc == peek:
                if m.memory(0x14, 0x15) == b"\x01\xdc":
                    if part == 11:
                        m.attach(sides[1], 9)
                    prompts.append(part)
                    m.set_register("a", 239)  # SPACE after reading the keyboard port
                continue
            ram = m.dump(dest / f"{name}-{part}.bin")
            states.append((ram[0x400:0x1000], ram[0x2b:0x35], ram[0x90], ram[0xce00:0xcf3b]))
            if pc == 0xa831:
                assert m.line() == (21 if reader else 290) and ram[0x98] == 0
                if not reader:
                    assert "FINISHED!" in games.display(ram)
                break
            assert pc == 0xce00 and m.line() == (130 if reader else 162), (pc, m.line())
            assert ram[0xce40:0xce45] == bytes([65 + part]) + b".DMS"
            if reader:
                size = PARTS[part] * 256
                assert ram[0xfc] == 16 + PARTS[part] and ram[0x90] == 64
                assert ram[0x1000:0x1000+size] == data[offset:offset+size], (rom, part)
                offset += size
            part += 1
        m.cmd("detach 8\ndetach 9")
        cycles = m.cycles - start

    if reader:
        assert prompts == [11, 12] and part == 13 and offset == len(data)
        offset = 0
        for i, sectors in enumerate(PARTS):
            file = chr(97+i) + ".dms"
            path = dest / file
            path.unlink(missing_ok=True)
            disk(sides[int(i >= 11)], "-read", file, path)
            saved = path.read_bytes()
            # SAVE uses X=1, Y=the following page: one extra byte per file.
            size = 256 * sectors
            assert saved[:2] == b"\x00\x10" and saved[2:-1] == data[offset:offset+size]
            offset += size
    else:
        # The writer calls LOAD for N.DMS before it reads the -1 sentinel.
        assert prompts == [0, 11] and part == 14
        assert target.read_bytes() == data, (rom, "restored disk differs")
    return states, cycles


def compare():
    tools, source = build()
    sides = {r: [workspace / f"{r or 'stock'}-{i}.d64" for i in (1, 2)] for r in ("", "native")}
    for reader in (True, False):
        # Each writer must read the archives saved by the other ROM pair.
        with ThreadPoolExecutor(2) as pool:
            left = pool.submit(run, "", reader, tools, source, sides["" if reader else "native"])
            right = pool.submit(run, "native", reader, tools, source, sides["native" if reader else ""])
            stock, original = left.result()
            native, cycles = right.result()
        for i, (a, b) in enumerate(zip(stock, native, strict=True)):
            assert a == b, (reader, i, [j for j in range(len(a)) if a[j] != b[j]])
        if reader:
            for a, b in zip(sides[""], sides["native"], strict=True):
                assert a.read_bytes() == b.read_bytes()
        print(f"DMS64 {'reader' if reader else 'writer'}: 683 sectors, {len(stock)} stops, "
              f"{original/games.PAL_HZ:.3f}s {cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


if __name__ == "__main__":
    compare()
