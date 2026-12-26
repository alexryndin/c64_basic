"""Tic-tac-toe (e-sim/BASIC_games, no licence file): unfinished listing.

The README marks it WIP; lines 40, 50, 60 and 310-320 are not valid BASIC V2
(a missing colon before GOTO, `$()` instead of S$()). Both machines must
report the same syntax error at run time, so this is a one-check comparison."""
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402

NAME = "text-tictactoe.bas"
SOURCES = {NAME: (
    "e-sim/BASIC_games/8bed0c65fe38d31fee6d49a1faa4a0718dc210bd/tictactoe.bas",
    "100ef4651bfcdfbb0068ebb9ebeb63351051f16a54bf2288dc67acd2ee915e85")}
games.SOURCES.update(SOURCES)


def scenario():
    yield games.Step("input", 30, "X\r", "PLAYER 1, CHOOSE X OR O")
    yield games.Step("nmain", 40, text="SYNTAX ERROR IN 40 READY.")


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
