"""Type-in programs from books and magazines on both ROM pairs.

Every listing is tokenized, put on a disk and run with one generic sequence
of answers: `1` RETURN for INPUT and a space for GET. Compare screen,
program text, variables, arrays and strings at every common stop. Report
matching BASIC errors separately. If a known clock- or hardware-dependent
listing differs, replay just those inputs and require matching state. In
p0151.bas the VIC-II sprite collision latch determines the next GET line,
so replay it from the outset and compare a fixed number of inputs.

usage: python3 tests/listings.py [fragment of a listing's name ...]
"""
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import re
import subprocess
import sys
import tarfile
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
LIMIT = 20            # emulated seconds per machine and listing
QUESTIONS = 40        # answers at most
# The clock, the hardware random generator, the raster register and the SID's
# third oscillator make a listing timing dependent.
TIMING = re.compile(r"\bti\b|rnd\s*\(\s*[0.]\s*\)"
                    r"|peek\s*\(\s*(?:16[012]|5326[56]|54299|\w+\s*\+\s*27)\s*\)", re.I)
# RND(X) with an X that the listing never assigns is RND(0) as well.
NEVER_SET = r"rnd\s*\(\s*([a-z]\w*)\s*\)"
REGIONS = ("screen", "pointers", "program", "variables", "arrays", "strings")
# RND(0) is recorded by the monitor itself. For the other inputs, stop
# immediately after the relevant hardware read, before BASIC uses it.
INPUTS = {
    "p0063.bas": {}, "p0064.bas": {},
    "8reactiontester.bas": {"clock": True},
    "p0151.bas": {"peek": 0xd01e},                    # VIC-II sprite collisions
    "p0171b.bas": {"peek": 0xd01e, "clock": True},
    "p203.bas": {"peek": 0xd41b}, "p205.bas": {"peek": 0xd41b},  # SID oscillator 3
}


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


def disk(name, path, prg):
    """Tokenize the listing like the keyboard would and write it to a disk."""
    stem = re.sub(r"[^a-z0-9]+", "-", f"{name}-{path.parent.name}-{path.stem}".lower()).strip("-")
    source = path.read_bytes().replace(b"\r\n", b"\n").lower()
    prg = prg.with_name(stem + ".prg")      # one file per listing: workers run in parallel
    result = subprocess.run(["petcat", "-w2", "-o", prg], input=source, capture_output=True)
    if result.returncode or not prg.exists():
        raise ValueError(result.stderr.decode(errors="replace")[-200:])
    image = workspace / f"{stem}.d64"
    subprocess.run(["c1541", "-format", f"{stem[:16]},64", "d64", image, "-write", prg, "program"],
                   check=True, stdout=subprocess.DEVNULL)
    return stem, image


def play(rom, image, stem, limit=LIMIT, samples=None, *, clock=False, peek=None):
    """Run until the next question or the end; answer; repeat. Return the stops."""
    machine = Machine(rom, disk=image, keybuf='load"*",8\\nrun\\n', limit=limit,
                      log=OUT / f"{stem}-{rom or 'stock'}.log")
    input_pc, get_pc = symbol(rom, "input"), symbol(rom, "get")
    end_pc, error_pc = symbol(rom, "endcon"), symbol(rom, "error")
    kinds = {input_pc: "input", get_pc: "get", end_pc: "end", error_pc: "error"}
    stops = []
    try:
        if clock:
            machine.sources["clock"] = 0xaf87  # PACKCLOCK, just after JSR RDTIM
            machine.registers["clock"] = ("a", "x", "y")
        if peek is not None:
            # LDA (POKER),Y has just read the matching byte into A.
            machine.sources["peek"] = symbol(rom, "getcon") + 2
            machine.conditions["peek"] = f"(@ram:$14 == ${peek & 255:02x}) && (@ram:$15 == ${peek >> 8:02x})"
        if rom and samples is not None:
            machine.replay = {key: iter(values) for key, values in samples.items()}
        for _ in range(QUESTIONS):
            dump = OUT / f"{stem}-{rom or 'stock'}.bin"
            try:
                where, out = machine.until_any((input_pc, get_pc, end_pc, error_pc))
            except CycleLimit:      # VICE is gone; compare what was collected
                stops.append(("limit", None, None))
                break
            ram = machine.dump(dump)
            kind = kinds[where]
            if where == error_pc:
                # X holds the BASIC error number at the entry to ERROR.
                kind += ":" + re.search(r"\bX:([0-9a-f]{2})\b", out, re.I)[1]
            stops.append((kind, int.from_bytes(ram[57:59], "little"), ram))
            if kind not in ("input", "get"):
                break
            machine.keys(b"1\r" if kind == "input" else b" ")
        if samples is not None:
            if rom:
                machine.check_replay()
            else:
                samples.update(machine.samples)
    finally:
        machine.close()
    return stops


def regions(ram):
    start, variables, arrays, end, heap = (
        int.from_bytes(ram[i:i + 2], "little") for i in range(43, 53, 2))
    # MEMSIZ can be lowered to reserve RAM (e.g. a character set at $3000).
    # Bytes above it are not BASIC strings and may still hold power-on noise.
    top = int.from_bytes(ram[55:57], "little")
    return {
        "screen": ram[1024:2024],
        "pointers": ram[43:53] + ram[55:57],
        "program": ram[start:variables] if 0x801 <= start <= variables <= 0xA000 else b"",
        "variables": ram[variables:arrays] if variables <= arrays <= 0xA000 else b"",
        "arrays": ram[arrays:end] if arrays <= end <= 0xA000 else b"",
        "strings": ram[heap:top] if 0x801 <= heap <= top <= 0xA000 else b"",
    }


