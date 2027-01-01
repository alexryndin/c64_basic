"""Sid Meier's Pirates! (MicroProse, 1988) on both ROM pairs.

The original two-disk release is a 32 KB BASIC program with machine-code
support routines; its text-window interpreter runs inside the BASIC
interpreter. This plays the game from the title through the copy-protection
question into the first town, then trades with a merchant and visits the
governor. Leave port, compare the ship's progress and both video buffers,
then inspect the crew, the captain and the ship's log. Continue to the
coast, land and search for treasure.

Record the CIA timers read by RND(0), the SID's third oscillator and the
jiffy clock read by PEEK(162) on stock and replay them on the native machine.

The disk images are not distributed with this repository. Put PIRATES1.D64
and PIRATES2.D64 of the original MicroProse release into
.deps/games/pirates-esi/ to run the test (make test-pirates). Only a missing
pair is skipped; incomplete or unexpected images fail the test.
"""
from hashlib import sha256
from pathlib import Path
import difflib
import re
import sys

from games import PAL_HZ
from monitor import Machine
from vice import symbol


DISKS = {
    "PIRATES1.D64": "3d02ada4d87c7b4ed9d65b442b8efb9469f74c7412ee3c2255dfb30aa0e7aa4b",
    "PIRATES2.D64": "a06601fcffa4d137258496b84e20d3d7b09b10cee9721fce353a2c562e9c1007",
}
FOLDER = Path(".deps/games/pirates-esi")
OUT = Path("build/pirates")
FIRE, DOWN = 0xEF, 0xFD                  # joystick values after "ORA $DC00"
# The game waits for the player in these BASIC lines.
WAITS = (8090, 1905, 2991, 1420)
# Instructions that follow each "LDA $D41B" in the game's machine code.
OSC3 = (0x9758, 0x97EF, 0xA6C1)
INDIRECT = 0xA72A                       # after LDA ($61),Y in the game's PEEK routine
JOYSTICK, ENABLED = 0x9710, 0x960F      # the game's joystick read; non-zero while it reads
CURSOR = 0x9610                          # cursor sprite position, zero once a choice was taken
# The merchant and navigation routines poll port 2 for fire and direction.
BUTTON, MOVE = 0xA654, 0xA664             # just after LDA $DC00,Y
TILE = 0x9CE7                            # LDA ($6D),Y completed, before AND #3
NEWSTT = 0xA7AE                         # start of a BASIC statement, the same on both ROM pairs
TITLE, TOWN = "START A NEW CAREER", "IS BUSTLING"

# Arrival times in 1660 as the game accepts them: (month index, 1 = early in
# the month, 2 = late). The game asks about one of these eighteen at random.
# Every entry was verified by playing: answers were tried until the story
# continued without "THE SMUGGLERS SNEER AT YOUR IGNORANCE". For five places
# the game differs from the manual's table (Panama, Campeche, Vera Cruz,
# Havana, Florida Channel); the DATES program on side 1 of the original
# release agrees with the game.
DATES = {
    "SILVER TRAIN": dict(CUMANA=(3, 1), GIBRALTAR=(4, 1), MARACAIBO=(4, 2), RIO=(5, 1),
                         SANTA=(6, 1), CARTAGENA=(6, 2), PANAMA=(7, 2), PUERTO=(9, 1)),
    "TREASURE FLEET": dict(CAMPECHE=(1, 1), VERA=(1, 2), HAVANA=(2, 2), FLORIDA=(3, 2),
                           CARACAS=(9, 1), MARACAIBO=(9, 2), RIO=(10, 1), SANTA=(10, 2),
                           PUERTO=(11, 1), CARTAGENA=(12, 1)),
}

