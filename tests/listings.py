"""Type-in programs from books and magazines on both ROM pairs.

Every listing is tokenized, put on a disk and run with scripted answers
(by default `1` RETURN for INPUT and a space for GET). Compare screen,
program text, variables, arrays and strings at every stop. Report
matching BASIC errors separately. If a known clock- or hardware-dependent
listing differs, replay just those inputs and require matching state. In
p0151.bas the VIC-II sprite collision latch determines the next GET line,
so replay it from the outset and compare a fixed number of inputs.
For long-running programs without input, compare fixed NEWSTT checkpoints
in a second run. Keep these partial checks separate from normal stops.

usage: python3 tests/listings.py [fragment of a listing's name ...]
"""
from functools import cache
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from typing import NamedTuple
from urllib.request import urlopen

from games import display
from monitor import CycleLimit, Machine
from vice import symbol, workspace


# Repository archives, pinned by commit; the SHA-256 is of the tarball.
ARCHIVES = {
    "c64adventures": (
        "jacmoe/c64adventures", "5822bec20522d3168bb985b3dbe6c2f025484a02",
        "5565c9a3771f01c4a0ea36b4301be998ead6ff25a2f0fc1ef59c68341bd7897e",
        ("C64StepByStep", "C64ColorGraphics")),
    "c64-listings": (
        "C64-Mark/C64-Listings", "0ae8daf1d0c53ee3f4aa958179618f900052c1f5",
        "6d17262fe62ce1f5b4bc6523012af04d2b448910ef44c3abe0ae6fbaa9e87c7a",
        ("Input Magazine Vol 1", "Input Magazine Vol 2", "Programmer's Reference Guide")),
}
DEPS = Path(".deps/listings")
OUT = Path("build/listings")
BASELINE = Path("tests/listings-baseline.txt")
LIMIT = 20            # emulated seconds per machine and listing
QUESTIONS = 40        # answers at most
# The clock, the hardware random generator, the raster register and the SID's
# third oscillator make a listing timing dependent.
TIMING = re.compile(r"\bti\b|rnd\s*\(\s*[0.]\s*\)"
                    r"|peek\s*\(\s*(?:16[012]|5326[56]|54299|\w+\s*\+\s*27)\s*\)", re.I)
# RND(X) with an X that the listing never assigns is RND(0) as well.
NEVER_SET = r"rnd\s*\(\s*([a-z]\w*)\s*\)"
# RND(0) is recorded by the monitor itself. For the other inputs, stop
# immediately after the relevant hardware read, before BASIC uses it.
INPUTS = {
    "p0063.bas": {}, "p0064.bas": {},
    "39randomtest.bas": {}, "40randomgraphics.bas": {},
    "8reactiontester.bas": {"clock": True}, "p0074b.bas": {"clock": True},
    "p0176.bas": {"clock": True}, "p0195.bas": {"clock": True}, "p0232b.bas": {"clock": True},
    "p0151.bas": {"peek": 0xd01e},                    # VIC-II sprite collisions
    "p0171b.bas": {"peek": 0xd01e, "clock": True},
    "p203.bas": {"peek": 0xd41b}, "p205.bas": {"peek": 0xd41b},  # SID oscillator 3
}
LONG_RUNS = {
    "1lighthouse.bas": 1200, "15pinandstring.bas": 320, "p0108.bas": 330,
    "39randomtest.bas": 150, "p187.bas": 300,
    **dict.fromkeys(("10conversion.bas", "25taxrates.bas", "p0133.bas", "p0158.bas",
                     "p0176.bas", "p0181.bas", "p0195.bas", "p0232b.bas", "p0251.bas",
                     "p0344.bas", "p0361.bas", "p0386.bas", "p0411.bas"), 95),
    "p0048.bas": 95, "3sun.bas": 95, "5tookitoptimized.bas": 95,
    "2ship.bas": 320, "4toolkit.bas": 320, "16linemachine.bas": 200,
    "9rotate.bas": 240,
    **dict.fromkeys(("4shapes.bas", "5painting.bas", "6building.bas", "7translate.bas",
                     "8scale.bas", "10spacecraftsprite.bas"), 155),
    **dict.fromkeys(("11highresbasic.bas", "13parallellines.bas", "18screencolormap.bas",
                     "40randomgraphics.bas", "p0043.bas", "p0315.bas", "p0454.bas",
                     "p123.bas", "p167.bas", "p181.bas", "p208.bas"), 150),
}


