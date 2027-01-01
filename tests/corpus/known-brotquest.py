"""Both MOSpeed Brotquest games: title, scrolling, disk I/O and XAM input."""
from pathlib import Path
import shutil
import sys

sys.path.insert(0, "tests")
import games  # noqa: E402
from monitor import Machine  # noqa: E402
from vice import workspace  # noqa: E402

games.SOURCES["brotquest.d64"] = (
    "EgonOlsen71/XAM/97dbb436015c9f4a54dad63146d367171de3c5b2/build/brotquest_AD.d64",
    "e3fff3d49c3c42733bf306a08b4eaa5d968c105e20c3d73ddd469ffc139d9cd4")
games.SOURCES["brotquest2.d64"] = (
    "EgonOlsen71/brotquest2/02a4180d26c770aed7d231d6a131a0874c7c0215/build/brotquest2_AD.d64",
    "dd55e14c51ce094edb9b539fbf155730aa56e089b7109807ff61dc383450ceb8")


def play(rom, sequel):
    name = "brotquest2" if sequel else "brotquest"
    image = games.disk_image(name + ".d64")
    disk = workspace / image.name
    shutil.copyfile(image, disk)
    dest = Path("build/known") / name / (rom or "stock")
    dest.mkdir(parents=True, exist_ok=True)
    states = []
    with Machine(rom, disk=disk, keybuf='load"*",8\\nrun\\n', limit=360,
                 log=dest / "monitor.log") as m:
        def capture(text):
            m.cmd("bank io")
            io = m.dump(dest / f"{len(states)}.bin")
            m.cmd("bank ram")
            assert text in games.display(io), (name, rom, text, games.display(io))
            colour = bytes(c & 15 for c in io[0xd800:0xdbe8] + io[0xd021:0xd022])
            # The first game uses raster IRQs at lines 46 and 254 to
            # switch the border between the two colours at $0397/8.
            active = not sequel and len(states) != 1
            assert io[0xd01a] & 15 == int(active)
            raster = io[0xd012] + ((io[0xd011] & 128) << 1)
            if active:
                assert io[0x314:0x316] == b"\x62\x03" and io[0x397:0x399] == b"\x0b\x00"
            border = 11 if active and not 46 <= raster < 254 else 0
            assert io[0xd020] & 15 == border, (name, rom, len(states), raster, border)
            states.append((io[0x400:0x7e8], colour, io[0xc6:0xf5], io[0x8b:0x90],
                           io[0x801:0xa000], io[0x314:0x316]))
            return io

        m.until(0xa871)
        start = m.cycles
        m.until(0x176a if sequel else 0x1729)
        capture("BROTQUEST II" if sequel else "BROTQUEST")
        # Both loaders call SYS 59626 exactly 25 times after the title.
        m.traces = ["trace exec e8ea"]
        m.keys(b" ")
        trace = m.until(0xa474)
        assert trace.count("Trace  exec e8ea") == 25
        m.traces.clear()
        ready = capture('LOAD"XAM", 8 ,1')
        assert ready[198] == 6 and ready[631:637] == b"\rRUN:\r"
        m.until(0xa871)
        # The runtime uses INLIN for both INPUT# from the drive and INPUT
        # from the keyboard. Supply commands only when DFLTN is the latter.
        room = "AUSGAENGE SIND: O >" if sequel else "AUSGAENGE SIND: N >"
        hall = "WOHNUNGSFLUR" if sequel else "FLUR IM OBERGESCHOSS"
        for text, keys in ((room, b"INV\r"), ("DU HAST BEI DIR: NICHTS", b"XYZ\r"),
                           ("'XYZ' KENNE ICH NICHT!", b"SCHAU\r"),
                           (room, b"O\r" if sequel else b"N\r"), (hall, b"")):
            m.cmd("delete\nbreak a560 if (@ram:$99 == $00)\nbreak a437\nbreak a474")
            stop = m.run()
            assert ".C:a560 " in stop, (name, rom, stop[-180:])
            io = capture(text)
            assert io[0x99] == 0 and not io[198]
            if text == room and keys != b"INV\r":
                # SCHAU appends the description; the title stays in row 0.
                assert states[2][0][:40] == states[5][0][:40]
                assert "SCHAU DU BIST IN DEINEM ZIMMER." in games.display(io)
            if not keys:
                assert games.display(io).startswith(hall)
                assert games.display(io).endswith("W, O, N >" if sequel else "S, W, R, O >")
            if not sequel:
                # XAM2 copies both ROMs and patches the starting row of
                # SCROL so the room title stays at the top during SCHAU.
                copy = bytearray(Path("build", rom, "kernal.bin").read_bytes())
                copy[0x8f7] = 0
                assert io[0xe000:] == copy
                assert io[0xa000:0xc000] == Path("build", rom, "basic.bin").read_bytes()
            if keys:
                m.keys(keys)
        return states, m.cycles - start


def compare(sequel):
    stock, original = play("", sequel)
    native, cycles = play("native", sequel)
    for i, (a, b) in enumerate(zip(stock, native, strict=True)):
        assert a == b, (sequel, i, [j for j in range(len(a)) if a[j] != b[j]])
    print(f"Brotquest {1 + sequel}: 25 SCROL calls, {len(stock)} stops, "
          f"{original/games.PAL_HZ:.3f}s {cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


TESTS = [lambda: compare(False), lambda: compare(True)]
