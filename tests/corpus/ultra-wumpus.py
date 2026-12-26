"""Ultra Wumpus (laamella-gad/ultra-wumpus, no licence file, "(c) 2017 !laamella gad!").

Pure BASIC V2, no SYS/POKE except the border colour. A radar hunt on an open
plane: distance to the wumpus, then a number of steps and a direction (n/s/w/e).
Every turn draws four RND(0) flavour messages and every move two more for the
wumpus's walk, so the counts per stop are fixed and the CIA bytes are replayed
on native. Zero or negative steps are the game's own cheat (they print the
vector to the wumpus), `t` at the direction prompt is the second cheat and wins.
"""
import sys
sys.path.insert(0, "tests")
sys.path.insert(0, "tests/corpus")
import games  # noqa: E402

NAME = "text-ultrawumpus.bas"
SOURCES = {NAME: (
    "laamella-gad/ultra-wumpus/288283e41597d8db06ac799553c65d6bcac5e628/ultrawumpus.bas",
    "a2cfae424f772f2653ccaa0c6c91d003c234b8ab18a018b9ab8c4da174492500")}
games.SOURCES.update(SOURCES)


def scenario():
    yield games.Step("get", 110, " ", "TOUCH KEY", random_calls=2)        # line 100: wumpus position
    yield games.Step("input", 250, "0\r", "STEPS AWAY FROM WUMPUS", random_calls=4)
    yield games.Step("input", 250, "3\r", "WUMPUS:")                       # cheat: vector
    yield games.Step("get", 270, "N", "HOW MANY STEPS YOU WALK? 3")
    yield games.Step("input", 250, "0\r", "STEPS AWAY FROM WUMPUS", random_calls=6)
    yield games.Step("input", 250, "1\r", "WUMPUS:")
    yield games.Step("get", 270, "Z", "WHERE? (N,S,W,E)")
    yield games.Step("get", 270, "E", "NO...")            # invalid key
    yield games.Step("input", 250, "-1\r", "STEPS AWAY FROM WUMPUS", random_calls=6)
    yield games.Step("input", 250, "2\r", "WUMPUS:")
    yield games.Step("get", 270, "T", "WHERE? (N,S,W,E)")
    yield games.Step("get", 550, " ", "YES YOU HAVE CAUGHT WUMPUS")        # the `t` cheat wins
    yield games.Step("get", 110, " ", "TOUCH KEY", random_calls=2)         # `run`: a new game


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
