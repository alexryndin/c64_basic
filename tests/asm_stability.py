"""Exercise the actual two-pass assembler on py65, including rejected input.

Enter through BASIC statement dispatch, stop at NEWSTT or ERROR. Compare the
native and RAM builds with one another and with py65's NMOS instruction table.
Monitor writes as they happen, including writes that leave a byte unchanged.
"""
import argparse
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from random import Random
import re
from string import ascii_uppercase

from differential import Machine


SYNTAX, QUANTITY, MEMORY = 11, 14, 16
START = 0xc000


def word(n):
    return n.to_bytes(2, "little")


class Guard(bytearray):
    # BASIC scratch used by the assembler, PTRGET and conversion to FAC.
    scratch = frozenset((0x07, 0x0b, 0x0c, 0x0d, 0x0e, 0x10, *range(0x22, 0x28),
                         *range(0x2f, 0x33), 0x39, 0x3a, *range(0x45, 0x4d),
                         *range(0x4e, 0x52), *range(0x58, 0x67), 0x70, 0x71, 0x72, 0x7a, 0x7b))

    def __setitem__(self, addr, value):
        if isinstance(addr, int):
            phase = self[0x0b]
            if addr == 0x0b and value:
                assert phase == 0 and value == 1, "invalid pass transition"
                self.end = int.from_bytes(self[0x4b:0x4d], "little")
            elif START <= addr < 0xd000:
                assert phase == 1, "code written on pass one"
                assert addr == self.origin + len(self.code) < self.end, "invalid code write"
                self.code.append(value)
            elif 0x100 <= addr <= 0x1ff:
                assert 0x100 <= addr <= 0x100 + self.sp, "stack wrapped or caller overwritten"
            elif self.table <= addr < self.top and phase == 0:
                assert addr not in self.entries, "symbol overwritten"
                self.entries.add(addr)
            elif self.variables <= addr < self.variables + self.exports * 7 and phase == 1:
                assert addr < self.table, "export overlaps a live symbol"
            else:
                assert addr in self.scratch, f"unexpected write ${addr:04X}"
                if 0x2f <= addr <= 0x32:
                    assert phase and self.exports, "BASIC allocator changed unexpectedly"
        super().__setitem__(addr, value)


class ExhaustionGuard(Guard):
    """Track the last PTRGET in tests that deliberately exhaust BASIC RAM."""
    invalidated = None

    def __getitem__(self, addr):
        if self.invalidated and isinstance(addr, int):
            assert not self.table <= addr < self.top, "read from invalidated symbol table"
        return super().__getitem__(addr)

    def __setitem__(self, addr, value):
        if isinstance(addr, int) and self[11] == 1:
            if addr in (0x33, 0x34):
                # With no strings, collection resets FRETOP to MEMSIZ.
                assert value == word(self.top)[addr-0x33]
                self.invalidated = "collection"
                return bytearray.__setitem__(self, addr, value)
            if addr == 0x53:
                # Stock BASIC scans scalars (7 bytes) then string arrays (3).
                assert self.invalidated == "collection" and value in (7, 3)
                return bytearray.__setitem__(self, addr, value)
            if self.table <= addr < self.top:
                # The allocator can move into the temporary table before
                # ROOM notices. No lookup is safe after the first overlap.
                assert addr < self.variables + self.exports*7
                self.invalidated = "overlap"
                return bytearray.__setitem__(self, addr, value)
        super().__setitem__(addr, value)


