"""Optional py65 comparisons of the two ROM pairs, independent of VICE."""
from itertools import product
from pathlib import Path
from random import Random

from py65.devices.mpu6502 import MPU


class Machine:
    def __init__(self, variant):
        directory = Path("build", variant)
        self.memory = bytearray(65536)
        self.memory[0xa000:0xc000] = (directory / "basic.bin").read_bytes()
        self.memory[0xe000:] = (directory / "kernal.bin").read_bytes()
        self.cpu = MPU(memory=self.memory)
        self.symbols = {}
        for line in (directory / "rom.lbl").read_text().splitlines():
            _, address, label = line.split()
            self.symbols[label[1:]] = int(address, 16)

    def call(self, routine):
        cpu = self.cpu
        cpu.sp = 0xfb
        cpu.stPushWord(0xcfff)
        cpu.pc = self.symbols[routine]
        error = self.symbols["error"]
        for _ in range(300000):
            if cpu.pc == 0xd000:
                assert cpu.sp == 0xfb, (routine, cpu.sp)
                return None
            if cpu.pc == error:
                return cpu.x
            cpu.step()
        raise AssertionError((routine, hex(cpu.pc)))

    def calculate(self, routine, arg, fac, guard):
        m = self.memory
        m[0x61:0x67] = fac
        m[0x68] = 0                   # BITS, sign extension for QINT
        m[0x69:0x6f] = arg
        m[0x6f] = arg[5] ^ fac[5]     # ARISGN
        m[0x70] = guard
        self.cpu.a = fac[0]
        self.cpu.p = 0x30 | (2 if not fac[0] else 0)
        error = self.call(routine)
        if error is not None:
            return "error", error
        if routine == "fout":
            return bytes(m[0x100:0x110]).split(b"\0")[0]
        if routine == "qint":
            return m[0x62:0x66].hex()
        return m[0x61:0x66].hex(), m[0x66] >> 7, m[0x70]


def register(rng, maximum):
    mantissa = rng.randbytes(4)
    if rng.randrange(3) == 0:
        mantissa = mantissa[:rng.randrange(1, 4)].ljust(4, b"\0")
    return bytes([rng.randint(1, maximum), mantissa[0] | 128, *mantissa[1:], mantissa[0]])


def arithmetic():
    stock, native = Machine(""), Machine("native")
    count = 0

    def compare(routine, arg, fac, guard):
        nonlocal count
        expected = stock.calculate(routine, arg, fac, guard)
        actual = native.calculate(routine, arg, fac, guard)
        assert expected == actual, (routine, arg.hex(), fac.hex(), guard, expected, actual)
        count += 1

    binary = ("faddt", "fsubt", "fmultt", "fdivt")
    for routine in (*binary, "qint", "int", "fout"):
        rng = Random(6510)
        maximum = 159 if routine in ("qint", "int") else 255
        for _ in range(500 if routine == "fout" else 1500):
            arg, fac = register(rng, maximum), register(rng, maximum)
            guard = rng.choice([0, 0, 0, 0, 128, 255, 1])
            if routine in ("qint", "int", "fout"):
                guard = 0
            compare(routine, arg, fac, guard)
    # Powers of two exercise zero multiplier bytes, extreme exponent
    # differences and carry propagation, including zero and underflow.
    def powers(exponents):
        return [bytes([e, 128, 0, 0, 0, sign]) for e in exponents for sign in (0, 128)]

    args = powers((0, 1, 2, 7, 30, 127, 128, 129, 160, 254, 255))
    facs = powers((0, 1, 2, 20, 127, 128, 129, 162, 200, 254, 255))
    for case in product(binary, args, facs, (0, 1, 127, 128, 255)):
        compare(*case)
    # Exact cancellation, including the bytes left when the exponent is zero.
    one = bytes.fromhex("81 80 00 00 00 00")
    for guard in (0, 1, 7, 128, 255):
        compare("fsubt", one, one, guard)
    # -88.25 and -88.5 hit the EXP underflow exit inside MLDEXP.
    for raw in ("87 b0 80 00 00 b0", "87 b1 00 00 00 b1"):
        compare("exp", one, bytes.fromhex(raw), 0)
    # Exercise every polynomial and the common multiply/divide by ten.
    # Keep trig and exponential inputs around the useful argument range.
    rng = Random(6526)
    for routine in ("sin", "cos", "tan", "atn", "log", "sqr", "exp", "mul10", "div10"):
        for _ in range(140):
            arg, fac = register(rng, 255), bytearray(register(rng, 255))
            if routine in ("sin", "cos", "tan", "exp"):
                fac[0] = rng.randrange(105, 136)
            if routine in ("log", "sqr"):
                fac[5] &= 127
            compare(routine, arg, fac, 0)
    print(f"{count} arithmetic and number formatting comparisons OK")


