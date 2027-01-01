"""py65 comparisons of the two ROM pairs, independent of VICE."""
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
        cpu.pc = routine if isinstance(routine, int) else self.symbols[routine]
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


def integer_fac(value):
    bits = value.bit_length()
    exponent = 128 + bits if bits else 0
    mantissa = (abs(value) << (32 - bits)).to_bytes(4, "big")
    return bytes([exponent]) + mantissa + bytes([255 if value < 0 else 0])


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
    # Compilers also enter FMULTT and FDIVT after testing for zero.
    for address in (0xba30, 0xbb14):
        for arg, fac in product(powers((127, 131)), powers((128, 129))):
            compare(address, arg, fac, 0)
    # Odd powers fall through from FPWRT to NEGOP.
    minus_two = bytes.fromhex("82 80 00 00 00 80")
    for exponent in (one, bytes.fromhex("82 c0 00 00 00 40"), minus_two):
        compare("fpwrt", minus_two, exponent, 0)
    # -88.25 and -88.5 hit the EXP underflow exit inside MLDEXP.
    for raw in ("87 b0 80 00 00 b0", "87 b1 00 00 00 b1"):
        compare("exp", one, bytes.fromhex(raw), 0)
    # Direct callers of TAN's tail expect the final division as well.
    for sign, exponent in product((0, 0xff), (0x7d, 0x7f, 0x80)):
        for machine in (stock, native):
            machine.memory[0x12] = sign
            machine.memory[0x4e:0x53] = bytes.fromhex("81 00 00 00 00")
        compare(0xe2d0, one, bytes([exponent, 0x80, 0, 0, 0, 0]), 0)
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
    # Hex magnitudes can exceed the signed 16-bit range of AND and OR.
    # Compare both operand orders, including the stock error numbers.
    limits = (-65535, -32769, -32768, -32767, -257, -256, -255, -128, -2, -1,
              0, 1, 2, 127, 128, 255, 256, 257, 32766, 32767, 32768, 65535)
    rng = Random(6510)
    pairs = list(product(limits, repeat=2))
    pairs.extend((rng.randint(-32768, 32767), rng.randint(-32768, 32767)) for _ in range(860))
    for routine, (a, b) in product(("andop", "orop"), pairs):
        compare(routine, integer_fac(a), integer_fac(b), 0)
    print(f"{2 * len(pairs)} AND/OR comparisons OK")


def random_entry():
    """The shape painter in 5tookitoptimized.bas uses JSR $E0BE instead of RND."""
    stock, native = Machine(""), Machine("native")
    rng = Random(6510)
    for i in range(4096):
        seed = bytes([rng.randrange(120, 129)]) + rng.randbytes(4)
        states = []
        for machine in (stock, native):
            m = machine.memory
            m[0x8b:0x90] = seed
            machine.cpu.p = 0x30 | (i & 1)
            machine.cpu.a = m[0x70] = i & 255
            assert machine.call(0xe0be) is None, (i, seed.hex())
            states.append((m[0x8b:0x90], m[0x61:0x67], m[0x70]))
        assert states[0] == states[1], (i, seed.hex(), states)
    print("QSETNR at $E0BE: 4096 seeds, FAC and guard bytes match BASIC V2")


def clock():
    """Keep the original KERNAL's midnight boundary, including tick 5184000."""
    rng = Random(6510)
    starts = [*range(254, 259), *range(65534, 65539), *range(5183997, 5184004)]
    starts.extend(rng.randrange(5184000) for _ in range(8192))
    for machine in (Machine(""), Machine("native")):
        m, cpu = machine.memory, machine.cpu
        for start in starts:
            cpu.a, cpu.x, cpu.y = start & 255, start >> 8 & 255, start >> 16
            assert machine.call(0xffdb) is None  # SETTIM
            assert m[0xa0:0xa3] == start.to_bytes(3, "big")
            assert machine.call(0xffea) is None  # UDTIM
            assert machine.call(0xffde) is None  # RDTIM
            tick = start + 1 if start < 5184000 else 0
            assert cpu.a + (cpu.x << 8) + (cpu.y << 16) == tick, start
            cpu.p = 0x31
            assert machine.call(0xaf7b) is None  # READCLOCK: TI in FAC
            assert m[0x61:0x67] == integer_fac(tick) and m[0x70] == 0, start
    print(f"{len(starts)} KERNAL clock updates and BASIC TI conversions OK")