class Assembler:
    def __init__(self, native, guard=Guard):
        machine = Machine("native" if native else "")
        m = machine.memory
        m[0x73:0x90] = m[0xe3a2:0xe3bf]  # CHRGET, CHRGOT and seed
        m[0x16] = 0x19  # TEMPPT points to the empty temporary string stack
        self.top = 0xa000 if native else 0x9b00
        if native:
            self.entry = machine.symbols["ngone"]
        else:
            image = Path("build/inline.bin").read_bytes()
            m[self.top:self.top+len(image)] = image
            # Run the installer once, then use the installed IGONE vector.
            assert machine.call(self.top) is None
            self.entry = int.from_bytes(m[0x308:0x30a], "little")
        self.cpu = machine.cpu
        self.mem = self.cpu.memory = guard(m)
        self.stop = machine.symbols["newstt"]
        self.error = machine.symbols["error"]
        self.initial = bytes(m)

    def run(self, lines, origin=START, *, sp=0xfb, base=0x801, free=None):
        m, cpu = self.mem, self.cpu
        m[:] = self.initial
        pos = base
        definitions = 0
        exports = set()
        block_end = None
        for i, line in enumerate(lines, 1):
            # The ! prefix makes BASIC store the rest of each line verbatim.
            row = word(i*10) + b"! " + line.encode("latin1") + b"\0"
            end = pos + 2 + len(row)
            m[pos:end] = word(end) + row
            pos = end
            if block_end is None:
                # Mutations may produce a valid export or an earlier END.
                if re.match(r" *[A-Z]+[:=]", line):
                    definitions += 1
                if match := re.match(r" *[A-Z]+: *([A-Z]+)", line):
                    exports.add(match[1][:2])
                # Only NUL ends a tokenized line. $0A can occur in a
                # PETSCII comment just like any other nonzero byte.
                if line.partition(";")[0].strip(" ") == "END":
                    block_end = pos-1
        m.variables = pos + 2
        m.top = self.top if free is None else m.variables + free
        assert m.variables <= m.top <= self.top
        m.origin, m.exports, m.sp = origin, len(exports), sp
        m.table = max(m.variables, m.top - 4*definitions)
        m.entries, m.code, m.end = set(), bytearray(), None
        m[0x2b:0x35] = word(base) + word(m.variables)*3 + word(m.top)
        m[0x37:0x3b] = word(m.top) + word(10)
        m[0x7a:0x7c] = word(base + 3)
        cpu.pc, cpu.sp, cpu.p = self.entry, sp, 0x30
        cpu.a, cpu.x, cpu.y = 0, 0, 0
        # LOOKUP scans earlier names backwards; a common suffix can cost
        # several instructions per character per previously defined name.
        budget = max(50000 + 5000*len(lines), 6 * definitions * sum(map(len, lines)))
        for _ in range(budget):
            if cpu.pc == self.error:
                assert cpu.x in (SYNTAX, QUANTITY, MEMORY), f"unexpected error {cpu.x}"
                return cpu.x, int.from_bytes(m[57:59], "little"), m[11]+1, bytes(m.code)
            if cpu.pc == self.stop:
                assert cpu.sp == sp, "unbalanced stack"
                assert m[11] == 1 and m.end == origin + len(m.code), "pass lengths differ"
                assert int.from_bytes(m[0x4b:0x4d], "little") == m.end, "wrong final PC"
                assert m[0x50:0x52] == word(m.table), "wrong symbol table base"
                assert m.entries == set(range(m.table, m.top)), "incomplete symbol table"
                assert int.from_bytes(m[0x7a:0x7c], "little") == block_end, "wrong block end"
                assert m[0x2f:0x33] == word(m.variables + 7*m.exports)*2, "wrong variable count"
                return None, None, 2, bytes(m.code)
            cpu.step()
        raise AssertionError(f"step limit at ${cpu.pc:04X}")


def block(*lines, origin=START):
    return (f"ORG ${origin:04X}", *lines, "END")


def compare(pair, lines, origin=START, **options):
    first, second = [machine.run(lines, origin, **options) for machine in pair]
    assert first == second, ("builds differ", first, second)
    return first


