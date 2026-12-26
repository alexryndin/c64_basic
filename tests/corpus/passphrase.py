"""elliotwutingfeng/CommodoreEFFPassphrase (BSD-3-Clause) on both PAL ROM pairs:
a diceware-style passphrase generator in pure BASIC V2 (1296 words in DATA, a
string array of 1296 entries, RND seeded from the jiffy clock)."""
import sys; sys.path.insert(0, "tests"); import games
from games import Step

games.SOURCES["apps-passphrase.prg"] = (
    "elliotwutingfeng/CommodoreEFFPassphrase/ca38aa415a06498b24df8545b827709bbde9e353/bin/c64.prg",
    "c4147f0191e2cbbef7dfcd40c6f05b9b43fea08655bb8a75803b9027dfefe7e2")

# Line 10 seeds RND with -TI (jiffy clock: differs between the machines and
# between runs).  At the entry of RND the argument is already in the FAC; this
# monitor command replaces it with a constant (exponent, four mantissa bytes,
# sign) on both machines, the same idea as the CIA samples replayed for RND(0).
def seed(value):
    exponent = 160 - value.bit_length() + 1        # 4660 -> $94, 22136 -> $9e
    mantissa = value << (32 - value.bit_length())
    return ("> 0061 %02x %02x %02x %02x %02x ff" % (
        exponent, mantissa >> 24, mantissa >> 16 & 255, mantissa >> 8 & 255, mantissa & 255),)


def passphrase():
    prompt = "ENTER NUMBER OF WORDS TO GENERATE (3-20)"
    yield Step("input", 8, "2\r", "**** PASSPHRASE GENERATOR **** AUTHOR: WU TINGFENG LICENSE: BSD-3-CLAUSE")  # out of range
    yield Step("input", 8, "25\r", prompt + "? 2")
    yield Step("input", 8, "7\r", prompt + "? 25")
    yield Step("rnd", 10, text=prompt + "? 7", commands=seed(4660), at_line=True)
    yield Step("input", 13, "X\r", "SHRIMP PLOTTED AMOEBA AUSPICIOUS VARIED GOVERNOR THROAT",
               at_line=True)                       # neither y nor n: asked again
    yield Step("input", 13, "Y\r", "(Y/N)? X", at_line=True)
    yield Step("input", 8, "3\r", "(Y/N)? Y")
    yield Step("rnd", 10, text=prompt + "? 3", commands=seed(22136), at_line=True)
    yield Step("input", 13, "N\r", "SNAPSHOT TUXEDO KRYPTON", at_line=True)
    yield Step("newstt", 17, text="(Y/N)? N", at_line=True)
    yield Step("end", 17, text="")                  # screen cleared, border 14, background 6


TESTS = [
    ("apps-passphrase.prg", passphrase),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