def relations():
    """DOREL shares the numeric and string result flags for all six operators."""
    stock, native = Machine(""), Machine("native")
    values = [integer_fac(i) for i in (-65535, -32768, -256, -1, 0, 1, 255, 256, 63999, 64000, 65535)]
    masks = range(1, 7)
    for left, right, mask, guard in product(values, values, masks, (0, 128, 255)):
        for machine in (stock, native):
            machine.memory[0x12] = mask             # DOMASK
        assert stock.calculate("dorel", left, right, guard) == native.calculate(
            "dorel", left, right, guard), (left, right, mask, guard)

    def strings(machine, left, right, mask):
        m = machine.memory
        m[0x0d], m[0x12], m[0x4d] = 255, mask, 1  # VALTYP, DOMASK, OPMASK
        for arg, text, ptr in ((0x6c, left, 0x33fe), (0x64, right, 0x35fe)):
            m[arg:arg+2] = ptr.to_bytes(2, "little")
            m[ptr:ptr+3] = bytes([len(text)]) + (ptr+3).to_bytes(2, "little")
            m[ptr+3:ptr+3+len(text)] = text
        machine.cpu.p = 0x31                        # left operand is a string
        assert machine.call("dorel") is None
        return m[0x61:0x67], m[0x0d]

    texts = (b"", b"A", b"AA", b"AB", b"B", b"\0", b"\xff", b"A"*255, b"A"*254+b"\xff", b"\0"*255)
    for case in product(texts, texts, masks):
        assert strings(stock, *case) == strings(native, *case), case
    print(f"{len(values)**2 * len(masks) * 3} numeric and {len(texts)**2 * len(masks)} string relations OK")


def external_fac():
    # Enter the BEQ itself, not just MOV1F. With Z clear MOVVF replaces
    # X/Y with FORPNT. STOREFAC, unlike MOVMF, skips rounding.
    for rom in ("", "native"):
        machine = Machine(rom)
        m, cpu = machine.memory, machine.cpu
        destinations = (0x57, 0x5c, 0x5ffb, 0x40fe)
        for addr, zero, dest in [(0xbbc7, False, 0x5c), (0xbbca, False, 0x57), (0xbbce, True, 0x5ffb),
                                 (0xbbce, False, 0x40fe), (0xbbd7, False, 0x5ffb)]:
            for ptr in destinations:
                m[ptr:ptr+5] = b"!" * 5
            m[0x49:0x4b] = b"\xfe\x40"
            m[0x61:0x67] = bytes.fromhex("81 c0 00 00 00 c0")
            m[0x70] = 0x80
            cpu.x, cpu.y, cpu.p = 0xfb, 0x5f, 0x32 if zero else 0x30
            assert machine.call(addr) is None
            packed = bytes([0x81, 0xc0, 0, 0, int(addr != 0xbbd7)])
            for ptr in destinations:
                assert m[ptr:ptr+5] == (packed if ptr == dest else b"!" * 5), (rom, addr, zero)

        # Both loaders preserve X (the stack index in NEXT). Only MOVFM
        # clears the guard byte. Include a packed number crossing a page.
        m[0x40fe:0x4103] = bytes.fromhex("81 45 67 89 ab")
        for addr, register in ((0xbba2, 0x61), (0xba8c, 0x69)):
            cpu.a, cpu.x, cpu.y, m[0x70] = 0xfe, 0xe7, 0x40, 0xff
            assert machine.call(addr) is None
            assert (cpu.x, cpu.y) == (0xe7, 0)
            assert m[register:register+6] == bytes.fromhex("81 c5 67 89 ab 45")
            assert m[0x70] == (0 if addr == 0xbba2 else 0xff)

        # MOSpeed feeds the jiffy clock to PACKCLOCK and FLOATCLOCK separately.
        for ticks in (0, 1, 255, 256, 65535, 65536, 5183999):
            cpu.a, cpu.x, cpu.y = ticks.to_bytes(3, "little")
            cpu.p = 0x31
            assert machine.call(0xaf87) is None
            assert m[0x62:0x66] == ticks.to_bytes(4, "big") and cpu.y == 0
            assert machine.call(0xaf7e) is None
            exponent = ticks.bit_length()
            assert m[0x61] == (128 + exponent if ticks else 0)
            assert int.from_bytes(m[0x62:0x66], "big") == ticks << (32 - exponent)
    print("External FAC loads, stores, both $BBCE paths and clock conversions OK")