# Outside these areas compare RAM byte for byte. At sea the game uses KERNAL
# as tile data and animates the water on IRQs. Check these in sea_regions().
IGNORE = [
    (0x0000, 0x002A, "zero page scratch; the conversion vectors are checked below"),
    (0x003B, 0x00FF, "zero page scratch, the jiffy clock and the game's own bytes"),
    (0x0100, 0x01FF, "6502 stack"),
    (0x0300, 0x0333, "KERNAL and BASIC vectors into the ROM"),
    (0x07E8, 0x07FF, "unused bytes and sprite pointers of the intro's screen at $0400"),
    (0x3EE0, 0x3EE6, "RR: a copy of the VIC sprite-enable register taken before a disk "
                     "access; the value depends on the animation phase when it is read"),
    (0x9612, 0x9612, "sound effect counter of the game"),
    (0x9616, 0x9616, "frame counter of the game's interrupt handler"),
    (0x9832, 0x9839, "sound workspace of the game"),
]

def screen(ram):
    """Rows of the game's text window at $CC00; lower-case character set."""
    rows = []
    for r in range(25):
        row = ""
        for code in ram[0xCC00 + 40 * r:0xCC00 + 40 * (r + 1)]:
            code &= 127
            row += chr(64 + code) if 0 < code < 27 else chr(code + 32) if 65 <= code <= 90 \
                else chr(code) if code >= 32 else " "
        rows.append(row.rstrip())
    return rows


def window(ram):
    """Everything visible in the text window, on one line."""
    return " ".join(" ".join(screen(ram)).split())


class PiratesMachine(Machine):
    """Track the IRQ countdown which selects when the water tiles rotate."""
    water = None

    def sample(self, name, address, out):
        value = super().sample(name, address, out)
        if address == 0x9758:
            # $9750 decrements the counter. On underflow the IRQ reads SID,
            # AND #7, ADC #9, STA $960D. There is no CLC before the ADC.
            status = re.search(r" SP:\w{2} (\S{8}) ", out)[1]
            assert status[-1] in ".C" and status[4] != "D", status
            data = self.memory(0x960d, 0x9616)
            assert data[0] == 255 and data[6] == 1, data
            frame = data[-1]
            if self.water:
                # The previous countdown must have just underflowed.
                assert self.countdown(frame) == -1, (self.water, frame)
            self.water = frame, 9 + (int(value[0], 16) & 7) + (status[-1] == "C")
        return value

    def countdown(self, frame):
        start, ticks = self.water
        return ticks - ((frame - start) & 255)


