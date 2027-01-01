"""Replay published C64 games on both PAL ROM pairs, with a real emulated 1541."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
from urllib.request import urlopen

from benchmark import PAL_HZ
from vice import cia_sample, environment, firmware, symbol, workspace


# Download only for the explicit test-games target. Keep the original media
# outside the repository and give each emulator a disposable disk.
SOURCES = {
    "sellit.txt": (
        "JOKUE2002/C64-Game/fd82f050b80ff725cea55f7cc6db884a813550b6/mainprogramc64.txt",
        "2bf2e3f72b6793ef78d30637f169117718119ad2b481cd357e53c48847f0397f"),
    "adventure.prg": (
        "omiq/basic-adventure/46a2206cd1304a0189978fb771e352914dbe8d66/build/adv1.prg",
        "1eca9712910759bbc65f979dacbae5bc332cba43ffa4203267a4ea4bd3757ea2"),
    "poker.bas": (
        "TS225/Basic-poker/d781c5dc4ea450e623e721817965c3b27984b16e/poker.bas",
        "71ea21654dedbecde2db27d745b85c56f989a0ff299ce3cff8c48053b5466d0c"),
    "lander64.bas": (
        "rosdec/lander64/7be513ccf04d21a3cd9bd06f866835e8217542a8/contest/lander64.bas",
        "8181a1efbb7ee41b66b3f980d8411cbe6343cf01df30a19bff60436463dd640a"),
    "blackjack.d64": (
        "carloBarazzetta/CARD_Games_C64/7f116c2ace5b73d2c87d2746522c76ec93cfc427/BlackJack.D64",
        "ccd0e26c9c1bf2296d534d56ce80e70270199b3306fcc78e120e6936145e4930"),
    "briscola.d64": (
        "carloBarazzetta/CARD_Games_C64/7f116c2ace5b73d2c87d2746522c76ec93cfc427/Briscola.D64",
        "3491a51ea347825fc2a5ca74415e1f957ce5ff14980260adf2874cf3efe5e3c0"),
}


def source_file(name):
    """Verify the pinned input on both fresh downloads and cache hits."""
    source = Path(".deps/games", name)
    path, digest = SOURCES[name]
    cached = source.exists()
    if cached:
        data = source.read_bytes()
    else:
        with urlopen("https://raw.githubusercontent.com/" + path, timeout=30) as response:
            data = response.read()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{name}: unexpected SHA-256")
    if not cached:
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(data)
    return source


# petcat writes unshifted PETSCII letters from lower-case ASCII. Listings
# with shifted BASIC abbreviations can opt out by registering bytes instead.
CONVERTERS = {}


def program(name):
    source = source_file(name)
    if source.suffix == ".prg":
        return source
    data = CONVERTERS.get(name, bytes.lower)(source.read_bytes())
    prg = workspace / (source.stem + ".prg")
    subprocess.run(["petcat", "-w2", "-o", prg], input=data, check=True)
    return prg


def disk_image(name):
    if name.endswith(".d64"):
        return source_file(name)
    prg = program(name)
    source = Path(name)
    disk = workspace / (source.stem + ".d64")
    subprocess.run(["c1541", "-format", "games,64", "d64", disk, "-write", prg, source.stem],
                   check=True, stdout=subprocess.DEVNULL)
    return disk


@dataclass(frozen=True)
class Step:
    routine: str
    line: int
    keys: str = ""
    text: str = ""
    skip: int = 0
    random_calls: int = 0
    # Raw monitor commands executed at this stop after the dump, on both
    # machines: refer to RAM or I/O only, never to ROM addresses.
    commands: tuple = ()
    # Stop only when BASIC line `line` is current, instead of counting hits.
    at_line: bool = False
    # Joystick input for a BASIC PEEK: (port, pressed bits).
    joystick: tuple = ()


def stick(line, port, buttons, text=""):
    """Supply active-low joystick bits at the result of a specific PEEK."""
    assert port in (1, 2) and 0 <= buttons < 32
    return Step("getcon", line, text=text, at_line=True, joystick=(port, buttons))


def sellit():
    yield Step("get", 51, "N", "(N)EUES SPIEL")
    # Order two Audi Quattros and one Audi 80. Wrap to the Buy command.
    for key in " ++D+AA":
        yield Step("get", 300, key)
    yield Step("get", 300, " ", "AUDI QUATTRO $ 20000 2 AUDI 80 $ 18000 1")
    # Switch to the sale price menu and change the multiplier.
    for key in "DDD DD ":
        yield Step("get", 300, key, "KONTO: 942000")
    yield Step("get", 300, text="PREIS-MULTIPLIKATOR: 150%")


def adventure():
    # Let the entire 1000-cell intro and its colours render, including
    # the 2000 GETs that poll for an early exit.
    yield Step("get", 71, " ", "PRESS A KEY", skip=2000)
    yield Step("get", 257, " ", "MURDER HOUSE")
    for command, response in [
        ("S", ""), ("USE MATCHES", "FURNACE ROARS"), ("E", ""),
        ("GET KEY", "GOT THE KEY"), ("I", "KEY"), ("W", ""), ("S", ""),
        ("USE KEY", "DOOR HAS UNLOCKED"), ("S", "CONGRATULATIONS"),
    ]:
        yield Step("input", 27, command + "\r", "WHAT NOW?")
        if response:
            yield Step("get", 71, " ", response)
    yield Step("input", 27, "Q\r", "WHAT NOW?")
    yield Step("endcon", 330, text="GOODBYE!")


def poker():
    for bet, hold in [(5, "1 3"), (10, "2 4 5"), (7, "1"), (9, "1 2 3 4 5"), (15, "3 5")]:
        yield Step("input", 210, f"{bet}\r", "ENTER YOUR BET")
        yield Step("input", 300, hold + "\r", "HOLD WHICH CARDS")
        yield Step("get", 600, "X" if bet == 15 else " ", "X QUITS")
    yield Step("endcon", 610, text="THANKS FOR PLAYING")


def lander():
    # No thrust. Inspect the flight at three calls to SYS 59903.
    yield Step("csys", 1910)
    yield Step("csys", 1910, skip=19)
    yield Step("csys", 1910, skip=19)
    yield Step("endcon", 2200, text="CRASHED")


def landing(brake):
    # Line 2700 enables two sprites. The game writes only the first pointer
    # ($07F8). Give $07F9 a known power-on value before either sprite is used.
    initial = 0x80 if brake else 0x01

    def fly():
        yield Step("newstt", 1000, at_line=True, commands=(f"> 07f9 {initial:02x}",))
        # Drift left to the pad, cancel horizontal speed, then optionally
        # fire the engine for eleven turns to land below the speed limit.
        for turn in range(1, 66 if brake else 58):
            buttons = {1: 4, 49: 8}.get(turn, 0)
            if brake and 51 <= turn <= 61:
                buttons = 1
            yield stick(1210, 2, buttons)
        if brake:
            yield Step("csys", 1910)
            yield Step("for", 4400, text="YOU WIN. PREPARE FOR NEXT LEVEL", at_line=True)
            yield Step("csys", 1910)
        else:
            yield Step("endcon", 4500, text="TOO FAST")

    for states in compare("lander64.bas", fly):
        assert states[0][0x7f9] == 0
        for ram in states[1:]:
            assert ram[0x7f9] == initial and ram[0xd015] == 3
        assert sum(ram[0x7f8] == 14 for ram in states) == (11 if brake else 0)
        if brake:
            assert states[-2][0xd000:0xd002] == bytes((126, 208))
            assert states[-1][0xd000:0xd002] == bytes((150, 50))
            assert states[-1][1024:2024] != states[1][1024:2024]
        else:
            assert states[-1][0xd000:0xd002] == bytes((126, 209))


def blackjack():
    # The original multi-file loader installs the CARD extension at $C08A.
    yield Step("get", 200, "I", "PER GIOCARE", random_calls=400)
    yield Step("get", 450, " ", "ISTRUZIONI:")
    yield Step("inlin", 520, "1\r", "QUANTI GIOCATORI")
    yield Step("inlin", 570, "SAM\r", "NOME")
    yield Step("get", 610, "S", "TUTTO O.K.")
    yield Step("inlin", 640, "100\r", "QUANTI SOLDI")
    yield Step("get", 670, "S", "TUTTO O.K.")
    yield Step("inlin", 730, "10\r", "QUANTO PUNTI")
    yield Step("get", 770, "S", "TUTTO O.K.")
    yield Step("get", 1120, "B", "BASTA", random_calls=40)
    yield Step("get", 1300, text="RISULTATO")


def briscola():
    yield Step("get", 200, "G", "PER GIOCARE", random_calls=400)
    yield Step("inlin", 504, "SAM\r", "COME TI CHIAMI")
    for turn, key in enumerate("123" * 6 + "12"):
        yield Step("get", 20010, key, "TOCCA A TE", random_calls=0 if turn else 40)
    yield Step("get", 1430, "N", "UN'ALTRA SFIDA")
    yield Step("endcon", 1450, text="CIAO")


def keyboard(keys, loop):
    # Feed the actual KERNAL queue at GET / INPUT, without any host timing.
    # For long commands wait until the line editor has consumed ten bytes.
    while keys:
        chunk, keys = keys[:10], keys[10:]
        yield "> 0277 " + chunk.encode("ascii").hex(" ")
        yield f"> 00c6 {len(chunk):02x}"
        if keys:
            yield f"break {loop:04x}"
            yield "ignore 1 $a"
            yield "x"
            yield "delete 1"


def replay(rom, image, steps, samples=None, boot=None, limit=183):
    """Play until `limit` emulated seconds after power-on (PAL), about ten
    times faster on the host. Loading and intros count."""
    disk = workspace / "drive.d64"
    shutil.copyfile(image, disk)
    script = workspace / "game.mon"
    commands = ["delete 1"]
    card_game = image.stem in ("blackjack", "briscola")
    if card_game:
        # Exclude the loader and its three additional disk transfers.
        commands.append("until c08a")
    commands.append("stopwatch reset")
    loop = symbol(rom, "loop3")
    rnd = cia_sample(rom)
    reads = iter(samples or ())
    dumps = []
    for number, step in enumerate(steps):
        # RND(0) samples four CIA bytes. Record them on stock ROMs, then
        # replay just these inputs before normalisation, not the result.
        # Also play once on native ROMs with the actual emulated timers.
        if not rom or samples is not None:
            for _ in range(step.random_calls):
                commands.append(f"until {rnd:04x}")
                commands.append("m 0062 0065" if not rom else "> 0062 " + next(reads))
        pc = symbol(rom, step.routine)
        if step.joystick:
            pc += 2  # after LDA (POKER),Y and before TAY
        if step.at_line:
            commands += [f"break {pc:04x} if (@ram:$39 == ${step.line & 255:02x}) "
                         f"&& (@ram:$3a == ${step.line >> 8:02x})", "x", "delete 1"]
        elif step.skip:
            commands += [f"break {pc:04x}", f"ignore 1 ${step.skip:x}", "x", "delete 1"]
        else:
            commands.append(f"until {pc:04x}")
        dump = workspace / f"{rom}-{number}.bin"
        dump.unlink(missing_ok=True)
        dumps.append(dump)
        commands += ["stopwatch", f'bsave "{dump}" 0 0000 ffff']
        if step.joystick:
            commands.append(f"r a = ${255 - step.joystick[1]:02x}")
        commands.extend(keyboard(step.keys, loop))
        commands.extend(step.commands)
    script.write_text("\n".join(commands + ["quit", ""]))
    # Sell It's character set at $3000-$3fff overlaps its arrays at the
    # default load address. Move the BASIC start on both machines.
    prefix = "poke44,64:poke16384,0:new\\n" if image.stem == "sellit" else ""
    # The default random power-on bits can change even an unused sprite
    # pointer in Lander64 (#8). Keep comparing both pointers at every stop.
    args = ["x64sc", "-default", "-pal", "-raminitrandomchance", "0",
            *firmware(rom), "-console", "-nativemonitor",
            "+sound", "-warp", "-drive8truedrive", "+trapdevice8", "-8", disk,
            "-limitcycles", str(int(limit * PAL_HZ)), "-initbreak", hex(symbol(rom, "run")),
            "-moncommands", script, "-keybuf", prefix + (boot or 'load"*",8\\nrun\\n')]
    for attempt in range(3):
        proc = subprocess.run(args, env=environment(), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=max(90, limit))
        output = proc.stdout.decode(errors="replace")
        if not proc.returncode or "cycle limit" in output:
            break
        # Once in a few hundred starts VICE is killed or dies before printing
        # anything; such a run is simply repeated.
        print(f"{image.name} {rom or 'stock'}: VICE exited with code {proc.returncode}, "
              f"{'retrying' if attempt < 2 else 'giving up'}", flush=True)
    cycles = [int(x) for x in re.findall(r"Stopwatch:\s+(\d+)", output)]
    if proc.returncode or len(cycles) != len(steps) or "ERROR --" in output:
        Path("build/game.log").write_text(output)
        reason = f"after {limit} emulated seconds " if "cycle limit" in output else ""
        raise RuntimeError(f"{image.name} {rom or 'stock'} (exit code {proc.returncode}) "
                           f"stopped {reason}at step {len(cycles)}; see build/game.log")
    snapshots = [dump.read_bytes() for dump in dumps]
    for step, ram in zip(steps, snapshots):
        line = int.from_bytes(ram[57:59], "little")
        screen = display(ram)
        assert line == step.line and step.text in screen, (rom, step, line, screen)
        if step.joystick:
            port, _ = step.joystick
            assert int.from_bytes(ram[0x14:0x16], "little") == 0xdc02 - port, (rom, step)
    if image.stem == "blackjack":
        assert re.search(r"SAM (VINTO 110|PERSO 90)", display(ram)), display(ram)
    if image.stem == "briscola":
        player, computer = scores(ram)
        assert player + computer == 120, (player, computer)
    recorded = re.findall(r"^>C:0062\s+([0-9a-f]{2}(?: [0-9a-f]{2}){3})", output, re.M | re.I)
    if not rom:
        assert len(recorded) == sum(step.random_calls for step in steps)
    return cycles[-1], snapshots, recorded


def display(ram, base=0x400):
    codes = (c & 127 for c in ram[base:base+1000])
    return " ".join("".join(chr(c+64 if c < 32 else c) for c in codes).split())


def scores(ram):
    # Briscola clears the screen before the rematch prompt. Read the
    # two nonnegative BASIC numbers PG and PC from the scalar table.
    start = int.from_bytes(ram[45:47], "little")
    end = int.from_bytes(ram[47:49], "little")
    table = {ram[i:i+2]: ram[i+2:i+7] for i in range(start, end, 7)}
    for name in (b"PG", b"PC"):
        value = table[name]
        mantissa = int.from_bytes(value[1:], "big")
        assert mantissa < 2**31 or not value[0]
        score = (mantissa + 2**31) * 2**(value[0] - 160) if value[0] else 0
        assert int(score) == score
        yield int(score)


def state(ram, name):
    start, variables, arrays, end, heap = (
        int.from_bytes(ram[i:i+2], "little") for i in range(43, 53, 2))
    assert 0x801 <= start < variables <= arrays <= end <= heap <= 0xa000
    regions = {
        "screen": ram[1024:2024],
        "colour": bytes(c & 15 for c in ram[0xd800:0xdbe8] + ram[0xd020:0xd022]),
        "pointers": ram[43:53],
        "program": ram[start:variables],
        "variables": ram[variables:arrays],
        "arrays": ram[arrays:end],
        "strings": ram[heap:0xa000],
    }
    playing_shop = name == "sellit.txt" and int.from_bytes(ram[57:59], "little") == 300
    if name == "lander64.bas" or playing_shop:
        regions["sprites"] = ram[832:960] + ram[2040:2042] + ram[0xd000:0xd004]
    if name == "lander64.bas":
        regions["sprite control"] = ram[0xd010:0xd011] + ram[0xd015:0xd016] + bytes(
            c & 15 for c in ram[0xd027:0xd029])
        regions["RND seed"] = ram[0x8b:0x90]
    if playing_shop:
        regions["charset"] = ram[0x3000:0x4000]
    if name in ("blackjack.d64", "briscola.d64"):
        regions["card symbols"] = ram[0x800:0x1000]
        regions["RND seed"] = ram[0x8b:0x90]
    return regions


def compare(name, scenario, boot=None, limit=183):
    image = disk_image(name)
    steps = list(scenario())
    stock, expected, samples = replay("", image, steps, boot=boot, limit=limit)
    if samples:
        replay("native", image, steps, boot=boot, limit=limit)
    native, actual, _ = replay("native", image, steps, samples, boot=boot, limit=limit)
    for step, ref, test in zip(steps, expected, actual):
        left, right = state(ref, name), state(test, name)
        for region in left:
            if left[region] != right[region]:
                # Keep both machines for later inspection.
                Path("build/game-stock.bin").write_bytes(ref)
                Path("build/game-native.bin").write_bytes(test)
                where = [i for i in range(len(left[region]))
                         if left[region][i:i + 1] != right[region][i:i + 1]][:8]
                raise AssertionError(f"{name} step {step}: {region} differs at offsets {where}; "
                                     f"dumps in build/game-{{stock,native}}.bin; "
                                     f"native screen: {display(test)[:160]}")
    detail = f"  {len(samples)} CIA samples replayed" if samples else ""
    if name == "briscola.d64":
        detail += "  score " + ":".join(map(str, scores(actual[-1])))
    print(f"{name:16} {len(steps):3} checks  {stock/PAL_HZ:8.3f}s  {native/PAL_HZ:8.3f}s  "
          f"{stock/native:.3f}x{detail}")
    return expected, actual


if __name__ == "__main__":
    print("PAL, VICE x64sc:             stock     native    speed")
    for name, scenario in [("sellit.txt", sellit), ("adventure.prg", adventure),
                           ("poker.bas", poker), ("lander64.bas", lander),
                           ("blackjack.d64", blackjack), ("briscola.d64", briscola)]:
        compare(name, scenario)
    landing(brake=False)
    landing(brake=True)