def tokenize(machine, line):
    """Run the ROM tokenizer exactly once, measuring only NCRNCH."""
    m = machine.memory
    m[0x200:0x280] = line.ljust(128, b"\0")
    m[0x7a:0x7c] = b"\0\x02"
    start = machine.cpu.processorCycles
    assert machine.call("ncrnch") is None
    cycles = machine.cpu.processorCycles - start
    return bytes(m[0x200:0x280]).split(b"\0", 1)[0], cycles


def tokenizer():
    stock, native = Machine(""), Machine("native")
    # Compare every possible initial byte except our assembler marker,
    # then all V2 keywords, operators and shifted abbreviations.
    for ch in range(256):
        if ch != ord("!"):
            line = bytes([ch]) + b"X"
            assert tokenize(stock, line)[0] == tokenize(native, line)[0], line
    pos = stock.symbols["reslst"]
    for token in range(0x80, 0xcc):
        start = pos
        while stock.memory[pos] < 128:
            pos += 1
        word = bytes(stock.memory[start:pos]) + bytes([stock.memory[pos] & 127])
        pos += 1
        for size in range(2, len(word) + 2):
            line = word if size > len(word) else word[:size-1] + bytes([word[size-1] | 128])
            assert tokenize(stock, line)[0] == tokenize(native, line)[0], (token, line)
    assert stock.memory[pos] == 0
    for line in (b'X=255:Y=255', b'PRINT "A:B";:PRINT 1;', b'DATA 1,"A:B",2:READ A,B$,C',
                 b'REM :?12;', b'?A$;MID$(A$,1);3', b'FORI=1TO10:NEXT', b'X=2:?XOR1;XAND1',
                 b'X=[FF]OR1:Y=[CDEF]AND1', b'P\xD2"A";:G\xCF20', b'IF X<>0 THEN 20'):
        assert tokenize(stock, line)[0] == tokenize(native, line)[0], line
    # The separator should cost about as much as another digit. A failed
    # search of the V2 keyword table costs over 5000 cycles (#14).
    for machine in (stock, native):
        baseline = tokenize(machine, b"X=255")[1]
        for ch in b"0123456789:;":
            line = b"X=255" + bytes([ch])
            tokens, cycles = tokenize(machine, line)
            assert tokens == b"X\xb2255" + bytes([ch]) and cycles - baseline < 150, line
    for ch in b" #$%()XYZ[]":
        assert tokenize(native, bytes([ch]))[1] < 300, ch
    for line in (b"X=255;", b"X=255:Y=255", b"X=[FF]", b"POKE [D020],[02]", b"X=PEEK([C000])"):
        before, after = (tokenize(m, line) for m in (stock, native))
        assert before[0] == after[0] and after[1] < before[1], line
        print(f"NCRNCH {line.decode():18} {before[1]:6} {after[1]:6} {before[1]/after[1]:.3f}x")
    for line in (b'!LDA #$FF;:PRINT', b'!TEXT "DATA;FOR"', b'!ORG $C000'):
        assert tokenize(native, line)[0] == line, line
    print("BASIC tokens, separators and verbatim assembler lines OK")