class Session:
    """One playthrough that answers whatever the game asks."""

    def __init__(self, rom, samples=None, force=None, tag="", strict=True):
        self.rom = rom
        self.name = (rom or "stock") + tag    # file names for dumps and screenshots
        self.force = force                    # (month, half): answer to give instead of the table
        self.m = PiratesMachine(rom, disk=FOLDER / "PIRATES1.D64", keybuf='load"*",8,1\\n',
                                log=OUT / f"monitor-{self.name}.log", strict=strict, limit=900)
        self.m.sources = {f"{address:04x}": address for address in OSC3}
        if samples is not None:
            self.m.replay = {key: iter(values) for key, values in samples.items()}
        self.named = False
        self.duel = False
        self.answer = None      # (month, half) for the current question
        self.moved = False
        self.question = None
        self.stops = []         # (line, text, ram)
        self.reached_town = False

    def stop(self, step):
        self.m.at_line(*WAITS, address=NEWSTT)
        return self.snapshot(step)

    def snapshot(self, step):
        m = self.m
        ram = m.dump(OUT / f"{self.name}-{step}.bin")
        m.screenshot(str(OUT / f"{self.name}-{step}"))
        line = int.from_bytes(ram[57:59], "little")
        text = window(ram)
        self.stops.append((line, text, ram))
        return line, text

    def choose(self, down):
        m = self.m
        self.settle()
        m.wait_frames(20)
        for _ in range(down):
            self.hold(DOWN, 8)
            m.wait_frames(20)
        self.fire()

    def visit_town(self):
        """Sell a pair of cannon, visit the governor and return to the menu."""
        m = self.m
        self.choose(2)
        m.until(MOVE)
        # The joystick is read with Y=0. Only supply input at the two
        # reads in the merchant routine; leave the IRQ handler alone.
        for pc in (MOVE, BUTTON):
            assert m.memory(pc-3, pc-1) == b"\xb9\x00\xdc"
        line, text = self.snapshot(len(self.stops))
        assert line == 12970 and "TRANSFER CARGO" in text, text
        assert "GOLD 2000 PCS" in text and "CANNON 8 0" in text and "HOLD: 22 TONS" in text
        for value in (0x7b, 0x77):       # left, release, right, release
            m.set_register("a", value)
            m.until(MOVE, skip=2)
        line, text = self.snapshot(len(self.stops))
        assert line == 12970 and "GOLD 2050 PCS" in text, text
        assert "CANNON 6 2" in text and "HOLD: 23 TONS" in text, text
        m.until(BUTTON)
        m.set_register("a", 0x6f)
        line, text = self.stop(len(self.stops))
        assert line == 8090 and TOWN in text and "GOLD 2050 PCS" in text, text
        self.react(line, text)
        line, text = self.stop(len(self.stops))
        assert "MY DEAR MR. HAWKINS" in text and "PRESS TRIGGER TO CONTINUE" in text, text
        self.react(line, text)
        line, text = self.stop(len(self.stops))
        assert line == 8090 and TOWN in text and "VISIT THE GOVERNOR" in text, text

    def chart(self):
        """Check the game's actual ROM reads while it draws a 44 x 28 map."""
        m = self.m
        rom = Path("build", self.rom, "kernal.bin").read_bytes()
        tiles = {}
        while True:
            pc, out = m.until_any((TILE, BUTTON, NEWSTT))
            if pc != TILE:
                assert pc == BUTTON, out
                break
            # $9CE5-$9CED: four characters at a time, right to left.
            y = int(re.search(r" Y:([0-9A-F]{2})", out)[1], 16)
            assert y == 3 - len(tiles) % 4
            if y == 3:
                zp = m.memory(0x69, 0x6e)
                dest = int.from_bytes(zp[:2], "little")
                source = int.from_bytes(zp[4:], "little")
                assert 0xf800 <= source <= 0xf8ff, hex(source)
                # $9CF0-$9D05 can replace the first character at a seam.
                edges = m.memory(0x9b91, 0x9ba2)
                seam = edges[0] == edges[-1]
            value = int(re.search(r" A:([0-9A-F]{2})", out)[1], 16)
            assert value == rom[source + y - 0xe000], (self.name, hex(source + y), value)
            assert dest + y not in tiles
            tiles[dest + y] = (source + y, zp[2], not y and seam)
        assert tiles.keys() == set(range(0x330, 0x800))
        reads = [tiles[i] for i in range(0x330, 0x800)]
        chart = bytes((base | 0x30 | int(bool(base & 16))) if seam else
                      (base | (rom[src - 0xe000] & 3)) for src, base, seam in reads)
        return reads, chart

    def position(self, expected, on_land=False):
        line, _ = self.snapshot(len(self.stops))
        ram = self.stops[-1][2]
        assert line == 12970 and int.from_bytes(ram[0x9f02:0x9f04], "little") == expected
        assert ram[0x9f0a] == int(on_land) and ram[0x9613] == 1 and self.m.water
        self.countdowns.append(self.m.countdown(ram[0x9616]))

    def check_video(self, layout):
        # Both screens use the character set at $E000. Skip the moving
        # raster and collision latches.
        m = self.m
        m.cmd("bank io")
        try:
            vic = m.memory(0xd000, 0xd018)
            assert m.memory(0xdd00, 0xdd00)[0] & 3 == 0 and vic[0x18] == layout
            colours = m.memory(0xd020, 0xd02e) + m.memory(0xd800, 0xdbe7)
            self.video.append((vic[:0x11], vic[0x11] & 127, vic[0x15:], bytes(c & 15 for c in colours)))
        finally:
            m.cmd("bank ram")

    def sail(self):
        """Leave Port Royale and press fire on the twelfth navigation poll."""
        self.choose(5)
        m = self.m
        m.at_line(5100, *WAITS)
        assert m.line() == 5100
        m.at_line(12970, address=symbol(self.rom, "csys"))
        self.snapshot(len(self.stops))
        # Navigation also reads OSC3 through a pointer. A different byte can
        # trigger a sound effect which resets the IRQ frame counter at $982E.
        # Leave every other use of this general memory read untouched.
        assert m.memory(INDIRECT-2, INDIRECT-1) == b"\xb1\x61"
        m.sources["indirect"] = INDIRECT
        m.conditions["indirect"] = "(@ram:$61 == $1b) && (@ram:$62 == $d4) && (Y == $00)"
        self.tiles, self.map = self.chart()  # first read of the button
        self.at_sea = len(self.stops)
        self.countdowns = []
        self.video = []
        for skip, position in ((0, 0x5384), (3, 0x53a4), (5, 0x53e6)):
            m.until(BUTTON, skip=skip)
            self.position(position)
        self.check_video(0x39)
        m.set_register("a", 0x6f)
        line, text = self.stop(len(self.stops))
        assert line == 8090 and "MAR 8, 1660." in text and "CONTINUE TRAVELS" in text, text
        self.navigation_cycles = m.spent["active"]

    def reports(self):
        """Check that the merchant's transaction survives the voyage."""
        menu = self.stops[-1][2][0xcc00:0xcfe8]
        for choice, expected in enumerate((
                ("HAWKINS&S PARTY", "CREW: 40 MEN", "CANNON: 6", "GOLD: 2050 PCS",
                 "FOOD: 89 DAYS", "SLOOP"),
                ("PERSONAL STATUS:", "ENGLISH (LETTER OF MARQUE)", "AGE: 25 FINE HEALTH",
                 "WEALTH: 200 GOLD PCS.", "REPUTATION: PROMISING APPRENTICE"),
                ("SHIP&S LOG", "FEB 27-VISITED PORT ROYALE.", "... THE END ...")), 1):
            self.choose(choice)
            line, text = self.stop(len(self.stops))
            assert line == 8090 and "PRESS TRIGGER TO CONTINUE" in text, text
            assert all(item in text for item in expected), text
            self.choose(0)
            line, text = self.stop(len(self.stops))
            assert line == 8090 and self.stops[-1][2][0xcc00:0xcfe8] == menu, text
        self.choose(0)  # CONTINUE TRAVELS
        self.m.at_line(5100, *WAITS)
        line, _ = self.snapshot(len(self.stops))
        assert line == 5100
        for _, _, ram in self.stops[self.at_sea+3:]:
            assert ram[0x9f02:0x9f04] == b"\xe6\x53"
            assert ram[0x9613] == 0 and ram[0x960d] == 0
        self.report_cycles = self.m.spent["active"]

    def land(self):
        """Resume sailing, cross the chart boundary and go ashore."""
        m = self.m
        m.at_line(12970, address=symbol(self.rom, "csys"))
        m.water = None  # disabled and cleared while displaying the reports
        self.resumed = len(self.stops)
        reads, chart = self.chart()
        assert reads == self.tiles and chart == self.map
        self.position(0x53f1)
        self.check_video(0x99)
        pc, _ = m.until_any((BUTTON, TILE, NEWSTT))
        assert pc == BUTTON
        self.position(0x53fc)
        self.check_video(0x99)
        self.shore_tiles, self.shore = self.chart()
        for i in range(0, len(self.map), 44):
            assert self.shore[i:i+40] == self.map[i+4:i+44]
        self.position(0x5407, on_land=True)
        self.check_video(0x39)
        m.set_register("a", 0x6f)
        for choice, expected in ((7, ("MAR 10, 1660.", "SEARCH")),
                                 (0, ("AFTER THREE DAYS OF", "FRUITLESS DIGGING", "TREASURE HERE.")),
                                 (None, ("MAR 13, 1660.", "SEARCH"))):
            line, text = self.stop(len(self.stops))
            ram = self.stops[-1][2]
            assert line == 8090 and all(item in text for item in expected), text
            assert ram[0x9f02:0x9f04] == b"\x07\x54" and ram[0x9f0a] == 1
            assert ram[0x9613] == 0 and ram[0x960d] == 0
            if choice is not None:
                self.choose(choice)

    def sea_regions(self, step):
        """Predict the animation counter, map and adjacent 40-column screens."""
        resumed = step >= self.resumed
        frame = step - (self.resumed if resumed else self.at_sea)
        if frame < 0:
            return
        chart = self.shore if resumed and frame >= 2 else self.map
        if frame < 3:
            yield 0x960d, bytes([self.countdowns[frame + (3 if resumed else 0)]])
            yield 0x330, chart
        else:
            # Back in BASIC, the menu has reused $0400 and restored the vectors.
            yield 0x334, chart[4:0xd0]

        def view(data, offset):
            return b"".join(data[i:i+40] for i in range(offset, offset+25*44, 44))

        # $E400 retains the previous view after the chart shifts east.
        yield 0xe400, view(self.map, 91 if resumed else 90)
        if frame == 2:
            yield 0xcc00, view(chart, 88 if resumed else 91)

    def react(self, line, text):
        m = self.m
        if line == 1905:
            # Family name. Line 1900 flushes the keyboard queue: one key at a time.
            if not self.named:
                self.named = True
                m.type(b"HAWKINS\r")
            else:
                m.keys(b"\r")
            m.wait_frames(30)
            return
        # Window borders are single lower-case letters between the words.
        plain = re.sub(r"\s[b-g]\s", " ", re.sub(r"(?<![a-z])[a-g](?=[A-Z])", "", text))
        # e.g. "THE TREASURE FLEET ARRIVES AT RIO DE HACHA IN 1660; MR. HAWKINS?"
        question = re.search(r"(SILVER TRAIN|TREASURE FLEET) ARRIVES AT ([A-Z]+(?: [A-Z]+)*) IN (\d{4})", plain)
        if "TO BE MORE PRECISE" in text:
            if self.answer and not self.moved:
                self.moved = True
                if self.answer[1] == 2:
                    self.hold(DOWN, 8)
                    m.wait_frames(20)
        elif "YOUR NOTES AND REPLY" in text and question:
            # The copy protection: pick the month from the manual's table.
            self.answer, self.moved = self.force or DATES[question[1]][question[2].split()[0]], False
            self.question = " ".join(question.groups())
            for _ in range(self.answer[0] - 1):
                self.hold(DOWN, 8)
                m.wait_frames(20)
        elif "CONTINUE UNPROMISING CAREER" in text and not self.duel:
            # Losing the duel for command of the ship offers to start over or
            # to play on with a poor reputation. Take the latter.
            self.duel = True
            self.hold(DOWN, 8)
            m.wait_frames(20)
        else:
            self.answer = None
        if "GAME DISK SIDE 2" in text:
            m.attach(FOLDER / "PIRATES2.D64")
        if "GAME DISK SIDE 1" in text:
            m.attach(FOLDER / "PIRATES1.D64")
        if line in (1420, 2991):
            # After the duel and at story prompts, line 2991 first
            # waits for RELEASE. Joystick polling is already enabled
            # while the window is drawn. Press only in the next loop.
            m.at_line(2992, address=NEWSTT)
        self.fire()

    def fire(self):
        """Hold the trigger on every frame until the menu takes it.

        The game's interrupt handler stores the trigger state for one frame
        only and its BASIC loop looks at it now and then, so a short pulse
        is easily missed. The menu accepts the trigger by hiding the cursor;
        the trigger is released the same frame, before the next window reads it."""
        m = self.m
        self.settle()
        m.wait_frames(20)
        before = self.signature()[1]
        for _ in range(600):
            if (m.memory(ENABLED, ENABLED) == b"\0"          # the next scene is loading
                    or m.memory(CURSOR, CURSOR) == b"\0"      # the cursor is hidden
                    or self.signature()[1] != before):         # a new window is drawn
                return
            m.until(JOYSTICK, idle=True)
            m.set_register("a", FIRE)
        raise RuntimeError("fire had no effect")

    def hold(self, value, frames):
        for _ in range(frames):
            self.m.until(JOYSTICK, idle=True)
            self.m.set_register("a", value)
        self.m.until(JOYSTICK, idle=True)

    def settle(self):
        for _ in range(400):
            if self.m.memory(ENABLED, ENABLED) != b"\0":
                return
            self.m.wait_frames(30)
        raise RuntimeError("the game stopped reading the joystick")

    def signature(self):
        """Current BASIC line and text window, read between two frames."""
        m = self.m
        m.wait_frames(1)
        # The flashing marker of the highlighted line is not part of the state.
        return m.line(), m.memory(0xCC00, 0xCFC7).replace(b"#", b" ")

    def play(self, limit=30, verbose=True):
        m = self.m
        try:
            # The import screen and the eagle intro of side 1 end on SPACE.
            m.wait_frames(1500)
            m.keys(b" ")
            m.wait_frames(600)
            m.keys(b"  ")
            # Line 14070 chooses which file to load at $0400 from the low
            # bit of PEEK(162). Replay the clock byte in A at TAY, keeping
            # both the system clock and the entire loaded buffer intact.
            after_read = symbol(self.rom, "getcon") + 2
            out = m.at_line(14070, address=after_read)
            assert m.memory(0x14, 0x15) == b"\xa2\x00"
            m.sample("jiffy", after_read, out)
            for step in range(limit):
                line, text = self.stop(step)
                if verbose:
                    print(f"  {step:2} line {line} {text[:150]}", flush=True)
                if "IGNORANCE" in text:
                    raise RuntimeError(f"the copy protection was answered wrongly: "
                                       f"{self.question} with {self.answer}")
                if TOWN in text:
                    self.reached_town = True
                    self.arrival = step
                    self.arrival_cycles = m.spent["active"]
                    self.visit_town()
                    self.town_cycles = m.spent["active"]
                    self.sail()
                    self.reports()
                    self.land()
                    break
                if step and "WELCOME TO" in text and TITLE in text:
                    break       # a lost duel sends an unknown back to the title
                self.react(line, text)
            else:
                raise RuntimeError("the first town was not reached")
        finally:
            self.samples = m.samples
            m.close()