class Result(NamedTuple):
    verdict: str
    detail: str
    coverage: str = ""


def fetch(name):
    """Download and unpack the archive once; return the folder."""
    repo, commit, digest, folders = ARCHIVES[name]
    folder = DEPS / name
    if not (folder / commit).exists():
        DEPS.mkdir(parents=True, exist_ok=True)
        tarball = DEPS / f"{name}-{commit}.tar.gz"
        if not tarball.exists():
            with urlopen(f"https://codeload.github.com/{repo}/tar.gz/{commit}", timeout=60) as response:
                tarball.write_bytes(response.read())
        assert sha256(tarball.read_bytes()).hexdigest() == digest, f"{name}: unexpected SHA-256"
        folder.mkdir(exist_ok=True)
        with tarfile.open(tarball) as archive:
            for member in archive.getmembers():
                parts = Path(member.name).parts[1:]
                if member.isfile() and parts and parts[0] in folders:
                    target = folder.joinpath(*parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.extractfile(member).read())
        (folder / commit).write_text(commit)
    listings = [path for top in folders for path in sorted((folder / top).rglob("*.bas"))]
    listings += [path for top in folders for path in sorted((folder / top).rglob("*.txt"))
                 if "README" not in path.name]
    return listings


def listings():
    return [(name, path) for name in ARCHIVES for path in fetch(name)]


@cache
def graphics():
    """Translate CBM prg Studio key names using the original C64 keyboard."""
    kernal = Path("build/kernal.bin").read_bytes()

    def keys(table):
        start = symbol("", table) - 0xe000
        return kernal[start:start + 64]

    codes = {"arrow left": 0x5f, "l": ord("L")}
    for modifier, table in (("sh", "mode2"), ("cm", "mode3")):
        for key, value in zip(keys("mode1"), keys(table)):
            if chr(key) in "ABCDEFGHIJKLMNOPQRSTUVWXYZ+-@*\\":
                name = {42: "asterisk", 92: "pound"}.get(key, chr(key).lower())
                codes[f"{modifier} {name}"] = value
    return codes


def normalize(text):
    """petcat accepts e.g. {$af*5} inside quotes and ~ for the PI token."""
    def replace(match):
        key, repeat = match.groups()
        if key not in graphics():
            return match[0]       # let petcat handle its own codes and errors
        return f"{{${graphics()[key]:02x}{repeat or ''}}}"

    text = text.lower().replace("£", "\\").replace("—", "-").replace("{pi}", "~")
    return re.sub(r"\{([^{}*\n]+)(\*\d+)?\}", replace, text).encode("ascii")


def disk(name, path, prg):
    """Tokenize the listing like the keyboard would and write it to a disk."""
    stem = re.sub(r"[^a-z0-9]+", "-", f"{name}-{path.parent.name}-{path.stem}".lower()).strip("-")
    source = normalize(path.read_text(encoding="utf-8"))
    prg = prg.with_name(stem + ".prg")      # one file per listing: workers run in parallel
    result = subprocess.run(["petcat", "-w2", "-o", prg], input=source, capture_output=True)
    if result.returncode or not prg.exists():
        raise ValueError(result.stderr.decode(errors="replace")[-200:])
    image = workspace / f"{stem}.d64"
    subprocess.run(["c1541", "-format", f"{stem[:16]},64", "d64", image, "-write", prg, "program"],
                   check=True, stdout=subprocess.DEVNULL)
    if path.parent.name == "2advanced" and b'load "m/l"' in source:
        # Eight Color Graphics examples LOAD their companion machine code.
        # The disk is in the same pinned book archive. Never write to it.
        helper = prg.with_suffix(".ml")
        subprocess.run(["c1541", path.parent / "disk.d64", "-read", "m/l", helper],
                       check=True, capture_output=True)
        assert sha256(helper.read_bytes()).hexdigest() == (
            "65ef88e5da93433a672f8687577a44e42b25141a9f76d17c97a9ac308e87b12e")
        subprocess.run(["c1541", image, "-write", helper, "m/l"], check=True, capture_output=True)
    return stem, image


