"""Dice roller (e-sim/BASIC_games, no licence file): a complete small program.

Pure BASIC V2 with integer variables (D%, R%) and RND(1) from the cold-start
seed; no SYS/POKE. The number of dice and the sides are validated, then every
die is rolled and the program ends. All three rejection branches are taken.
"""
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402

NAME = "text-dice.bas"
SOURCES = {NAME: (
    "e-sim/BASIC_games/8bed0c65fe38d31fee6d49a1faa4a0718dc210bd/dice.bas",
    "627ce794bfdade835d38f0d7c1a868a2a917d4a4c674a5ae7be04a4a841ec445")}
games.SOURCES.update(SOURCES)


def scenario():
    yield games.Step("input", 10, "22\r", "ENTER NUMBER OF DICE")
    yield games.Step("input", 10, "-1\r", "PLEASE DON'T MAKE ME ROLL THAT MANY")
    yield games.Step("input", 10, "3\r", "SERIOUSLY?")
    yield games.Step("input", 50, "101\r", "NUMBER OF SIDES FOR DIE 1")
    yield games.Step("input", 50, "5\r", "NOT A REASONABLE DIE")
    yield games.Step("input", 50, "6\r", "NOT A REASONABLE DIE")
    yield games.Step("input", 50, "20\r", "RESULT FOR DIE 1 IS:")
    yield games.Step("input", 50, "4\r", "RESULT FOR DIE 2 IS:")
    yield games.Step("nmain", 100, text="RESULT FOR DIE 3 IS: 4 READY.")   # program ended


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