def editor():
    rng = Random(6410)
    keys = [13, 145, 20, 148, 18, 19, 17, 29, 157]
    sequence = [rng.choice(keys + [rng.randrange(256) for _ in range(5)]) for _ in range(10000)]
    for inputs in (range(256), sequence):
        machines = Machine(""), Machine("native")
        for machine in machines:
            machine.call("cint")
        for i, char in enumerate(inputs):
            for machine in machines:
                machine.cpu.a = char
                machine.call("prt")
            for lo, hi in [(0x400, 0x7e8), (0xd800, 0xdbe8), (0xc6, 0xf5),
                           (0x286, 0x28c), (0xd000, 0xd030)]:
                expected, actual = (machine.memory[lo:hi] for machine in machines)
                assert expected == actual, (i, char, hex(lo))
    print("All PETSCII bytes and 10000 mixed editor operations OK")


def memory_moves():
    # BLTU takes a new calling convention. Compare the entire overlapping
    # copy and its two neighbouring bytes with a Python slice assignment.
    machine = Machine("native")
    rng = Random(64)
    m = machine.memory
    lengths = (0, 1, 2, 7, 88, 254, 255, 256, 257, 511, 512, 513, 1310, 0x7fff, 0x8000, 0x9660)
    count = 0
    for lo, length, width in product((0x0801, 0x08f9, 0x0900, 0x09ff, 0x8001), lengths, (7, 8, 90)):
        end = lo + length
        if end + width >= 0xa000:
            continue
        ptr = 0x31 if width == 7 else 0x2d  # STREND for a scalar, VARTAB for a line
        for address, value in ((ptr, end), (0x5f, lo), (0x33, 0xa000)):
            m[address:address+2] = value.to_bytes(2, "little")
        region = slice(lo-1, end+width+1)
        expected = bytearray(rng.randbytes(length+width+2))
        m[region] = expected
        expected[1+width:-1] = expected[1:1+length]
        machine.cpu.a, machine.cpu.x = width, ptr
        assert machine.call("bltu") is None
        assert machine.cpu.a + 256*machine.cpu.y == lo + width
        assert int.from_bytes(m[0x31:0x33], "little") == end + width
        assert m[region] == expected, (lo, length, width)
        count += 1
    print(f"{count} overlapping memory moves OK")


def external_moves():
    # Machine code can call $A3BF with three pointers, bypassing BASIC's
    # allocation check. Include a full character ROM copy as in Sell It.
    stock, native = Machine(""), Machine("native")
    rng = Random(6510)
    lengths = (0, 1, 7, 128, 255, 256, 257, 511, 512, 4096)
    count = 0
    for src, dst, size in product((0xd000, 0x6034, 0x60fa), (0x3000, 0x3045, 0x30fb), lengths):
        data = rng.randbytes(size)
        for machine in (stock, native):
            m = machine.memory
            m[src:src+size] = data
            m[dst-1:dst+size+1] = b"!" * (size+2)
            for ptr, value in ((0x5f, src), (0x5a, src+size), (0x58, dst+size), (0x31, 0x2890)):
                m[ptr:ptr+2] = value.to_bytes(2, "little")
            assert machine.call("bltuc") is None
            assert m[dst-1:dst+size+1] == b"!" + data + b"!"
            assert m[0x31:0x33] == b"\x90\x28"
            assert m[0x22] == size % 256
        assert stock.memory[0x58:0x5c] == native.memory[0x58:0x5c]
        count += 1
    print(f"{count} external BLTUC copies OK")


if __name__ == "__main__":
    arithmetic()
    editor()
    memory_moves()
    external_moves()
