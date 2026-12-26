"""DiskSumo (Chris Pressey, Cat's Eye Technologies, Unlicense): a 3008-byte
pure BASIC V2 disk utility that copies a whole disk to another computer over
RS-232 (XMODEM). Menu keys: T terminal, D directory, E error status, B begin
dump, Q quit.

T and B need the user port and cannot be driven headlessly; D (directory via
OPEN 1,8,0,"$0" and GET#1) and E (command channel, INPUT#14) use the real
emulated 1541 and are deterministic. No RND, no machine code.
"""
import sys
sys.path.insert(0, "tests")
import games

games.SOURCES["board-disksumo.prg"] = (
    "catseye/DiskSumo/a1c1c24277726a46bb2e852b2afb619c34c1eeab/bin/disksumo.prg",
    "050c6e876f9fb8ad24cac1046d045e904425b1cb56287fe86f4380ba64d78847")

MENU = "DISKSUMO V1.0, JUL 26 2007"
CONTINUE = "PRESS ANY KEY TO CONTINUE"

# Line 8910 moves the top of BASIC to $6000 before OPEN 4,2,3 makes the KERNAL
# reserve its two 256-byte RS-232 buffers at $9e00 (FRETOP). The string
# temporaries of the OPEN statement live below $6000, so games.state()'s
# "strings" range [FRETOP, $a000) is exactly those never-written buffers, which
# still hold VICE's random power-on pattern (two stock runs differ there too:
# build/known/disksumo). Compare the real string bytes instead.
_harness_state = games.state


def state(ram, name):
    regions = _harness_state(ram, name)
    memsiz = int.from_bytes(ram[0x35:0x37], "little")
    regions["strings"] = ram[memsiz:0x6000]
    return regions


games.state = state


def menu(key):
    return games.Step("get", 9200, key, MENU, at_line=True)


def disksumo():
    yield menu("X")                                    # unknown key: the menu again
    yield menu("D")
    yield games.Step("get", 9510, " ", '0 "GAMES " 64 2A 12 "BOARD-DISKSUMO" PRG 652 BLOCKS FREE. ' + CONTINUE,
                     at_line=True)
    yield menu("E")
    yield games.Step("get", 9510, " ", "0 OK 0 0 " + CONTINUE, at_line=True)
    yield menu("Q")
    yield games.Step("end", 15099, text=MENU)
    yield games.Step("inlin", 15099, text="READY.")


TESTS = [
    ("board-disksumo.prg", disksumo),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
