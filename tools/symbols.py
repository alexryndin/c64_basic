from pathlib import Path

symbols = {}
for line in Path("build/rom.lbl").read_text().splitlines():
    _, address, name = line.split()
    symbols.setdefault(name.lstrip("."), set()).add(int(address, 16))

for name in ("ncrnch str1 ngone1 newstt snerr fcerr omerr chrget chrgot txtptr endchr "
             "curlin icrnch igone strend fretop initcz initms ready "
             "ptrget forpnt facmoh facho floatc movvf").split():
    address, = symbols[name]
    prefix = "rom_" if name in {"newstt", "snerr", "fcerr", "omerr", "chrget", "chrgot"} else ""
    print(f"{prefix}{name} = ${address:04x}")