def play(rom, image, stem, limit=LIMIT, samples=None, *, clock=False, peek=None,
         filename=None, steps=(), scan_rom=False):
    """Run until the next question or the end; answer; repeat. Return the stops."""
    # A previous run may have saved files. Start every run with a fresh disk.
    drive = image.with_suffix(".drive.d64")
    shutil.copyfile(image, drive)
    input_pc, get_pc = symbol(rom, "input"), symbol(rom, "get")
    end_pc, error_pc = symbol(rom, "endcon"), symbol(rom, "error")
    kinds = {input_pc: "input", get_pc: "get", end_pc: "end", error_pc: "error"}
    if filename == "p0123.bas":
        kinds[symbol(rom, "inputn")] = "input#"
    if filename in ("p0251.bas", "p0411.bas"):
        kinds[symbol(rom, "waiter")] = "wait"
    with Machine(rom, disk=drive, keybuf='load"*",8\\nrun\\n', limit=limit,
                 log=OUT / f"{stem}-{rom or 'stock'}.log") as machine:
        if clock:
            machine.sources["clock"] = 0xaf87  # PACKCLOCK, just after JSR RDTIM
            machine.registers["clock"] = ("a", "x", "y")
        if peek is not None or scan_rom:
            # LDA (POKER),Y has just read the matching byte into A.
            machine.sources["peek"] = symbol(rom, "getcon") + 2
        if peek is not None:
            machine.conditions["peek"] = f"(@ram:$14 == ${peek & 255:02x}) && (@ram:$15 == ${peek >> 8:02x})"
        if rom and samples is not None:
            machine.replay = {key: iter(values) for key, values in samples.items()}
        # A LOAD error before the RUN command is a harness failure.
        start = symbol(rom, "run")
        where, _ = machine.until_any((start, error_pc))
        if where != start:
            raise RuntimeError("BASIC error before RUN")
        # Include the VIC-II and colour RAM rather than the RAM behind I/O.
        machine.cmd("bank io")
        dump = OUT / f"{stem}-{rom or 'stock'}.bin"
        if steps:
            stops = milestones(machine, kinds, steps, dump)
            if scan_rom and machine.replay is None:
                # p0242 prints only the printable subset of the ROM it sees.
                data = bytes(int(a, 16) for a, in machine.samples["peek"])
                assert data == Path("build", rom, "basic.bin").read_bytes()[:170]
                text = bytes(x for x in data if 31 < x < 91).decode("ascii")
                assert display(stops[-1][2]).endswith(text)
        else:
            stops = questions(machine, kinds, dump, filename)
        if samples is not None:
            if rom:
                machine.check_replay()
            else:
                samples.update(machine.samples)
    return stops


def answer(filename, kind, line, index):
    if kind == "input#":
        # p0123 opens the keyboard as file 1. Enter a cricket score.
        return (b"A\r", b"7\r", b"6\r", b"4\r")[index % 4]
    if kind == "input":
        if filename == "p0061.bas":
            return b"3,4\r"  # both sides of the triangle
        if filename == "p0216.bas":
            # Sort three strings, then request the same range again.
            return {8: b"3\r", 14: (b"C\r", b"A\r", b"B\r")[index % 3], 16: b"1,3\r"}[line]
        if filename == "p0202.bas":
            return b"APPLE\r" if index == 0 else b"ORANGE\r"
        return b"1\r"
    if kind == "get" and filename == "p0133.bas":
        return bytes([ord("1") + index % 9])
    return b" "