def timing_dependent(text):
    text = re.sub(r'"[^"\n]*"?|\brem\b.*', ' ', text, flags=re.I)
    if TIMING.search(text):
        return True
    for name in re.findall(NEVER_SET, text, re.I):
        if not re.search(r"(?<!\w)" + re.escape(name) + r"\s*(=|\bto\b)", text, re.I):
            return True            # e.g. rnd(x) where x was never assigned: RND(0)
    return False


def compare(text, stock, native, *, replayed=False):
    """Return (verdict, detail). The stock machine decides what is compared."""
    timed = False
    # A program that never ends asks as many questions as fit into the time:
    # the faster machine gets further. Compare the questions both reached.
    # Never discard an END or error seen on just one machine.
    if stock and native and stock[-1][0] == native[-1][0] == "limit":
        count = min(len(stock), len(native)) - 1
        stock, native = stock[:count], native[:count]
    if [kind for kind, _, _ in stock] != [kind for kind, _, _ in native]:
        return "DIFF", "stock %s, native %s" % (" ".join(k for k, _, _ in stock)[:60],
                                                " ".join(k for k, _, _ in native)[:60])
    if not stock:
        return "NOCHECK", "no question and no end within the time"
    for number, ((kind, line, left), (_, other, right)) in enumerate(zip(stock, native)):
        if line != other:
            return "DIFF", f"stop {number} ({kind}): line {line} on stock, {other} on native"
        here, there = regions(left), regions(right)
        for region in REGIONS:
            if here[region] != there[region]:
                if not replayed and region != "program" and timing_dependent(text):
                    timed = True
                    continue
                where = next(i for i in range(max(len(here[region]), len(there[region])))
                             if here[region][i:i + 1] != there[region][i:i + 1])
                return "DIFF", (f"stop {number} ({kind}, line {line}): {region} differs at offset {where}; "
                                f"screen stock: {display(left)[-90:]!r} native: {display(right)[-90:]!r}")
    verdict = "SAME_ERROR" if stock[-1][0].startswith("error:") else "SAME"
    return ("TIMING" if timed else verdict), display(stock[-1][2]).strip()[-70:]


def replay(text, image, stem, filename):
    samples = {}
    stock = play("", image, stem, 3 * LIMIT, samples, **INPUTS[filename])
    native = play("native", image, stem, 3 * LIMIT, samples, **INPUTS[filename])
    if not samples or any(stops[-1][0] == "limit" for stops in (stock, native)):
        return "DIFF", "missing hardware samples or incomplete replay"
    if filename == "p0151.bas" and any(
            len(stops) != QUESTIONS or any(k != "get" for k, _, _ in stops) for stops in (stock, native)):
        return "DIFF", f"expected {QUESTIONS} GETs on both machines"
    verdict, detail = compare(text, stock, native, replayed=True)
    if verdict == "SAME":
        labels = {"rnd": "RND(0)", "clock": "RDTIM"}
        if "peek" in samples:
            labels["peek"] = f"PEEK ${INPUTS[filename]['peek']:04X}"
        counts = ", ".join(f"{labels[key]}: {len(values)}" for key, values in samples.items())
        return "REPLAY", f"matched stops: {len(stock)}; inputs: {counts}"
    return verdict, detail


def run(item):
    name, path = item
    text = path.read_text(errors="replace")
    try:
        stem, image = disk(name, path, workspace / "program.prg")
    except ValueError as error:
        return name, path.name, "SKIP", f"petcat: {str(error).strip()[-80:]}"
    try:
        if name == "c64-listings" and path.name == "p0151.bas":
            return name, path.name, *replay(text, image, stem, path.name)
        stock, native = play("", image, stem), play("native", image, stem)
        # A run may finish just beyond the cut-off (e.g. p0016). Give the
        # slower run one more chance to reach the same end or input count.
        if (stock[-1][0] == "limit") != (native[-1][0] == "limit"):
            if stock[-1][0] == "limit":
                stock = play("", image, stem, 2 * LIMIT)
            else:
                native = play("native", image, stem, 2 * LIMIT)
        verdict, detail = compare(text, stock, native)
        if verdict == "TIMING" and path.name in INPUTS:
            verdict, detail = replay(text, image, stem, path.name)
    except Exception as error:           # emulator died, monitor problem, ...
        return name, path.name, "ERROR", repr(error)[:150]
    return name, path.name, verdict, detail


if __name__ == "__main__":
    wanted = sys.argv[1:]
    todo = [item for item in listings() if not wanted or any(part in item[1].name for part in wanted)]
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"{len(todo)} listings on stock and native ROM pairs, {LIMIT} s per run, "
          f"{2 * LIMIT} s on a one-sided timeout retry", flush=True)
    # Forked workers share the emulator settings and the build directory.
    with get_context("fork").Pool(8) as pool:
        results = pool.map(run, todo, chunksize=1)
    counts = {}
    for name, listing, verdict, detail in sorted(results):
        counts[verdict] = counts.get(verdict, 0) + 1
        if verdict not in ("SAME", "SAME_ERROR", "NOCHECK", "SKIP"):
            print(f"{verdict:7} {name}/{listing:24} {detail}")
    same, timing = counts.get("SAME", 0), counts.get("TIMING", 0)
    print(", ".join(f"{count} {verdict}" for verdict, count in sorted(counts.items())))
    print(f"{same} matched at the common stops, {counts.get('REPLAY', 0)} matched with replay, "
          f"{counts.get('SAME_ERROR', 0)} matched up to a BASIC error, "
          f"{timing} timing-dependent ones matched only the stops, {counts.get('SKIP', 0)} could not be "
          f"tokenized, {counts.get('NOCHECK', 0)} had no common stops within the time limit")
    sys.exit(1 if counts.get("DIFF") or counts.get("ERROR") else 0)