def editor():
    rng = Random(6410)
    keys = [13, 145, 20, 148, 18, 19, 17, 29, 157]
    sequence = [rng.choice(keys + [rng.randrange(256) for _ in range(5)]) for _ in range(10000)]
    for base, entry, inputs in [(0x0400, 0xe716, range(256)), (0x0400, 0xe716, sequence),
                                (0x4400, 0xffd2, sequence), (0x8000, 0xffd2, sequence),
                                (0xcc00, 0xffd2, sequence)]:
        machines = Machine(""), Machine("native")
        for machine in machines:
            # py65 does not run the reset sequence. With HIBASE left at zero
            # CINT clears the zero page and overwrites HIBASE with a space,
            # quietly moving output to $2000 instead of the tested screen.
            m = machine.memory
            m[0x288] = base >> 8
            assert machine.call("cint") is None
            assert m[base:base+1000] == b" " * 1000 and m[0x288] == base >> 8
            assert machine.call(0xff8a) is None  # RESTOR: install the CHROUT vector
            m[0x9a] = 3                         # default output device: screen
        for i, char in enumerate(inputs):
            x, y = rng.randbytes(2)
            registers = []
            for machine in machines:
                cpu = machine.cpu
                cpu.a, cpu.x, cpu.y, cpu.p = char, x, y, 0x30 | (i & 1)
                assert machine.call(entry) is None
                registers.append((cpu.a, cpu.x, cpu.y, cpu.p & 1))
            assert registers[0] == registers[1], (hex(base), i, char, registers)
            for lo, hi in [(base, base+1024), (0xd800, 0xdbe8), (0xc6, 0xf5),
                           (0x286, 0x28c), (0xd000, 0xd030)]:
                expected, actual = (machine.memory[lo:hi] for machine in machines)
                assert expected == actual, (hex(base), i, char, hex(lo))
    print("All PETSCII bytes, 10000 PRT operations and 30000 CHROUT calls on relocated screens OK")


def editor_entries():
    def exercise(rom, address, carry):
        machine = Machine(rom)
        m, cpu = machine.memory, machine.cpu
        m[0x288] = 4
        assert machine.call("cint") is None
        assert machine.call(0xff8a) is None
        m[0xc6], m[0xc9] = 3, 0xff
        m[0x277:0x27a] = b"XY\r"
        m[0xd020:0xd022] = bytes([2, 4])
        m[0xd000:0xd011] = bytes(range(1, 18))
        if address in (0xe59a, 0xe5a0):
            m[0x99:0x9b] = bytes([1, 2])
        if address in (0xe566, 0xe56c, 0xe59a, 0xe5a0):
            m[0xd3], m[0xd6] = 3, 4
        if address == 0xe5cd:
            # LOOP3 expects the caller to have stacked Y, then X.
            m[0xc000:0xc007] = bytes.fromhex("98 48 8a 48 4c cd e5")
            address = 0xc000
        cpu.a, cpu.x, cpu.y, cpu.p = 65, 12, 10, 0x30 | carry
        assert machine.call(address) is None
        return (cpu.a, cpu.x, cpu.y, cpu.p & 1, m[0x99:0x9b], m[0xc6:0xf5],
                m[0x277:0x281], m[0x400:0x7e8], m[0xd000:0xd02f], m[0xd800:0xdbe8])

    for address in (0xe566, 0xe56c, 0xe59a, 0xe5a0, 0xe5b4, 0xe5cd, 0xea13, 0xea1c, 0xea24):
        for carry in (0, 1):
            assert exercise("", address, carry) == exercise("native", address, carry), hex(address)
    print("Direct HOME, STUPT, VPAN, PANIC, LP2, LOOP3, DSPP, DSPP2 and SCOLOR calls match KERNAL 901227-03")