def questions(machine, kinds, dump, filename):
    stops = []
    for i in range(QUESTIONS):
        try:
            where, out = machine.until_any(tuple(kinds))
        except CycleLimit:      # VICE is gone; compare what was collected
            stops.append(("limit", None, None))
            break
        ram = machine.dump(dump)
        kind = kinds[where]
        if kind == "error":
            # X holds the BASIC error number at the entry to ERROR.
            kind += ":" + re.search(r"\bX:([0-9a-f]{2})\b", out, re.I)[1].upper()
        line = int.from_bytes(ram[57:59], "little")
        stops.append((kind, line, ram))
        if kind not in ("input", "get", "input#", "wait"):
            break
        if kind == "wait":
            assert ram[0x14:0x16] == b"\xc6\x00"  # WAIT 198,1
        machine.keys(answer(filename, kind, line, i))
    return stops


def milestones(machine, kinds, steps, dump):
    """Compare progress by statement count, independent of emulated speed."""
    stops = []
    previous = 0
    for step in steps:
        if step == "csys":
            # p0460 writes a cassette file. Stop before it waits for RECORD.
            target, skip = symbol(machine.rom, "csys"), 0
        else:
            target, skip = symbol(machine.rom, "newstt"), step - previous - 1
        where, _ = machine.until_any((target, *kinds), skip=skip)
        if where != target:
            raise AssertionError(f"unexpected {kinds[where]} before checkpoint {step}")
        ram = machine.dump(dump)
        line = int.from_bytes(ram[57:59], "little")
        assert line < 64000 and (step != "csys" or line == 200), (step, line)
        stops.append((f"step:{step}", line, ram))
        previous = step
    return stops


def regions(ram):
    start, variables, arrays, end, heap = (
        int.from_bytes(ram[i:i + 2], "little") for i in range(43, 53, 2))
    # MEMSIZ can be lowered to reserve RAM (e.g. a character set at $3000).
    # Bytes above it are not BASIC strings and may still hold power-on noise.
    top = int.from_bytes(ram[55:57], "little")
    result = {
        "screen": ram[1024:2024],
        "text cursor": ram[0x7a:0x7c],
        "RND seed": ram[0x8b:0x90],
        "bitmap and charset": ram[0x2000:0x4000],
        "bank 1 graphics": ram[0x4000:0x4800] + ram[0x6000:0x8000],
        "machine code": ram[0xc000:0xd000],
        "colour": bytes(c & 15 for c in ram[0xd800:0xdbe8]),
        "sprites": ram[0x33c:0x400] + ram[0x7f8:0x800] + ram[0xd000:0xd011],
        # D011 bit 7 is the current raster line. DD00 bits 0..1 select
        # the video bank; the other bits belong to unrelated peripherals.
        "VIC-II": (bytes([ram[0xd011] & 127, ram[0xdd00] & 3]) + ram[0xd015:0xd019]
                   + ram[0xd01b:0xd01e] + ram[0xd020:0xd02f]),
        "pointers": ram[43:53] + ram[55:57],
        "program": ram[start:variables] if 0x801 <= start <= variables <= 0xA000 else b"",
        "variables": ram[variables:arrays] if variables <= arrays <= 0xA000 else b"",
        "arrays": ram[arrays:end] if arrays <= end <= 0xA000 else b"",
        "strings": ram[heap:top] if 0x801 <= heap <= top <= 0xA000 else b"",
    }
    return result


def timing_dependent(text):
    text = re.sub(r'"[^"\n]*"?|\brem\b.*', ' ', text, flags=re.I)
    if TIMING.search(text):
        return True
    for name in re.findall(NEVER_SET, text, re.I):
        if not re.search(r"(?<!\w)" + re.escape(name) + r"\s*(=|\bto\b)", text, re.I):
            return True            # e.g. rnd(x) where x was never assigned: RND(0)
    return False


