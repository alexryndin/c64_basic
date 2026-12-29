from pathlib import Path
import re

build = Path("build")
rom = (build / "basic.bin").read_bytes()
assert len(rom) == 8192
assert rom[0x1f53:0x1f71] == b"\xaa"*30
print("BASIC 901226-01: 8192 bytes, including PATCHS $BF53-$BF70 (30 bytes)")

listing = (build / "inline.lst").read_text()
sections = ["install", "tokenize", "dispatch", "assemble", "text", "instruction",
            "finish", "found", "emitbyte", "expression", "operand", "address",
            "number", "identifier", "define", "lookup", "keys", "keyword", "letter0"]
# Use the order in the RAM listing, even when routines move in the source.
starts = sorted((int(re.search(rf"^([0-9A-F]+)r .+ {label}:", listing, re.M)[1], 16), label)
                for label in sections)
size = (build / "inline.bin").stat().st_size
assert starts[0] == (0, "install") and starts[-1][1] == "letter0"
for (start, label), (end, _) in zip(starts, starts[1:] + [(size, "")]):
    assert start < end, label
    print(f"  {label:12} {end-start:4} bytes")
print(f"RAM prototype: {size} bytes including {size-starts[-1][0]} bytes of opcode tables")
