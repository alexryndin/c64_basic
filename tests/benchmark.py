"""Time identical BASIC programs on stock and native PAL C64s in VICE."""
import json
from pathlib import Path
import re
import subprocess
import sys

from vice import environment, firmware, symbol, workspace


PAL_HZ = 985248
LITERALS = {f"X={value}": f"X=[{value:X}]" for value in (0, 1, 255, 49152, 65535)}
LOOPS = [
    ("", ""), ("", "S=S+I"), ("", "S=S+1"), ("A=3:B=2", "X=A+B"),
    ("A=3:B=2", "X=A-B"), ("A=3:B=2", "X=A*B"), ("A=1.23:B=4.56", "X=A*B"),
    ("A=1:B=3", "X=A/B"), ("A=1", "X=A-A"), ("A=123.75", "X=INT(A)"),
    ("A=1", "X=EXP(A)"), ("A=2", "X=SQR(A)"), ("A=1", "X=SIN(A)"),
    ("", "PRINT I;"), ("", 'PRINT "A";'), ("", "POKE 1024,65"),
    ("A=1024:B=65", "POKE A,B"), ("A=123.75", "A$=STR$(A)"),
    ("A=3", "X=A"), ("DIM A(1000)", "A(I)=I"),
    ("A=4", "X=LOG(A)"), ("A=1", "X=ATN(A)"), ("A=1024", "X=PEEK(A)"),
    ("A%=1", "X%=A%+1"), ('A$="HELLO"', "B$=A$+A$"), ('A$="123.75"', "X=VAL(A$)"),
    ("DIM A$(100)", "X=FRE(0)"),
]


def programs():
    for setup, statement in LOOPS:
        parts = (setup, "FOR I=1 TO 1000", statement, "NEXT")
        yield setup, statement or "FOR/NEXT", "10 " + ":".join(filter(None, parts))
    for statement in LITERALS:
        yield "", statement, f"10 FOR I=1 TO 1000:{statement}:NEXT:PRINT X"
    yield "", "multiline FOR", "10 FOR I=1 TO 1000\n20 NEXT"
    yield "", "GOSUB/RETURN", "10 FOR I=1 TO 1000:GOSUB 100:NEXT\n20 END\n100 RETURN"
    yield "", "IF/GOTO", "10 I=I+1:IF I<1000 THEN GOTO 10"
    yield "", "READ/RESTORE", "10 FOR I=1 TO 1000:READ A:RESTORE:NEXT I\n20 DATA 1"
    # Each new scalar (I and X) moves the 25 KB array once.
    yield "DIM A(5000)", "X=Y", "10 DIM A(5000):FOR I=1 TO 1000:X=Y:NEXT I"
    # Mixed workloads: count primes, repeatedly exhaust string space,
    # and render a small Mandelbrot set using floating-point expressions.
    yield "", "prime sieve", """10 DIM A%(1000)
20 FOR I=2 TO 31
30 IF A%(I) THEN 60
40 FOR J=I*I TO 1000 STEP I
50 A%(J)=1:NEXT J
60 NEXT I
70 FOR I=2 TO 1000
80 IF A%(I)=0 THEN N=N+1
90 NEXT I:PRINT N"""
    yield "", "string collection", """10 DIM A$(25):X$="1234567890":S$=X$+X$
20 FOR I=0 TO 999:A$(I AND 15)=STR$(I)+S$+S$+S$+S$:NEXT
30 PRINT FRE(0);LEN(A$(0));A$(2);S$"""
    yield "", "Mandelbrot", """10 FOR I=1 TO 8:FOR J=1 TO 20:X=0:Y=0
20 C=J/8-2:D=I/4-1:FOR K=1 TO 10
30 X1=X*X-Y*Y+C:Y=2*X*Y+D:X=X1
40 IF X*X+Y*Y>4 THEN 60
50 NEXT K
60 PRINT CHR$(64+K);:NEXT J:PRINT:NEXT I"""