def matrix(pair):
    # Independent of the tables used to build the ROMs. Include short
    # operands promoted to absolute and names that must never be shortened.
    isa = {item: op for op, item in enumerate(pair[0].cpu.disassemble) if item[0] != "???"}
    assert len(isa) == 151
    forms = [
        ("", "imp", b""), ("#$FE", "imm", b"\xfe"),
        ("$FE", "zpg", b"\xfe"), ("$FE,X", "zpx", b"\xfe"), ("$FE,Y", "zpy", b"\xfe"),
        ("($FE,X)", "inx", b"\xfe"), ("($FE),Y", "iny", b"\xfe"),
        ("$C012", "abs", b"\x12\xc0"), ("$C012,X", "abx", b"\x12\xc0"),
        ("$C012,Y", "aby", b"\x12\xc0"), ("($C012)", "ind", b"\x12\xc0"),
        ("($FE)", "ind", b"\xfe\0"), ("Z", "abs", b"\xfe\0"),
        ("Z,X", "abx", b"\xfe\0"), ("Z,Y", "aby", b"\xfe\0"),
        ("#Z", "imm", b"\xfe"), ("(Z,X)", "inx", b"\xfe"), ("(Z),Y", "iny", b"\xfe"),
        ("Z-1", "abs", b"\xfd\0"), ("Z-1,X", "abx", b"\xfd\0"),
        ("Z-1,Y", "aby", b"\xfd\0"), ("#Z-1", "imm", b"\xfd"),
    ]
    seen = set()
    names = sorted({name for name, mode in isa})
    for name, (operand, mode, data) in product(names, forms):
        line = (name + " " + operand).rstrip()
        if mode == "imp" and (name, "acc") in isa:
            mode = "acc"
        if mode in ("zpg", "zpx", "zpy") and (name, mode) not in isa:
            mode = {"zpg": "abs", "zpx": "abx", "zpy": "aby"}[mode]
            data += b"\0"
        error = SYNTAX
        if mode == "abs" and (name, "rel") in isa:
            error = QUANTITY
            if operand == "$C012":
                mode, data = "rel", b"\x10"
        op = isa.get((name, mode))
        actual = compare(pair, block(line, "Z=$FE"))
        if op is not None:
            seen.add(op)
            assert actual == (None, None, 2, bytes([op])+data), (line, actual)
        else:
            assert actual[:2] == (error, 20) and not actual[3], (line, actual)
    assert len(seen) == 151
    print(f"{len(names)*len(forms)} mnemonic/operand pairs, all 151 NMOS encodings OK")


def bounds(pair):
    for op, (name, mode) in enumerate(pair[0].cpu.disassemble):
        if mode != "rel":
            continue
        for origin, delta in product((0xc000, 0xc0fe, 0xc0ff, 0xcffe), (-129, -128, -1, 0, 127, 128)):
            destination = origin + 2 + delta
            lines = block(name + " DEST", f"DEST=${destination:04X}", origin=origin)
            actual = compare(pair, lines, origin)
            if -128 <= delta <= 127:
                assert actual == (None, None, 2, bytes((op, delta & 255))), (lines, actual)
            else:
                assert actual == (QUANTITY, 20, 2, b""), (lines, actual)
    for operand in ("LDA #BIG", "LDA (BIG),Y", "LDA (BIG,X)", "BEQ FAR", "BNE $C083"):
        lines = block("NOP", operand, "BIG=256", "FAR=$C083")
        # A previous completed instruction may remain, but the rejected
        # instruction must not even write an opcode over an old operand.
        actual = compare(pair, lines)
        assert actual == (QUANTITY, 30, 2, b"\xea"), (lines, actual)
    for origin in (0, 1, 0xbfff, 0xc000, 0xcffd, 0xcffe, 0xcfff, 0xd000, 0xffff):
        for size in range(5):
            lines = block('TEXT "' + "X"*size + '"', origin=origin)
            actual = compare(pair, lines, origin)
            if not size or START <= origin and origin+size <= 0xd000:
                assert actual == (None, None, 2, b"X"*size), (lines, actual)
            else:
                assert actual == (QUANTITY, 20, 1, b""), (lines, actual)
    lines = block(*(['TEXT "' + "X"*64 + '"'] * 64))
    assert compare(pair, lines) == (None, None, 2, b"X"*4096)
    assert compare(pair, (*lines[:-1], "NOP", "END")) == (QUANTITY, 660, 1, b"")
    for base, sp, count in product((0x801, 0x8ff, 0x7ffe, 0x80fc), (0x40, 0xfb), (1, 3, 10)):
        names = ["PREFIX" + chr(65+i) for i in range(count)]
        lines = block("JMP " + names[-1], *(n+":" for n in names), "RTS")
        for extra in (-1, 0, 1):
            actual = compare(pair, lines, base=base, sp=sp, free=count*4+extra)
            expected = (MEMORY, 20+count*10, 1, b"") if extra < 0 else (None, None, 2, b"\x4c\x03\xc0\x60")
            assert actual == expected, (base, count, extra, actual)
        # A new variable needs seven more bytes. A second export to
        # the same two-letter BASIC name must reuse that variable.
        lines = block(*(n+":"+n[6:]+"X" for n in names), "RTS", "LAST:AXYZ", "JMP PREFIXA")
        actual = compare(pair, lines, base=base, sp=sp, free=count*11+4)
        assert actual == (None, None, 2, b"\x60\x4c\x00\xc0"), actual
        for machine in pair:
            m = machine.mem
            assert m[m.variables:m.variables+7] == b"AX\x90\x40\x01\0\0"  # $C001
    print("Branch edges, 4096/4097 bytes, stack and symbol table boundaries OK")


