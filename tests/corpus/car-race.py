"""Car race betting game (steini1977/my-home-made-commodore-games, Unlicense:
public domain), file `basic_program_car_race_betgame`.

Pure BASIC V2: eight cars as multicolour double-size sprites (two shapes READ
and POKEd to $033f, pointers 13/14), `rnd(1)` picks the winner of each race.
A key starts the race, the winning car is announced and a key restarts.
"""
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402

NAME = "text-carrace.txt"
SOURCES = {NAME: (
    "steini1977/my-home-made-commodore-games/01db03cdff7d2d675edbf769cb8c97446a7fc411/basic_program_car_race_betgame",
    "2e220054b912edf43bcdc297ad6adfc7885c361aa7540cb8807136d5a036ae8d")}
games.SOURCES.update(SOURCES)


def scenario():
    yield games.Step("get", 600, " ", "PLACE YOUR BET.")
    yield games.Step("get", 809, " ", "CAR WON!")
    yield games.Step("get", 600, " ", "PLACE YOUR BET.")
    yield games.Step("get", 809, " ", "CAR WON!")


_state = games.state


def state(ram, name):
    """The harness regions plus the car sprites."""
    regions = _state(ram, name)
    if name == NAME:
        regions["sprites"] = ram[0x033f:0x03c0] + ram[0x07f8:0x0800]
        regions["vic"] = (ram[0xd000:0xd011] + ram[0xd015:0xd019] + ram[0xd01a:0xd020]
                          + ram[0xd027:0xd02f] + ram[646:647])
    return regions


games.state = state


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