def ranges(differences):
    out = []
    for address in differences:
        if out and address == out[-1][1] + 1:
            out[-1][1] = address
        else:
            out.append([address, address])
    return out


def differing(left, right):
    """Addresses that differ and are not on the ignore list."""
    ignored = set()
    for lo, hi, _ in IGNORE:
        ignored.update(range(lo, hi + 1))
    return [a for a in range(0x10000) if left[a] != right[a] and a not in ignored]


def compare(limit=30):
    OUT.mkdir(parents=True, exist_ok=True)
    stock = Session("")
    stock.play(limit)
    assert stock.reached_town, "the stock machine did not reach the town: the driver went astray"
    native = Session("native", stock.samples)
    native.play(limit, verbose=False)
    assert native.reached_town, "the native machine did not reach the town where stock did"
    native.m.check_replay()
    assert len(stock.samples["indirect"]) == 14
    assert len(stock.stops) == len(native.stops), (len(stock.stops), len(native.stops))
    assert stock.at_sea == native.at_sea and stock.tiles == native.tiles
    assert stock.resumed == native.resumed and stock.shore_tiles == native.shore_tiles
    assert stock.video == native.video, "navigation: sprites, VIC settings or colours differ"
    for step, ((line, text, left), (other, right_text, right)) in enumerate(zip(stock.stops, native.stops)):
        assert line == other, (step, line, other)
        # Check both maps and IRQ counters independently. Only substitute
        # verified bytes in the comparison copy, never in the emulated machines.
        if step >= stock.at_sea:
            left = bytearray(left)
            for session, ram in ((stock, left), (native, right)):
                for start, data in session.sea_regions(step):
                    region = slice(start, start+len(data))
                    assert ram[region] == data, (session.name, step, hex(start))
                    left[region] = data
            text = window(left)
        if text != right_text:
            (OUT / "screens-diff.txt").write_text("\n".join(difflib.unified_diff(
                screen(left), screen(right), "stock", "native", lineterm="", n=0)))
            raise AssertionError(f"step {step}: the text windows differ, see {OUT / 'screens-diff.txt'}")
        # The conversion vectors point into the ROM: each machine must carry its own.
        assert left[3:7] == symbol("", "flpint").to_bytes(2, "little") + symbol("", "givayf").to_bytes(2, "little"), "ADRAY1/ADRAY2 trashed on stock"
        assert right[3:7] == symbol("native", "flpint").to_bytes(2, "little") + symbol("native", "givayf").to_bytes(2, "little"), "ADRAY1/ADRAY2 trashed on native"
        bad = differing(left, right)
        if bad:
            for name, ram in (("stock", left), ("native", right)):
                (OUT / f"{name}-{step}-screen.txt").write_text("\n".join(screen(ram)))
            raise AssertionError(f"step {step}: {len(bad)} unexpected RAM differences at "
                                 + " ".join(f"{lo:04x}-{hi:04x}" for lo, hi in ranges(bad)[:12]))
    assert stock.arrival == native.arrival
    active = [session.arrival_cycles for session in (stock, native)]
    counts = {key: len(values) for key, values in stock.samples.items()}
    town = re.search(r"[A-Z][A-Z ]+$", stock.stops[stock.arrival][1].split(" IS BUSTLING")[0].rstrip())[0]
    print(f"Pirates! (original two-disk release): {len(stock.stops)} stops checked "
          f"through departure from {town}, three reports, landing and SEARCH")
    screens = [s.stops[s.at_sea+2][2][0xcc00:0xcfe8] for s in (stock, native)]
    print(f"  {2*len(stock.tiles)+len(stock.shore_tiles)} verified KERNAL reads per machine; "
          f"{sum(a != b for a, b in zip(*screens))}/1000 initial map characters differ as predicted")
    print(f"  verified water animation counters: stock {stock.countdowns}, native {native.countdowns}")
    print(f"  replayed inputs: {counts.get('rnd', 0)} RND(0), {counts['jiffy']} PEEK(162), "
          f"{sum(counts.get(f'{address:04x}', 0) for address in OSC3)} direct and "
          f"{counts['indirect']} indirect SID oscillator reads")
    # From power-on to the town, without the frames the driver waits on purpose.
    # Most of it is the intro and loading from the emulated drive.
    print(f"  emulated time from power-on to the town: stock {active[0] / PAL_HZ:.2f}s  "
          f"native {active[1] / PAL_HZ:.2f}s  {active[0] / active[1]:.3f}x")
    total = [session.town_cycles for session in (stock, native)]
    print(f"  including visits in town: stock {total[0] / PAL_HZ:.2f}s  "
          f"native {total[1] / PAL_HZ:.2f}s  {total[0] / total[1]:.3f}x")
    total = [session.navigation_cycles for session in (stock, native)]
    print(f"  including navigation: stock {total[0] / PAL_HZ:.2f}s  "
          f"native {total[1] / PAL_HZ:.2f}s  {total[0] / total[1]:.3f}x")
    total = [session.report_cycles for session in (stock, native)]
    print(f"  including reports: stock {total[0] / PAL_HZ:.2f}s  "
          f"native {total[1] / PAL_HZ:.2f}s  {total[0] / total[1]:.3f}x")
    total = [session.m.spent["active"] for session in (stock, native)]
    print(f"  including landing and search: stock {total[0] / PAL_HZ:.2f}s  "
          f"native {total[1] / PAL_HZ:.2f}s  {total[0] / total[1]:.3f}x")


def attempt(limit):
    # Emulators on a busy machine are sometimes killed; the playthrough restarts.
    for _ in range(4):
        try:
            compare(limit)
            return
        except EOFError as error:
            print("VICE vanished, starting over:", error, flush=True)
    raise SystemExit("VICE kept dying")


if __name__ == "__main__":
    if not any((FOLDER / name).exists() for name in DISKS):
        print("skipped: put the original disk images " + ", ".join(DISKS)
              + " into " + str(FOLDER))
        sys.exit(0)
    for name, digest in DISKS.items():
        if not (FOLDER / name).is_file() or sha256((FOLDER / name).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Missing or unexpected disk image: {FOLDER / name}")
    attempt(int(sys.argv[1]) if len(sys.argv) > 1 else 30)
