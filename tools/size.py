from pathlib import Path
import re

build = Path("build")
rom = (build / "basic.bin").read_bytes()
assert len(rom) == 8192
assert rom[0x1f53:0x1f71] == b"\xaa"*30
print("BASIC 901226-01: 8192 bytes, including PATCHS $BF53-$BF70 (30 bytes)")

listing = (build / "inline.lst").read_text()
sections = ["install", "tokenize", "dispatch", "assemble", "finish", "text",
            "found", "operand", "number", "identifier", "keys", "letter0"]
starts = [int(re.search(rf"^([0-9A-F]+)r .+ {label}:", listing, re.M)[1], 16)
          for label in sections]
size = (build / "inline.bin").stat().st_size
assert starts == sorted(starts)
for label, start, end in zip(sections, starts, starts[1:] + [size]):
    print(f"  {label:12} {end-start:4} bytes")
print(f"RAM prototype: {size} bytes including {size-starts[-1]} bytes of opcode tables")
