"""Compare edited, shuffled 6510 programs with ca65 on all three builds."""
import argparse
from multiprocessing import get_context
from pathlib import Path
from random import Random
import subprocess

from vice import rows, run, workspace


def source(seed):
    rng = Random(seed)

    def literal(value):
        return rng.choice((str(value), f"${value:X}", f"%{value:b}"))

    origin = rng.randint(0xc001, 0xcdff)
    constants = [f"TINY={literal(rng.randrange(256))}", f"WIDE={literal(rng.randint(256, 65535))}"]
    cases = [(name, mode) for name, row in rows.items() for mode in row]
    assert len(cases) == 151
    rng.shuffle(cases)
    lines = ["START:"]
    for pos in range(0, len(cases), 20):
        suffix = chr(ord("A") + pos // 20)
        first, last = "MARK" + suffix, "AFTER" + suffix
        lines += [first + ":", f'TEXT "{suffix};:",{last}-{first},TINY']
        for name, mode in cases[pos:pos+20]:
            byte = literal(rng.choice((0, 1, 254, 255, rng.randrange(256))))
            word = rng.choice(("WIDE", first, last, "FINISH-1", literal(rng.randint(256, 65535))))
            immediate = rng.choice((byte, "TINY", last + "-" + first))
            operand = {
                "s": "", "r": rng.choice((first, last)), "i": "#" + immediate,
                "z": byte, "x": byte + ",X", "w": byte + ",Y",
                "y": "(" + byte + ",X)", "p": "(TINY),Y",
                "a": word, "X": word + ",X", "Y": word + ",Y",
                "j": "(" + literal(rng.randrange(1, 256) * 256) + ")",
            }[mode]
            lines.append((name + " " + operand).rstrip())
        lines.append(last + ":")
    lines.append("FINISH:")
    edit = rng.randrange(3, len(lines) - 1)
    added = f'TEXT "{"Z" * rng.randint(1, 32)}"'
    program = ["1 POKE 49152,0", f"10 !ORG ${origin:04X}"]
    for index, line in enumerate(lines + constants, 2):
        export = {"START:": "B", "FINISH:": "F"}.get(line, "")
        program.append(f"{10*index} ! {line}{export}")
    # Keep a copy of the first image across the edit and the second RUN.
    program += ["3000 !END", "3010 PRINT B;F-B", "3020 IF PEEK(49152) THEN END",
                "3030 FOR I=0 TO F-B-1:POKE 32768+I,PEEK(B+I):NEXT",
                "3040 POKE 49152,1", "RUN", "1", f"{10*edit+15} ! {added}", "RUN"]
    references = []
    for body in (lines, lines[:edit] + [added] + lines[edit:]):
        references.append("\n".join(constants + body).replace("TEXT ", ".byte ") + "\n")
    return origin, "\n".join(program) + "\n", references


def assemble(origin, text):
    src = workspace / "reference.s"
    src.write_text(text)
    subprocess.run([".deps/cc65/bin/ca65", src, "-o", src.with_suffix(".o")], check=True)
    subprocess.run([".deps/cc65/bin/ld65", "-t", "none", "-S", hex(origin),
                    src.with_suffix(".o"), "-o", src.with_suffix(".bin")], check=True)
    return src.with_suffix(".bin").read_bytes()


def check(seed):
    origin, program, refs = source(seed)
    try:
        before, after = [assemble(origin, text) for text in refs]
        assert len(before) < len(after) <= 0xd000 - origin
        for build in ("native", "cart", "ram"):
            ram, screen = run(program, extension=build, artifacts=workspace, cycle_limit=130000000)
            output = " ".join(screen.split())
            assert "ERROR" not in output and ram[0xc000] == 1, (build, output)
            for address, expected in ((0x8000, before), (origin, after)):
                assert f"RUN {origin} {len(expected)} READY." in output, (build, output)
                actual = ram[address:address+len(expected)]
                if actual != expected:
                    i = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
                    raise AssertionError(f"{build} ${origin+i:04X}: "
                                         f"{actual[i:i+8].hex()} vs ca65 {expected[i:i+8].hex()}")
    except Exception as exc:
        out = Path(f"build/generated/asm-{seed}")
        out.mkdir(parents=True, exist_ok=True)
        (out / "program.bas").write_text(program)
        for name, text in zip(("before", "after"), refs):
            (out / f"{name}.s").write_text(text)
        raise AssertionError(f"seed={seed}, see {out}: {exc}") from exc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=6510)
    parser.add_argument("--count", type=int, default=32)
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("need at least one program")
    with get_context("spawn").Pool(min(args.jobs, args.count)) as pool:
        pool.map(check, range(args.seed, args.seed + args.count))
    print(f"151 encodings in {args.count} shuffled programs (seeds {args.seed}.."
          f"{args.seed + args.count - 1}) match ca65 before and after edits on native, cart and RAM")