def scroll():
    """Direct SCROL calls, including two-row lines and the CTRL delay."""
    rng = Random(59626)
    count = 0
    for base, first, last, carry, rows in product(
            (0x0400, 0x4400, 0x8000, 0xcc00), (0, 1, 2), (1, 2), (0, 1), (0x7f, 0xff, 0xfb)):
        text, colour, pointers = rng.randbytes(1024), rng.randbytes(1024), rng.randbytes(4)
        results = []
        for rom in ("", "native"):
            machine = Machine(rom)
            cpu, m = machine.cpu, machine.memory
            m[0x288] = base >> 8
            assert machine.call("cint") is None
            m[base:base+1024] = text
            m[0xd800:0xdc00] = colour
            m[0xac:0xb0] = pointers
            m[0xc6], m[0xc9], m[0xd6], m[0x2a5] = 3, 5, 23, 24
            if first == 0:
                # Brotquest's XAM2 copies KERNAL to RAM and changes the
                # starting row to preserve the room title during a scroll.
                m[0xe8f7] = 0
            elif first == 2:
                m[0xda] &= 127
            if last == 2:
                m[0xf1] &= 127
            m[0xdc01] = rows
            cpu.a, cpu.x, cpu.y, cpu.p = 65, 12, 10, 0x30 | carry
            assert machine.call(0xe8ea) is None
            assert m[0xac:0xb0] == pointers
            moved = max(first, 1) * 40
            top = 40 if first == 0 else 0
            expected = text[:top] + text[top+moved:1000] + b" " * moved
            assert m[base:base+1000] == expected, (rom, first, hex(base))
            assert m[0xc6] == (0 if rows == 0xfb else 3)
            results.append((cpu.a, cpu.x, cpu.y, cpu.p, m[0xc6:0xf5], m[0x2a5], m[0xdc00],
                            m[base:base+1024], m[0xd800:0xdc00]))
        assert results[0] == results[1], (hex(base), first, last, carry, rows)
        count += 1
    print(f"SCROL $E8EA: {count} screens, colours, line links and registers match KERNAL 901227-03")
    # SETPNT normally sees rows 0..24. SYS59626 at HOME with a
    # two-row first line can also leave the cursor at $FF.
    for base, carry in product((4, 68, 128, 204), (0, 1)):
        pair = Machine(""), Machine("native")
        for machine in pair:
            machine.memory[0x288] = base
            assert machine.call("cint") is None
        for row in range(256):
            results = []
            for machine in pair:
                cpu = machine.cpu
                cpu.a, cpu.x, cpu.y, cpu.p = 15, row, 18, 0x30 | carry
                assert machine.call("setpnt") is None
                results.append((machine.memory[0xd1:0xd3], cpu.a, cpu.x, cpu.y, cpu.p))
            assert results[0] == results[1], (base, carry, row)
    print("SETPNT: 2048 row offsets and register sets match KERNAL 901227-03")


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