def measure(rom, source):
    # Exclude startup and tokenization. Count emulated cycles including
    # VIC-II bus usage and IRQs, regardless of the host's warp speed.
    start = symbol(rom, "run")
    finish = symbol(rom, "endcon")
    monitor = workspace / "timer.mon"
    dump = workspace / "timed.bin"
    dump.unlink(missing_ok=True)
    monitor.write_text(
        f"break {finish:04x}\ndelete 1\nstopwatch reset\nx\nstopwatch\n"
        f'bsave "{dump}" 0 0000 9fff\nquit\n'
    )
    args = ["x64sc", "-default", "-pal", *firmware(rom), "-console", "-nativemonitor",
            "+sound", "-warp", "-limitcycles", "110000000", "-initbreak", hex(start),
            "-moncommands", str(monitor), "-keybuf", source.lower().replace("\n", "\\n") + "\\nrun\\n"]
    result = subprocess.run(args, env=environment(), stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    output = result.stdout.decode(errors="replace")
    cycles = re.findall(r"Stopwatch:\s+(\d+)", output)
    assert result.returncode == 0 and len(cycles) == 1 and dump.exists(), (source, output[-1500:])
    ram = dump.read_bytes()
    variables = int.from_bytes(ram[0x2d:0x2f], "little")
    end = int.from_bytes(ram[0x31:0x33], "little")
    heap = int.from_bytes(ram[0x33:0x35], "little")
    assert 0x801 < variables <= end <= heap <= 0xa000, (source, variables, end, heap)
    return int(cycles[0]), (ram[0x400:0x7e8], ram[0x801:variables], ram[variables:end], ram[heap:])


BASELINE = Path("tests/benchmark-baseline.json")
# A workload may get at most this much slower than the recorded build before
# `make benchmark` fails. Every workload must still beat stock.
BUDGET = 0.02


def main(record=False):
    print(f'{"Setup":17} {"Workload":17} {"Stock":>10} {"Native":>10} {"Stock s":>8} {"Native s":>8} {"Speed":>7}')
    results = {}                 # "setup|workload" -> (stock cycles, native cycles)
    literals = []
    for setup, body, source in programs():
        stock, expected = measure("", source)
        native, actual = measure("native", source)
        assert actual == expected, f"Screen, variables or strings differ: {source}"
        results[f"{setup}|{body}"] = stock, native
        print(f"{setup:17} {body:17} {stock:10} {native:10} "
              f"{stock/PAL_HZ:8.3f} {native/PAL_HZ:8.3f} {stock/native:6.3f}x")
        if body in LITERALS:
            # V2 can only execute the decimal spelling. The program and its
            # echo differ, so compare variables and the output following RUN.
            other = LITERALS[body]
            cycles, result = measure("native", source.replace(body, other))
            for screen in (expected[0], result[0]):
                _, run, output = screen.rpartition(b"\x12\x15\x0e")
                assert run and output.strip(b" ") == body[2:].encode(), (body, screen)
            assert expected[2:] == result[2:], (body, other)
            results[f"{setup}|{other}"] = stock, cycles
            literals.append((body, other, stock, native, cycles))
    print("Literal loops relative to stock decimal BASIC V2:")
    for body, other, stock, native, cycles in literals:
        print(f"{body:8} {stock/native:.3f}x  {other:8} {stock/cycles:.3f}x")
    check_results(results, record)


def check_results(results, record=False):
    def name(key):
        return " ".join(filter(None, key.split("|")))

    no_gain = [key for key, (stock, native) in results.items() if native >= stock]
    margins = sorted(results, key=lambda key: results[key][1] / results[key][0], reverse=True)
    print(f"{len(results)} matching results, {len(results) - len(no_gain)} faster than stock. "
          f"Smallest margins, native cycles saved:")
    for key in margins[:10]:
        stock, native = results[key]
        print(f"  {name(key):32} {stock/native:7.3f}x  {stock - native:+8d}")
    failures = []
    if no_gain:
        failures.append("no speedup over stock: " + ", ".join(name(key) for key in no_gain))
    if record:
        if failures:
            sys.exit("FAIL: " + "; ".join(failures))
        BASELINE.write_text(json.dumps({
            "note": "Cycles per workload on PAL in VICE 3.10, recorded by `make bench-baseline`. "
                    "`make benchmark` fails when a workload gets more than `budget` slower.",
            "budget": BUDGET,
            "workloads": {key: {"stock": stock, "native": native} for key, (stock, native) in results.items()},
        }, indent=1) + "\n")
        print(f"Recorded {len(results)} workloads in {BASELINE}")
        return
    if BASELINE.exists():
        baseline = json.loads(BASELINE.read_text())
        recorded, budget = baseline["workloads"], baseline.get("budget", BUDGET)
        lost, won, same = [], [], 0
        for key, (stock, native) in results.items():
            if key not in recorded:
                continue
            before = recorded[key]["native"]
            if native > before * (1 + budget):
                lost.append((key, before, native))
            elif native < before * (1 - budget):
                won.append((key, before, native))
            else:
                same += 1
        new = [key for key in results if key not in recorded]
        gone = [key for key in recorded if key not in results]
        if new or gone:
            failures.append("workloads differ from the baseline: " + ", ".join(new + gone))
        print(f"Against {BASELINE.name} (budget {budget:.0%}): {same} within budget, "
              f"{len(won)} faster, {len(lost)} slower, {len(new)} new, {len(gone)} removed")
        for key, before, native in lost:
            print(f"  slower: {name(key):32} {before:9d} -> {native:9d}  {(native / before - 1):+.1%}")
        for key, before, native in won:
            print(f"  faster: {name(key):32} {before:9d} -> {native:9d}  {(native / before - 1):+.1%}")
        if lost:
            failures.append("slower than the recorded build: " + ", ".join(name(key) for key, _, _ in lost))
    else:
        failures.append(f"missing {BASELINE}; restore it or run `make bench-baseline`")
    if failures:
        sys.exit("FAIL: " + "; ".join(failures))


if __name__ == "__main__":
    main(record="--record" in sys.argv)
