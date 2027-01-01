"""Time all 30 BASIC error messages in VICE, separately from normal workloads."""
from pathlib import Path

from benchmark import PAL_HZ
from monitor import Machine
from vice import symbol


def measure(rom, number, dest):
    name = f"{rom or 'stock'}-{number}"
    # One direct-mode call per cold boot, with the error number in X.
    with Machine(rom, keybuf=f"poke781,{number}:sys42039\\n", limit=20,
                 log=dest / f"{name}.log") as m:
        m.until(symbol(rom, "nerrox"))
        start = m.cycles
        m.until(symbol(rom, "geterr"))
        read = m.cycles
        m.until(symbol(rom, "stkini"))
        stop = m.cycles
        m.until(symbol(rom, "readyx"))
        m.cmd("bank io")
        ram = m.dump(dest / f"{name}.bin")
        screen = ram[1024:2024], bytes(c & 15 for c in ram[0xd800:0xdbe8])
        return stop - start, stop - read, screen


if __name__ == "__main__":
    dest = Path("build/error-timing")
    dest.mkdir(parents=True, exist_ok=True)
    print("PAL cycles to STKINI           NERROX              GETERR")
    print("Error                stock   native   speed   stock   native   extra ms (NERROX)")
    for number in range(1, 31):
        stock, first, expected = measure("", number, dest)
        native, second, actual = measure("native", number, dest)
        assert actual == expected, (number, dest)
        print(f"{number:5}              {stock:7} {native:8} {stock/native:7.3f}x "
              f"{first:7} {second:8} {1000*(native-stock)/PAL_HZ:9.2f}")