def fin():
    """FIN on decimal and exponent forms, with raw and tokenized signs.
    Compare signed hex against the stock conversion of the decimal value."""
    def parse(machine, text, tokenized=False):
        m = machine.memory
        m[0x73:0x90] = m[0xe3a2:0xe3bf]      # CHRGET and CHRGOT from the KERNAL
        m[0x200:0x280] = bytes(128)
        m[0x200:0x201 + len(text)] = text + b"\0"
        m[0x70] = 0                           # FAC guard byte
        if tokenized:
            m[0x7a:0x7c] = b"\xff\x01"
            error = machine.call("neval")
        else:
            m[0x7a:0x7c] = b"\0\x02"
            machine.call("chrgot")
            error = machine.call("fin")
        return (error, bytes(m[0x61:0x67]), int.from_bytes(m[0x7a:0x7c], "little") - 0x200,
                bytes(m[0x5d:0x68]) + bytes([m[0x70]]))

    stock, native = Machine(""), Machine("native")
    cases = [b"53247", b"1.5", b"1E3", b"-7", b".5", b"1E-3", b"+2", b"1.2E+4", b"1..2", b"1E",
             b"1E+", b"-.5E+5", b"1E-25", b"1E+25", b"5E+-2", b"3.E-1", b"1.5.5", b"..", b"1 E 2"]
    cases += [sign + digits + tail
              for sign, digits, tail in product(
                  (b"", b"+", b"- "),
                  (b"0", b"1", b"255", b"256", b"6399", b"6400", b"63999", b"64000", b"65535", b"65536",
                   b"6 4 0 0 1", b"00000000049152", b"4294967295", b"4294967296", b"99999999999"),
                  (b",", b":", b" .125", b"E-3", b"E+2", b"E\xab3", b"0.99999E-10", b"1E39"))]
    cases += [b"1.70141183E38", b"1.70141184E38", b"9" * 50, b"0" * 75 + b"1", b"4294967295.5"]
    rng = Random(6510)
    for _ in range(600):
        digits = "".join(rng.choice("0123456789") for _ in range(rng.randint(1, 9)))
        mantissa = rng.choice(["", ".", ".5", ".25", ".5.", ".", "..", ""])
        exponent = rng.choice(["", "E3", "E-3", "E+3", "E12", "E-12", "E+12", ".5E7", "E38",
                               "E39", "E-40", "E..2", "E-", "E+"])
        form = rng.choice(["", "-", "+", "--", "-+"]) + digits + mantissa + exponent
        raw = form.encode("ascii")
        cases += [raw, raw.replace(b"+", b"\xaa").replace(b"-", b"\xab")]
    for text in cases:
        assert parse(stock, text) == parse(native, text), text
    count = len(cases)
    for text in (b"$FF", b"12[FF]", b"1.[FF]", b"1E[FF]", b"5$", b"1E\xab25", b"3E\xaa4"):
        assert parse(stock, text) == parse(native, text), text
        count += 1

    def fac(value):
        return parse(stock, str(value).encode())[1]

    for text, value in [(b"[0]", 0), (b"[FF]", 255), (b"[FFFF]", 65535), (b"[7FFF]", 32767),
                        (b"[8000]", 32768), (b"[CDEF]", 52719), (b"[DEF]", 3567),
                        (b"[FDEF]", 65007), (b"[0000FFFF]", 65535), (b"[A B]", 171),
                        (b"-[0]", 0), (b"+[FF]", 255), (b"-[FF]", -255),
                        (b"-[FFFF]", -65535), (b"- [8000]", -32768), (b"[00000]", 0),
                        (b"[\x96]", 0xdef), (b"[C\x96]", 0xcdef), (b"[\x960]", 0xdef0),
                        (b"[00F\x96]", 0xfdef), (b"-[1E2]", -0x1e2)]:
        error, registers, consumed, _ = parse(native, text + b",", tokenized=b"\x96" in text)
        assert error is None and registers == fac(value) and consumed == len(text), (text, registers, consumed)
        count += 1
    # Bad fields are non-numeric to FIN. NEVAL raises the error before
    # an expression can return a partial result to POKE or SYS.
    for text, code in [(b"[10000]", 0x0e), (b"[1000000]", 0x0e), (b"[FFFF0]", 0x0e),
                       (b"[10\x96]", 0x0e), (b"[100\x96]", 0x0e), (b"[1000\x96]", 0x0e),
                       (b"[\x96\x96]", 0x0e), (b"[]", 0x0b), (b"[", 0x0b), (b"[ ]", 0x0b),
                       (b"[[F]", 0x0b), (b"[G]", 0x0b), (b"[.5]", 0x0b), (b"[fffe]", 0x0b),
                       (b"[FF:", 0x0b), (b"[FF", 0x0b), (b"[FFG]", 0x0b), (b"$FF", 0x0b)]:
        actual, _, _, _ = parse(native, text, tokenized=True)
        assert actual == code, (text, actual)
        assert parse(native, text) == parse(stock, text), text
        count += 1
    print(f"{count} FIN/NEVAL conversions (decimal, exponent, tokenized and hex) OK")


def integer_range():
    """Cover both sides of the decimal cutoff as well as every hex value."""
    machine = Machine("native")
    m = machine.memory
    m[0x73:0x90] = m[0xe3a2:0xe3bf]
    for value in range(65536):
        digits = f"[{value:04X}]".encode()
        for entry, literal in (("neval", digits.replace(b"DEF", b"\x96")), ("fin", b"-" + digits),
                               ("neval", str(value).encode())):
            m[0x200:0x201 + len(literal)] = literal + b","
            m[0x14:0x16] = b"\xad\xde"        # pending POKE address
            m[0x61:0x68] = b"\xff" * 7
            m[0x70] = 0xff
            if entry == "neval":
                m[0x7a:0x7c] = b"\xff\x01"
            else:
                m[0x7a:0x7c] = b"\0\x02"
                machine.call("chrgot")
            assert machine.call(entry) is None, (entry, literal)
            expected = integer_fac(-value if entry == "fin" else value)
            assert m[0x61:0x67] == expected and m[0x70] == 0, (entry, literal, m[0x61:0x67])
            assert m[0x7a:0x7c] == bytes([len(literal), 2]) and m[0x14:0x16] == b"\xad\xde", literal
    print("65536 decimal and 131072 hex conversions, including cursor and pending POKE address OK")


