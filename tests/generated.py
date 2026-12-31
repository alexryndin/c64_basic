"""Seeded BASIC V2 programs, typed and edited in VICE on each ROM pair."""
import argparse
from multiprocessing import get_context
from pathlib import Path
from random import Random

from vice import run, workspace


ERRORS = (
    ("PRINT 1/0", "DIVISION BY ZERO"),
    ("Z=LOG(-1)", "ILLEGAL QUANTITY"),
    ("Q%=32768", "ILLEGAL QUANTITY"),
    ('Z="X"', "TYPE MISMATCH"),
    ("DIM R(4)", "REDIM'D ARRAY"),
    ("PRINT R(999)", "BAD SUBSCRIPT"),
    ("READ Q", "OUT OF DATA"),
    ("RETURN", "RETURN WITHOUT GOSUB"),
    ("NEXT Q", "NEXT WITHOUT FOR"),
    ("GOTO 63999", "UNDEF'D STATEMENT"),
    ("DIM Y(30000)", "OUT OF MEMORY"),
    ("GOSUB 850", "OUT OF MEMORY"),
    ("Q$=X$+X$+X$+X$", "STRING TOO LONG"),
    ("Z=1E39", "OVERFLOW"),
    ("PRINT (1+", "SYNTAX"),
    ("Z=FNQ(1)", "UNDEF'D FUNCTION"),
)
EXPRESSIONS = 48


def expression(rng):
    """Keep normal inputs bounded so an unexpected error cannot count as a pass."""
    def atom():
        return rng.choice(("A", "B", "Q%", "0", "1E-32", "1E12", ".000001", "63999",
                           "64000", "65535", "65536", str(rng.randrange(100000)),
                           f".{rng.randrange(10**9):09d}", f"({rng.randint(-999, 999)}/7)"))

    x, y = atom(), atom()
    z = rng.choice((f"({x}+{y})", f"({x}-{y})", f"({x}*{y})", f"({x}/(1+ABS({y})))"))
    relation = rng.choice(("<", ">", "=", "<>", "<=", ">="))
    return rng.choice((z, f"-{z}", f"INT({z})", f"SQR(ABS({z}))", f"ATN({z})",
                       f"LOG(1+ABS({z}))", f"SGN({z})", f"VAL(STR$({z}))",
                       f"({z}{relation}{atom()})", f"FNF(SGN({z}))",
                       f"(Q% AND {rng.randrange(32768)}) OR NOT {rng.randrange(32768)}",
                       f"SIN({rng.randint(-100, 100)}/7)^2+COS(B)"))


def program(seed):
    rng = Random(seed)
    bad, error = ERRORS[seed % len(ERRORS)]
    # Leave only a few KB for strings. Observe FRETOP rising *before* FRE(0)
    # to prove an automatic collection happened with live array descriptors.
    lines = [
        f"10 POKE 56,{rng.randint(23, 28)}:CLR",
        f"20 DIM R({EXPRESSIONS-1}),M%({rng.randint(30, 120)},1),S$(7)",
        f'30 DATA {rng.randint(-999, 999)},.{rng.randrange(10000)},{rng.randint(-32768, 32767)}',
        "40 READ A,B,Q%:DEF FNF(X)=X*X-B",
        "50 POKE 49152,0",
        "60 REM DELETE ME",
    ]
    for i in range(EXPRESSIONS):
        lines.append(f"{100+i} R({i})={expression(rng)}")
    word = "".join(rng.choices("ABCDEFGHJKLMNPQRSTUVWXYZ", k=16))
    lines.extend((
        f'200 X$="{word}":X$=X$+X$:X$=X$+X$',
        "210 FOR I=1 TO 120:J=I AND 7:H=PEEK(52)",
        "220 ON (I AND 1)+1 GOSUB 900,920",
        "230 IF PEEK(52)>H THEN C=C+1",
        "240 NEXT I:POKE 49154,C",
        '300 PRINT "COLLECTED";C;FRE(0);M%(7,1);S$(0)',
        "310 FOR K=0 TO 7:PRINT R(K*6);:NEXT:PRINT",
        "800 POKE 49152,PEEK(49152)+1:POKE 49153,42",
        "860 END",
        "900 S$(J)=LEFT$(X$,J+1)+STR$(I)+X$:GOSUB 950:RETURN",
        "920 S$(J)=RIGHT$(X$,J+4)+MID$(X$,2)+CHR$(65+J):GOSUB 950:RETURN",
        "950 M%(J,I AND 1)=LEN(S$(J))+I:RETURN",
    ))
    # The second RUN must reach the injected error after all earlier results.
    lines.extend(("RUN", "60", "50 POKE 49153,0", "55 POKE 49154,0",
                  f"850 {bad}", "RUN"))
    assert max(map(len, lines)) < 80
    return "\n".join(lines) + "\n", f"?{error} ERROR IN 850"


def regions(ram):
    start, variables, arrays, end, heap, top = (
        int.from_bytes(ram[i:i+2], "little") for i in (43, 45, 47, 49, 51, 55))
    assert 0x801 == start < variables < arrays < end <= heap <= top <= 0xa000
    return {
        "pointers": ram[43:53] + ram[55:57],
        "program": ram[start:variables],
        "variables": ram[variables:arrays],
        "arrays": ram[arrays:end],
        "strings": ram[heap:top],
        "screen": ram[1024:2024],
        "colour": bytes(c & 15 for c in ram[0xd800:0xdbe8]),
        "markers": ram[0xc000:0xc003],
    }


def check(item):
    seed, standard = item
    source, expected = program(seed)
    dumps = {}
    try:
        for rom in ("", "native"):
            ram, screen = run(source, extension=rom, standard=standard, cycle_limit=130000000,
                              extra_args=["-raminitrandomchance", "0"],
                              artifacts=workspace)
            dumps[rom or "stock"] = ram
            assert ram[0xc000:0xc002] == bytes([2, 42]) and ram[0xc002], (ram[0xc000:0xc003], screen)
            assert expected in " ".join(screen.split()), (expected, screen)
        left, right = map(regions, dumps.values())
        for name in left:
            if left[name] != right[name]:
                a, b = left[name], right[name]
                offset = next(i for i in range(max(len(a), len(b))) if a[i:i+1] != b[i:i+1])
                raise AssertionError(f"{name}+{offset}: {a[offset:offset+8].hex()} vs {b[offset:offset+8].hex()}")
        return ram[0xc002]
    except Exception as exc:
        out = Path(f"build/generated/{standard}-{seed}")
        out.mkdir(parents=True, exist_ok=True)
        (out / "program.bas").write_text(source)
        for name, ram in dumps.items():
            (out / f"{name}.bin").write_bytes(ram)
        raise AssertionError(f"{standard} seed={seed}, see {out}: {exc}") from exc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=6510)
    parser.add_argument("--count", type=int, default=len(ERRORS))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("need at least one program")
    cases = [(seed, standard) for seed in range(args.seed, args.seed + args.count)
             for standard in ("pal", "ntsc")]
    # Spawn gives each worker a separate VICE monitor workspace and HOME.
    with get_context("spawn").Pool(min(args.jobs, len(cases))) as pool:
        counts = list(pool.imap_unordered(check, cases))
    print(f"PAL and NTSC: {args.count} BASIC programs each (seeds {args.seed}.."
          f"{args.seed + args.count - 1}), {len(cases)*EXPRESSIONS} stored expression results, "
          f"edits, errors and automatic collections ({min(counts)}..{max(counts)} per RUN) OK")
