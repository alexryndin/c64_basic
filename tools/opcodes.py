"""Generate shared addressing-mode rows for the documented NMOS 6510 ISA."""

# implied (including accumulator), relative, immediate, zp, zp,X, zp,Y,
# (zp,X), (zp),Y, absolute, absolute,X, absolute,Y, (absolute)
rows = {}
for name, op in zip("ORA AND EOR ADC STA LDA CMP SBC".split(), range(0, 256, 32)):
    rows[name] = dict(zip("izxypaXY", [op+n for n in (9,5,21,1,17,13,29,25)]))
del rows["STA"]["i"]
for name, op in zip("ASL ROL LSR ROR DEC INC".split(), [0,32,64,96,192,224]):
    rows[name] = dict(zip("zxaX", [op+n for n in (6,22,14,30)]))
    if op < 128:
        rows[name]["s"] = op+10
for name, op in zip("BPL BMI BVC BVS BCC BCS BNE BEQ".split(), range(16, 256, 32)):
    rows[name] = {"r": op}
for item in """BRK00 PHP08 CLC18 PLP28 SEC38 RTI40 PHA48 CLI58 RTS60 PLA68
SEI78 DEY88 TXA8A TYA98 TXS9A TAYA8 TAXAA CLVB8 TSXBA INYC8 DEXCA CLDD8
INXE8 NOPEA SEDF8""".split():
    rows[item[:3]] = {"s": int(item[3:], 16)}
rows.update(
    BIT=dict(z=0x24,a=0x2c), JMP=dict(a=0x4c,j=0x6c), JSR=dict(a=0x20),
    LDX=dict(i=0xa2,z=0xa6,w=0xb6,a=0xae,Y=0xbe),
    LDY=dict(i=0xa0,z=0xa4,x=0xb4,a=0xac,X=0xbc),
    STX=dict(z=0x86,w=0x96,a=0x8e), STY=dict(z=0x84,x=0x94,a=0x8c),
    CPX=dict(i=0xe0,z=0xe4,a=0xec), CPY=dict(i=0xc0,z=0xc4,a=0xcc))

if __name__ == "__main__":
    assert len(rows) == 56 and len({v for r in rows.values() for v in r.values()}) == 151
    # Single-byte instructions and branches need no row pointer.
    # The order lets the decoder reuse the packed implied mnemonics instead
    # of storing a separate 23-byte table of mode offsets. Check the mapping
    # below against the independently generated lists of official modes.
    implied = ("PHP DEX TAX SEC CLV CLI TSX RTS PHA SEI TXS CLC TXA "
               "PLP PLA TYA DEY TAY CLD SED INX NOP BRK RTI INY").split()
    branches = sorted(n for n, r in rows.items() if set(r) == {"r"})
    general = ("ORA AND EOR JMP DEC CPX ADC ASL LDA CMP ROL STY "
               "SBC CPY STA JSR BIT STX LDX LSR INC ROR LDY").split()
    names = implied + branches + general
    assert set(names) == rows.keys() and len(names) == 56
    assert all(set(rows[n]) == {"s"} for n in implied)
    print("first_branch =", len(implied))
    print("first_general =", len(implied + branches))
    modes = "srizxwyp---aXYj"
    bases, patterns = [], []
    for name in names:
        row = rows[name]
        base = min(row.values())
        bases.append(base)
        if name in implied or name in branches:
            continue
        # Low nibble = mode; high nibble = opcode difference / 4.
        pattern = []
        for m, opcode in sorted(row.items()):
            delta = opcode - base
            assert delta % 4 == 0 and 0 <= delta <= 60
            pattern.append(delta * 4 + modes.index(m))
        patterns.append(frozenset(pattern))
    # Share suffixes: e.g. STA starts after the immediate entry of LDA.
    # Descending size lets one row encode several strict subsets.
    table, starts = [], {}
    ordered = sorted(set(patterns), key=lambda p: (-len(p), sorted(p)))
    for row in ordered:
        if row in starts:
            continue
        while row:
            starts[row] = len(table)
            suffix = next((p for p in ordered if p < row and p not in starts), frozenset())
            # The base opcode (zero delta) ends each row, including shared
            # suffixes, so the decoder never needs a separate sentinel.
            table.extend(sorted(row - suffix, reverse=True))
            row = suffix
    offsets = [starts[p] for p in patterns]
    assert len(table) <= 256
    for row, start in zip(patterns, offsets):
        end = next(i for i in range(start, len(table)) if table[i] < 16)
        assert set(table[start:end + 1]) == row
    print("mnemonics =", len(names))
    # A..Z map to 1..26. Three letters fit in 15 bits.
    packed = [sum((ord(c)-64) << (1+5*i) for i, c in enumerate(n)) for n in names]
    for i, offset in enumerate(offsets):
        x = i + len(implied) + len(branches)
        assert ((x ^ (packed[i] >> 8)) & 31) == offset + 3, (names[x], offset)
    for label, data in [("letter0", [p & 255 for p in packed]),
                        ("letter1", [p >> 8 for p in packed]),
                        ("bases", bases),
                        ("patterns", table)]:
        print(f'.ifdef NATIVE\n    .segment "OP_{label}"\n.endif')
        print(label + ": .byte " + ",".join(map(str, data)))
    print("row_index = letter1 - first_general")
