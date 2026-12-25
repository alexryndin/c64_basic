"""Pack BASIC V2's original error strings, including BREAK's embedded NUL."""
from pathlib import Path

rom = Path("build/basic.bin").read_bytes()
stream = 0
bits = 0
for i in range(30):
    offset = int.from_bytes(rom[0x328+2*i:0x32a+2*i], "little") - 0xa000
    for byte in rom[offset:]:
        char = byte & 127
        code = {32: 27, 39: 28, 0: 29}.get(char, char-64)
        assert 1 <= code <= 29
        stream |= code << bits
        bits += 5
        if byte & 128:
            bits += 5  # zero terminates a message
            break
    else:
        raise ValueError(f"Unterminated message {i+1}")
Path("build/messages.bin").write_bytes(stream.to_bytes((bits+7)//8, "little"))
