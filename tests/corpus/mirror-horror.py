"""Mirror Horror, keyboard and joystick versions (steini1977/my-home-made-commodore-games,
Unlicense: public domain): file `keyboard ver` on mirror-horror.d64.

Pure BASIC V2: a 40x25 playfield in screen RAM (frame, ten mirrors, ten
enemies, a gun and the player are POKEd, colour RAM at 55296). Turn based:
every key is one turn of a `get` loop (line 604); cursor keys move, SPACE
tilts the mirror under the player, 0/1 pick or place a mirror, RETURN fires
the gun; the beam is traced to the border and the round ends ("good work").
RND(1) only, no TI. The four cursor keys are PETSCII 29, 157, 17 and 145, so
all keys are written to the KERNAL queue with raw monitor commands.
"""
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402

NAME = "mirror-horror.d64"
SOURCES = {NAME: (
    "steini1977/my-home-made-commodore-games/01db03cdff7d2d675edbf769cb8c97446a7fc411/mirror-horror.d64",
    "5866fa7a63c3e34ddb045f93c455c4b84b368ee6a4c78f7343bdd79e3f27f9ca")}
games.SOURCES.update(SOURCES)

# The disk holds the joystick version first; `load"*"` would take that one.
BOOT = 'load"keyboard ver",8\\nrun\\n'
LEFT, RIGHT, UP, DOWN, SPACE, ENTER = 0x9d, 0x1d, 0x91, 0x11, 0x20, 0x0d


def type_keys(*codes):
    """Monitor commands that put raw PETSCII keys into the keyboard queue."""
    return tuple(["> 0277 " + " ".join(f"{c:02x}" for c in codes), f"> 00c6 {len(codes):02x}"])


def scenario():
    # The board below is the stock one: player at (35,9), mirror n at (32,21),
    # the gun at (8,22) pointing right with one enemy in its row.
    yield games.Step("get", 196, " ", "USE MIRROR TO KILL MONSTERS!")
    yield games.Step("get", 604, text="X", commands=type_keys(RIGHT, DOWN, DOWN, DOWN))
    yield games.Step("get", 604, text="X", skip=4, commands=type_keys(LEFT, LEFT, LEFT, LEFT, UP, UP))
    yield games.Step("get", 604, text="X", skip=6, commands=type_keys(*([DOWN] * 11)))
    yield games.Step("get", 604, text="X", skip=11, commands=type_keys(SPACE))    # tilt mirror n -> c
    yield games.Step("get", 604, text="X", skip=1, commands=type_keys(0x30))      # pick it up
    yield games.Step("get", 604, text="X", skip=1, commands=type_keys(UP))
    yield games.Step("get", 604, text="X", skip=1, commands=type_keys(0x31))      # place it again
    yield games.Step("get", 604, text="X", skip=1, commands=type_keys(ENTER))     # fire the gun
    yield games.Step("get", 1070, text="GOOD WORK YOU KILLED", skip=1, commands=type_keys(0x4e))   # N
    yield games.Step("endcon", 1090, text="MORE PLAYS?")


def joystick():
    # Port 2. Take the short route to the mirror at (32,21).
    yield games.stick(146, 2, 16, "USE MIRROR TO KILL MONSTERS!")
    for buttons in [4]*3 + [2]*12:
        yield games.stick(604, 2, buttons)
    # Tilt, pick up, put down, move up, fire the cannon.
    for buttons in (16 | 4, 16 | 2, 16 | 1, 1, 16 | 8):
        yield games.stick(604, 2, buttons)
    yield games.stick(1071, 2, 1, "GOOD WORK YOU KILLED 1 ENEMIES")
    yield games.stick(1071, 2, 16)
    yield games.Step("endcon", 1090, text="MORE PLAYS?")


TESTS = [
    (NAME, scenario, dict(boot=BOOT)),
    (NAME, joystick, dict(boot='load"joystick ver",8\\nrun\\n')),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