def symbols(pair):
    # Distinguish an exact match, an almost identical name, and a prefix.
    # Vary the start of the listing so the name can cross a page boundary.
    for n in range(1, 69):
        name, other, longer = "A"*n, "A"*(n-1)+"B", "A"*n+"B"
        lines = block("LDA #"+name, "LDA #"+other, "JMP "+longer, other+"=42",
                      longer+":D", "RTS", name+"=99", origin=0xc0fe)
        actual = compare(pair, lines, 0xc0fe, base=0x7fff-n%24)
        assert actual == (None, None, 2, bytes.fromhex("a963 a92a 4c05c1 60")), (n, actual)
        for duplicate in (name, other, longer):
            lines = block(name+"=23", other+":", longer+"=2", duplicate+":")
            assert compare(pair, lines, base=0x8001-n) == (SYNTAX, 50, 1, b""), duplicate

    # Over two pages of entries. Every pair of names shares the suffix
    # that the backwards comparison must scan before seeing a difference.
    names = [chr(65+i//26)+chr(65+i%26)+"SHORTSUFFIX" for i in range(129)]
    lines = block(*(f"{name}={i}" for i, name in enumerate(names)),
                  *("TEXT "+name for name in reversed(names)))
    base = 0x8fe
    actual = compare(pair, lines, base=base, free=4*len(names))
    assert actual == (None, None, 2, bytes(reversed(range(129)))), actual
    for machine in pair:
        m = machine.mem
        pos = base + 7 + len(lines[0])
        for i, line in enumerate(lines[1:1+len(names)]):
            slot = m.top - 4*(i+1)
            assert m[slot:slot+4] == word(pos+6) + word(i), (slot, line)
            pos += 7 + len(line)

    # PTRGET accepts raw letters here, even when the name would be a
    # keyword in a normal BASIC line. TI and ST are system variables.
    for size in (1, 2):
        for letters in product(ascii_uppercase, repeat=size):
            target = "".join(letters)
            lines = block("HERE:"+target, origin=0xdead)
            result = compare(pair, lines, 0xdead, free=11)
            if target in ("ST", "TI"):
                assert result == (SYNTAX, 20, 2, b""), target
                continue
            assert result == (None, None, 2, b""), target
            scalar = target.encode().ljust(2, b"\0") + bytes.fromhex("90 5e ad 00 00")
            for machine in pair:
                m = machine.mem
                assert m[m.variables:m.table] == scalar, target
    print("68 name lengths, 204 duplicates, 129 symbol records and 702 BASIC names OK")


def export_shortage():
    pair = Assembler(True, ExhaustionGuard), Assembler(False, ExhaustionGuard)
    for count in (1, 2):
        lines = block("FIRST:D", "NOP", *(["LAST:E"] if count == 2 else []), "JMP FIRST")
        for free in range(11*count):
            for machine in pair:
                machine.mem.invalidated = None
            result = compare(pair, lines, free=free)
            if free < 4*count:
                expected = (MEMORY, 20 if free < 4 else 40, 1, b"")
                reason = None
            elif free <= 7:
                expected = (MEMORY, 20, 2, b"")
                reason = "collection"
            else:
                first_fits = free >= 4*count + 7
                expected = (MEMORY, 40 if first_fits else 20, 2, b"\xea" if first_fits else b"")
                reason = "overlap"
            assert result == expected, (count, free, result)
            for machine in pair:
                m = machine.mem
                assert m.invalidated == reason, (count, free, m.invalidated)
                if result[3]:
                    assert m[m.variables:m.variables+7] == b"D\0\x90\x40\0\0\0"
    print("33 memory shortages: no symbol reads after collection or a failed export")


TEMPLATES = ("LDA #K", "JMP (TARGET)", "BNE TARGET", "STA $D020,X", "LDA ($FE,X)",
             "LDA (K),Y", 'TEXT "A;:",K,%110', "TEXT TARGET-START", "TOKEN=$ABCD",
             "END ; DONE", "ADC #255", "TEXT $00,1,2", "BEQ $C001")


def mutated(line):
    return block("K=42", "START:", line, "TARGET:", "RTS"), None


def byte_edits(byte):
    """Insert and replace one byte at every position, including after the last."""
    for template in TEMPLATES:
        for i in range(len(template)+1):
            yield mutated(template[:i] + chr(byte) + template[i:])
            if i < len(template):
                yield mutated(template[:i] + chr(byte) + template[i+1:])


def mutations(seed):
    rng = Random(seed)
    # Each explicit fault has a known diagnosis. Other single-byte edits
    # may remain legal; compare both parsers, pass sizes and every write.
    bad = [("LDA #", SYNTAX), ("STA #1", SYNTAX), ("JMP (X-1)", SYNTAX),
           ("ABC=65536", QUANTITY), ("LDA #%102", SYNTAX), ("TEXT 1,,2", SYNTAX),
           ('TEXT "OPEN', SYNTAX), ("JMP UNKNOWN", SYNTAX), ("TARGET:", SYNTAX),
           ("TEXT K-256", QUANTITY), ("LDA #TARGET", QUANTITY), ("LDA (TARGET),Y", QUANTITY),
           ("BNE 0", QUANTITY), ("LDX #$100", QUANTITY), ("LDY $10000", QUANTITY),
           ("TEXT K,256", QUANTITY), ("LDA 1-2", QUANTITY), ("BNE TARGET,Y", SYNTAX)]
    for line, error in bad:
        yield block("TARGET:", "K=42", line, "NOP"), error
    alphabet = ' AXYZ0129$%#()=,;:"!+-\x01\x7f\x80\x96\xff'
    for template in TEMPLATES:
        for i in range(len(template)):
            for n in (0, 1, 2):
                replacement = "" if n == 0 else rng.choice(alphabet)
                line = template[:i] + replacement + template[i+(n != 2):]
                yield mutated(line)


def minimize(lines, fails):
    """Keep the original failure while removing whole lines and characters."""
    for i in reversed(range(1, len(lines)-1)):
        trial = lines[:i]+lines[i+1:]
        if fails(trial):
            lines = trial
    for i in range(1, len(lines)-1):
        for j in reversed(range(len(lines[i]))):
            trial = lines[:i] + (lines[i][:j]+lines[i][j+1:],) + lines[i+1:]
            if fails(trial):
                lines = trial
    return lines


def batch(seed, all_bytes=False):
    pair = Assembler(True), Assembler(False)
    rejected = 0
    cases = byte_edits(seed) if all_bytes else mutations(seed)
    for i, (lines, error) in enumerate(cases):
        try:
            result = compare(pair, lines)
            if error is not None:
                assert result[:2] == (error, 40), ("wrong diagnosis", error, result)
            rejected += result[0] is not None
        except AssertionError as exc:
            def same_failure(trial):
                # Only reduce failures independent of the original line
                # numbers. A deleted fault cannot retain an expected error.
                try:
                    compare(pair, trial)
                except AssertionError as other:
                    return other.args == exc.args
                return False
            short = minimize(lines, same_failure)
            tag = f"byte-{seed:02x}" if all_bytes else f"seed-{seed}"
            out = Path(f"build/generated/asm-fault-{tag}-{i}")
            out.mkdir(parents=True, exist_ok=True)
            for name, case in (("original", lines), ("reduced", short)):
                listing = "".join(f"{n*10} ! {s}\n" for n, s in enumerate(case, 1))
                (out / f"{name}.bas").write_bytes((listing+"RUN\n").encode("latin1"))
            raise AssertionError(f"{tag}, case {i}, {short!r}: {exc}, see {out}") from exc
    return i+1, rejected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--count", type=int)
    parser.add_argument("--all-bytes", action="store_true", help="sweep PETSCII $01..$FF instead of seeds")
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    if args.all_bytes:
        if args.seed is not None or args.count is not None:
            parser.error("--all-bytes cannot be combined with --seed or --count")
        cases = range(1, 256)
        description = "PETSCII $01..$FF"
    else:
        seed = 6510 if args.seed is None else args.seed
        count = 32 if args.count is None else args.count
        cases = range(seed, seed+count)
        description = f"seeds {seed}..{seed+count-1}"
    if not cases or args.jobs < 1:
        parser.error("count and jobs must be positive")
    pair = Assembler(True), Assembler(False)
    matrix(pair)
    bounds(pair)
    symbols(pair)
    export_shortage()
    with get_context("spawn").Pool(min(len(cases), args.jobs)) as pool:
        totals = pool.starmap(batch, ((n, args.all_bytes) for n in cases))
    print(f"{sum(n for n, _ in totals)} assembler cases, {sum(n for _, n in totals)} rejected, "
          f"{description}: native and RAM agree")
