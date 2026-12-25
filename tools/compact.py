from pathlib import Path

build = Path("build")
image = bytearray((build / "basic.bin").read_bytes())
patch = (build / "messages.patch").read_bytes()
assert len(patch) == 0x462-0x19e
image[0x19e:0x462] = patch
image[0x1f52] = 0  # checksum.py expects a blank adjustment byte
(build / "compact.bin").write_bytes(image)
for start, stop in [(0x19e, 0x364), (0x43a, 0x462)]:
    free = len(image[start:stop]) - len(image[start:stop].rstrip(b"\xaa"))
    print(f"Free ${0xa000+stop-free:04X}-${0xa000+stop-1:04X}: {free} bytes")
