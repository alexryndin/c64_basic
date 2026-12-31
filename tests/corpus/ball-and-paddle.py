"""Ball And Paddle (alejsanc/ball-and-paddle, Apache-2.0): sprite game in BASIC V2.

`ball-and-paddle.bas` is the interpreted source (the `.prg` files in the repository
are MOSpeed compiler output).  Two multicolour sprites are defined from DATA, SID
is programmed for sound, and a BASIC loop moves the ball and the paddle one pixel
per turn, bouncing off the screen edges and testing the VIC sprite collision
register.  Keys J and K (or a joystick in port 1) steer the paddle.
"""
import sys

sys.path.insert(0, "tests")
import games

NAME = "arcade-ball-and-paddle.bas"
games.SOURCES[NAME] = ("alejsanc/ball-and-paddle/56fa86a860d87a064a8d658ae1b639d7a13dd0f3/ball-and-paddle.bas",
                       "043e5209473324d60e5a84b338f0b7c355d7fc400a84f488bc6b2e8300144546")


# The sprite registers and the collision register are the game state; add them.
state = games.state


def paddle_state(ram, name):
    regions = state(ram, name)
    if name == NAME:
        regions["sprites"] = ram[0xD000:0xD010] + ram[0xD015:0xD01C] + ram[0xD025:0xD02C]
        regions["sprite data"] = ram[0x3200:0x3280]
    return regions


games.state = paddle_state


def paddle():
    # X=RND(-TI): the seed comes from the jiffy clock.  Stop at the RND call with
    # line 160 current and give both machines the same argument, -1234, in the FAC.
    yield games.Step("rnd", 160, at_line=True, commands=("> 0061 8a 34 80 00 00 ff",))
    # One GET per turn of the loop; the ball needs about 110 turns to reach the
    # floor.  Steer the paddle with J (left) and K (right) on the way.
    yield games.Step("get", 620, text="POINTS: 0")
    yield games.Step("get", 620, skip=20)
    yield games.Step("get", 620, skip=20)
    yield games.Step("get", 620, "J", skip=20)
    yield games.Step("get", 620, skip=20)
    yield games.Step("get", 620, "K", skip=15)
    yield games.Step("endcon", 710, text="GAME OVER")


def paddle_rally():
    """Another seed (-123) and the paddle parked under the ball by writing its X
    register ($d002) with a monitor command, a real input that the program reads
    back with PEEK(PR) at line 460.  The VIC-II reports the overlap in $d01e, the
    program scores a point and bounces the ball.  The game would then need another
    90 seconds to end, so the scenario stops after the bounce."""
    yield games.Step("rnd", 160, at_line=True, commands=("> 0061 86 ec 00 00 00 ff",))
    yield games.Step("get", 620, text="POINTS: 0")
    yield games.Step("get", 620, skip=30)
    yield games.Step("get", 620, skip=30)
    yield games.Step("get", 620, skip=20)
    # Turn 91: the ball is at X=26, Y=219 on its way down.  Park the paddle there.
    yield games.Step("get", 620, skip=9, commands=("> d002 1a",))
    yield games.Step("get", 620, text="POINTS: 0")
    yield games.Step("get", 620, text="POINTS: 1")
    yield games.Step("get", 620, text="POINTS: 1", skip=10)
    yield games.Step("get", 620, text="POINTS: 1", skip=20)


def joystick():
    # Same seed as the keyboard run. Each poll of port 1 reverses the
    # paddle (X=124 -> 103 -> 124 -> 103) before the ball hits the floor.
    yield next(paddle())
    yield games.Step("get", 620, text="POINTS: 0")
    for buttons in (4, 8, 4):
        yield games.stick(650, 1, buttons)
        yield games.Step("get", 620, skip=20)
    yield games.Step("endcon", 710, text="GAME OVER")


TESTS = [
    (NAME, paddle),
    (NAME, paddle_rally),
    (NAME, joystick),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