def compare(text, stock, native, *, replayed=False):
    """The stock machine decides what is compared."""
    timed = False
    # Only a pair of completely silent runs can use NEWSTT checkpoints.
    # Once a listing has asked for input, both runs must reach the end,
    # a BASIC error or the same fixed number of questions.
    if stock == [("limit", None, None)] and stock == native:
        return Result("NOCHECK", "no question and no end within the time")
    if any(stops and stops[-1][0] == "limit" for stops in (stock, native)):
        return Result("DIFF", f"timeout; stops including limit: stock {len(stock)}, native {len(native)}")
    if [kind for kind, _, _ in stock] != [kind for kind, _, _ in native]:
        return Result("DIFF", "stock %s, native %s" % (" ".join(k for k, _, _ in stock)[:60],
                                                       " ".join(k for k, _, _ in native)[:60]))
    if not stock:
        return Result("NOCHECK", "no question and no end within the time")
    for number, ((kind, line, left), (_, other, right)) in enumerate(zip(stock, native)):
        if line != other:
            return Result("DIFF", f"stop {number} ({kind}): line {line} on stock, {other} on native")
        here, there = regions(left), regions(right)
        for region in here:
            if here[region] != there[region]:
                if not replayed and region != "program" and timing_dependent(text):
                    timed = True
                    continue
                where = next(i for i in range(max(len(here[region]), len(there[region])))
                             if here[region][i:i + 1] != there[region][i:i + 1])
                return Result("DIFF", f"stop {number} ({kind}, line {line}): {region} differs at offset {where}; "
                              f"screen stock: {display(left)[-90:]!r} native: {display(right)[-90:]!r}")
    kind, line, ram = stock[-1]
    verdict = "SAME_ERROR" if kind.startswith("error:") else "SAME"
    return Result("TIMING" if timed else verdict, display(ram).strip()[-70:],
                  f"{len(stock)} {kind}:{line}")


def replay(text, image, stem, filename):
    samples = {}
    limit = max(3 * LIMIT, LONG_RUNS.get(filename, 0))
    stock = play("", image, stem, limit, samples, filename=filename, **INPUTS[filename])
    native = play("native", image, stem, limit, samples, filename=filename, **INPUTS[filename])
    if not samples or any(stops[-1][0] == "limit" for stops in (stock, native)):
        return Result("DIFF", "missing hardware samples or incomplete replay")
    if filename == "p0151.bas" and any(
            len(stops) != QUESTIONS or any(k != "get" for k, _, _ in stops) for stops in (stock, native)):
        return Result("DIFF", f"expected {QUESTIONS} GETs on both machines")
    result = compare(text, stock, native, replayed=True)
    if result.verdict == "SAME":
        labels = {"rnd": "RND(0)", "clock": "RDTIM"}
        if "peek" in samples:
            labels["peek"] = f"PEEK ${INPUTS[filename]['peek']:04X}"
        counts = ", ".join(f"{labels[key]}: {len(values)}" for key, values in samples.items())
        return Result("REPLAY", f"matched stops: {len(stock)}; inputs: {counts}", result.coverage)
    return result


def partial(text, image, stem, filename):
    steps = (16, 128, 512, 2048)
    if filename in ("p0486.bas", "p0494.bas", "p0528.bas"):
        steps += (8192,)   # reach the game after copying the character set
    elif filename == "p0460.bas":
        steps = (16, 128, "csys")
    elif filename == "p0242.bas":
        steps = (16, 128, 512)
    options = dict(steps=steps, scan_rom=filename == "p0242.bas", clock=filename == "p0494.bas")
    samples = {}
    limit = 200 if filename == "3.first.bas" else 90
    stock = play("", image, stem, limit, samples, **options)
    if options["scan_rom"]:
        # First verify actual PEEK values and printed characters against each
        # ROM. Then feed stock bytes to native for the state comparison.
        play("native", image, stem, limit, **options)
    native = play("native", image, stem, limit, samples, **options)
    result = compare(text, stock, native, replayed=True)
    if result.verdict != "SAME":
        return result
    counts = ", ".join(f"{key}: {len(values)}" for key, values in samples.items())
    return Result("PARTIAL", counts, result.coverage)