def decimal_speed():
    """Measure FRMEVL from entry to RTS with no tokenizer or VICE startup."""
    machines = Machine(""), Machine("native")
    for machine in machines:
        m = machine.memory
        m[0x73:0x90] = m[0xe3a2:0xe3bf]
        m[0x30a:0x30c] = machine.symbols["neval"].to_bytes(2, "little")
    for value in (0, 1, 255, 49152, 63999, 64000, 65535, 65536):
        literal = str(value).encode()
        times = []
        for machine in machines:
            m = machine.memory
            m[0x800:0x801 + len(literal)] = literal + b"\0"
            m[0x7a:0x7c] = b"\0\x08"
            machine.call("chrgot")
            start = machine.cpu.processorCycles
            assert machine.call("frmevl") is None
            times.append(machine.cpu.processorCycles - start)
            assert m[0x61:0x67] == integer_fac(value) and m[0x70] == 0
            assert m[0x7a:0x7c] == bytes([len(literal), 8])
        stock, native = times
        assert native < stock, (value, times)
        print(f"FRMEVL {value:5} {stock:6} {native:6} {stock/native:.3f}x")


def literal_val():
    # $B7B5: VAL with the length in A and the string address in INDEX1.
    # The byte just past the string is temporarily overwritten, including
    # when it falls on the next page. Use a valid hex digit as that byte.
    machine = Machine("native")
    m = machine.memory
    m[0x73:0x90] = m[0xe3a2:0xe3bf]
    fields = [(b"-0063999", -63999), (b"+64000", 64000), (b"6 5 5 3 6", 65536),
              (b"0" * 250 + b"49152", 49152), (b"6400.1E1", 64001), (b"655350E-1", 65535),
              (b"[]", 0), (b"-[G]", 0), (b"[10000]", 0), (b"+[FFF00]", 0),
              (b"[\x96]", 0), (b"[C\x96]", 0), (b"-[FF]\x96", -255), (b"+[DEF]", 3567),
              (b"[" + b"0" * 249 + b"FFFF]", 65535), (b"-[" + b"0" * 247 + b"10000]", 0),
              (b"-[" + b"0" * 248 + b"8000]", -32768), (b"[" + b"0" * 254, 0),
              (b"[FFG]", 0), (b"[FF]G", 255), (b"$FF", 0)]
    cases = list(product(fields, (0x4000, 0x40fc, 0x40ff, 0x4101)))
    for sign, value in product((b"", b"+", b"-", b" - "),
                               (0, 1, 9, 10, 15, 16, 255, 256, 0xdef, 0x7fff, 0x8000, 0xffff)):
        text = sign + f"[{value:X}]".encode()
        cases.append(((text, -value if b"-" in sign else value), 0x40ff))
    for (field, expected), start in cases:
        text = field + b"F:"
        region = slice(start, start + len(text))
        m[region] = text
        m[0x22:0x24] = start.to_bytes(2, "little")
        m[0x7a:0x7c] = b"\xff\x08"
        machine.cpu.a = len(field)
        assert machine.call(0xb7b5) is None, (field, start)
        assert m[region] == text and m[0x7a:0x7c] == b"\xff\x08", (field, start)
        assert m[0x61:0x67] == integer_fac(expected), (field, start)
    print(f"{len(cases)} VAL checks including signs, page crossings and 255-byte strings OK")


if __name__ == "__main__":
    external_fac()
    random_entry()
    clock()
    arithmetic()
    relations()
    tokenizer()
    editor_entries()
    scroll()
    editor()
    memory_moves()
    external_moves()
    fin()
    literal_val()
    decimal_speed()
    integer_range()
