"""Reproduce a failing arithmetic run with the seed printed in the exception."""
import argparse
from collections import Counter
from multiprocessing import Pool
from random import Random

from differential import Machine, register


def operands(rng, index):
    arg, fac = register(rng, 255), register(rng, 255)
    if index % 4 == 1:
        # Alignment across a byte, the end of the mantissa and the guard byte.
        shift = rng.choice((0, 1, 7, 8, 9, 15, 16, 23, 24, 31, 32, 33, 39, 40, 41))
        low = rng.randint(1, 255 - shift)
        arg, fac = bytes([low]) + arg[1:], bytes([low + shift]) + fac[1:]
        if rng.getrandbits(1):
            arg, fac = fac, arg
    elif index % 4 == 2:
        # Nearly equal magnitudes: cancellation, long borrow and carry chains.
        delta = rng.choice((0, 1, -1, 0xff, -0xff, 0x10000, -0x10000))
        mantissa = (int.from_bytes(arg[1:5], "big") + delta) & 0x7fffffff
        fac = arg[:1] + (mantissa | 0x80000000).to_bytes(4, "big") + fac[5:]
    elif index % 4 == 3:
        # Include both signs of zero, underflow, overflow and zero divisors.
        def edge(value):
            exponent = rng.choice((0, 1, 2, 127, 128, 129, 254, 255))
            return bytes([exponent]) + value[1:]
        arg, fac = edge(arg), edge(fac)
    return arg, fac, rng.choice((0, 1, 127, 128, 129, 255, rng.randrange(256)))


def batch(seed):
    stock, native = Machine(""), Machine("native")
    rng = Random(seed)
    counts = Counter()
    for i in range(4096):
        arg, fac, guard = operands(rng, i)
        for routine in ("faddt", "fsubt", "fmultt", "fdivt"):
            case = routine, arg, fac, guard
            expected = stock.calculate(*case)
            actual = native.calculate(*case)
            if expected != actual:
                raise AssertionError(f"seed={seed} case={i} {routine} ARG={arg.hex()} "
                                     f"FAC={fac.hex()} guard={guard} stock={expected} native={actual}")
            counts[expected if expected[0] == "error" else routine] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=6510)
    parser.add_argument("--batches", type=int, default=128, help="16384 comparisons per seed")
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()
    if args.batches < 1:
        parser.error("need at least one batch")
    totals = Counter()
    with Pool(min(args.batches, args.jobs)) as pool:
        for counts in pool.imap_unordered(batch, range(args.seed, args.seed + args.batches)):
            totals.update(counts)
    print(f"{totals.total()} arithmetic comparisons match BASIC V2, "
          f"seeds {args.seed}..{args.seed + args.batches - 1}: {dict(totals)}")