def run(item):
    name, path = item
    text = path.read_text(errors="replace")
    try:
        stem, image = disk(name, path, workspace / "program.prg")
    except ValueError as error:
        return Result("SKIP", f"petcat: {str(error).strip()[-80:]}")
    try:
        if path.name in ("p0151.bas", "39randomtest.bas", "40randomgraphics.bas"):
            return replay(text, image, stem, path.name)
        limit = LONG_RUNS.get(path.name, LIMIT)
        stock = play("", image, stem, limit, filename=path.name)
        native = play("native", image, stem, limit, filename=path.name)
        # A run may finish just beyond the cut-off (e.g. p0016). Give the
        # slower run one more chance to reach the same end or input count.
        if (stock[-1][0] == "limit") != (native[-1][0] == "limit"):
            if stock[-1][0] == "limit":
                stock = play("", image, stem, 2 * limit, filename=path.name)
            else:
                native = play("native", image, stem, 2 * limit, filename=path.name)
        result = compare(text, stock, native)
        if result.verdict == "TIMING" and path.name in INPUTS:
            return replay(text, image, stem, path.name)
        if result.verdict == "NOCHECK":
            return partial(text, image, stem, path.name)
        return result
    except Exception as error:           # emulator died, monitor problem, ...
        return Result("ERROR", repr(error)[:150])


def coverage_errors(results, baseline):
    """Keep the set, stop count, last line and error number of each listing."""
    for key in sorted(baseline.keys() - results.keys()):
        yield f"{key}: missing listing"
    for key, result in sorted(results.items()):
        if result.verdict not in ("SAME", "SAME_ERROR", "PARTIAL", "REPLAY"):
            yield f"{key}: {result.verdict} {result.detail}"
        elif not result.coverage or result.coverage != baseline.get(key):
            yield f"{key}: expected {baseline.get(key)}, got {result.coverage}"


def main(wanted):
    def selected(key):
        return not wanted or any(part in key.split("/", 1)[1] for part in wanted)

    baseline = {}
    for line in BASELINE.read_text().splitlines():
        key, record = line.split(maxsplit=1)
        if key in baseline:
            raise ValueError(f"duplicate baseline entry: {key}")
        if selected(key):
            baseline[key] = record
    todo = [(name, path) for name, path in listings() if selected(f"{name}/{path.name}")]
    keys = [f"{name}/{path.name}" for name, path in todo]
    for part in wanted:
        if not any(part in path.name for _, path in todo):
            raise SystemExit(f"No matching listing: {part}")
    if not todo or len(keys) != len(set(keys)):
        raise SystemExit("empty or ambiguous listing selection")
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"{len(todo)} listings on stock and native ROM pairs, default {LIMIT} emulated seconds; "
          "double the limit on a one-sided timeout", flush=True)
    # Forked workers share the emulator settings and the build directory.
    with get_context("fork").Pool(8) as pool:
        results = dict(zip(keys, pool.map(run, todo, chunksize=1), strict=True))
    counts = {}
    for key, (verdict, detail, coverage) in sorted(results.items()):
        counts[verdict] = counts.get(verdict, 0) + 1
        if verdict == "REPLAY" or (verdict == "PARTIAL" and detail):
            print(f"{verdict:7} {key:35} {coverage} {detail}")
    print(", ".join(f"{count} {verdict}" for verdict, count in sorted(counts.items())))
    if not wanted:
        (OUT / "coverage.txt").write_text("".join(
            f"{key} {result.coverage}\n" for key, result in sorted(results.items())))
    errors = list(coverage_errors(results, baseline))
    if errors:
        raise SystemExit("\n".join(errors))
    total = sum(int(result.coverage.split()[0]) for result in results.values())
    print(f"{total} stops match across {len(todo)} listings, including "
          f"{counts.get('PARTIAL', 0)} partial runs and {counts.get('SAME_ERROR', 0)} up to BASIC errors")


if __name__ == "__main__":
    main(sys.argv[1:])
