"""L-Game (justforthefunofit/l-game, GPL-3.0), `l-game-v6.prg`.

Pure BASIC V2 with sprites (shapes READ/POKEd, no SYS), no RND, no TI. The
game reads joystick 1 with `j=255-peek(56321)` in line 1590.
"""
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402

NAME = "l-game-v6.prg"
SOURCES = {NAME: (
    "justforthefunofit/l-game/f844b51d0defcd99aee95738ff51e2f0f7a13967/l-game-v6.prg",
    "60371b70fccf971843093716defb73782ed5810e88290be9b0d2adc48cf8fe96")}
games.SOURCES.update(SOURCES)


def scenario():
    yield games.Step("get", 6020, " ", "PRESS ANY KEY TO START THE GAME")
    yield games.Step("newstt", 1250, text="JUST FOR THE FUN OF IT PRESENTS L-GAME", at_line=True)
    yield games.Step("newstt", 1600, text="UP TO YOU", at_line=True)   # after PEEK(56321)
    # Move right through X=255 to the clamp at 296, back to X=216,
    # then down to Y=120. Select a cell, release and move up twice.
    for buttons in [8]*40 + [4]*16 + [2]*8 + [16, 0, 1, 1]:
        yield games.stick(1590, 1, buttons)
    yield games.Step("newstt", 1280, at_line=True)


_state = games.state


def state(ram, name):
    """The harness regions plus the pointer sprite (shape at 832, pointer 2040).
    Until the program sets the pointer it holds VICE's random power-on RAM,
    which differs between the two emulator processes."""
    regions = _state(ram, name)
    if name == NAME:
        regions["sprite data"] = ram[0x0340:0x0380]
        if int.from_bytes(ram[57:59], "little") != 6020:    # set at line 2440, after the title
            regions["sprite data"] += ram[0x07f8:0x07fa]
        regions["vic"] = (ram[0xd000:0xd002] + ram[0xd010:0xd011] + ram[0xd015:0xd016]
                          + ram[0xd01c:0xd01f] + ram[646:647])
        if int.from_bytes(ram[57:59], "little") == 1280:
            assert ram[0xd000:0xd002] == bytes([216, 110]) and not ram[0xd010] & 1
            assert ram[0xd954] & 15 == 1   # the selected cell is white
    return regions


games.state = state


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
