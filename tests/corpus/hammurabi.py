"""Hammurabi (ByronStout/Hammurabi64, MIT): the classic Ahl game in pure BASIC V2.

No SYS/POKE. All randomness is RND(1) from the cold-start seed (price, yield,
rats, births and the plague each year), so stock and native must run the same
game without any CIA replay. Four numeric inputs per year: buy, sell (only when
nothing is bought), feed, plant. The random sequence of this harness is fixed:
plague after years 5 and 7, rats in years 4, 8 and 9. Two complete games:
`term()` plays the ten years and reaches the final report, `impeached()` starves
too many people in year 10 and is thrown out of office.
"""
import sys
sys.path.insert(0, "tests")
sys.path.insert(0, "tests/corpus")
import games  # noqa: E402

NAME = "hammurabi.prg"
SOURCES = {NAME: (
    "ByronStout/Hammurabi64/30c09fc1675c59aab46303c47229a3c5a1a5c222/hammurabi.prg",
    "af84b39bbea99858e9a5550da02b50d310454c9bc55e81ef592e0fae3d06a13c")}
games.SOURCES.update(SOURCES)

# (buy, sell, feed, plant) per year, found with a Python model of the listing
# of the listing and confirmed in the emulator.
TERM = [(50, 0, 1800, 199), (0, 120, 1900, 465), (0, 120, 2020, 0), (0, 120, 1920, 0),
        (0, 100, 1800, 0), (0, 100, 1780, 0), (0, 100, 1760, 79), (0, 100, 1780, 0),
        (0, 100, 1780, 0), (0, 100, 1800, 0)]
IMPEACHED = [(0, 67, 2000, 11), (0, 104, 2012, 39), (0, 68, 2040, 31), (0, 110, 2134, 7),
             (0, 112, 1745, 49), (42, 0, 900, 449), (5, 0, 1160, 579), (135, 0, 660, 329),
             (0, 39, 860, 23), (0, 67, 546, 15)]


def play(years, end_text):
    yield games.Step("get", 116, " ", "<< PRESS ANY KEY TO BEGIN >>")
    for year, (buy, sell, feed, plant) in enumerate(years, 1):
        yield games.Step("input", 320, f"{buy}\r", f"I BEG TO REPORT TO YOU IN YEAR {year}")
        if buy:
            yield games.Step("input", 470, f"{feed}\r", f"WISH TO BUY? {buy} HOW MANY BUSHELS")
        else:
            yield games.Step("input", 400, f"{sell}\r", "HOW MANY ACRES DO YOU WISH TO SELL")
            yield games.Step("input", 470, f"{feed}\r", "HOW MANY BUSHELS DO YOU WISH TO FEED")
        yield games.Step("input", 550, f"{plant}\r", "HOW MANY ACRES DO YOU WISH TO PLANT")
    yield games.Step("endcon", 1270, text=end_text)


def term():
    return play(TERM, "IN YOUR 10-YEAR TERM OF OFFICE, 8.6961855 PERCENT OF THE POPULATION "
                      "STARVED PER YEAR ON AVERAGE, I.E., A TOTAL OF 39 PEOPLE DIED!! YOU STARTED "
                      "WITH 10 ACRES PER PERSON AND ENDED WITH 1.91489362 ACRES PER PERSON. "
                      "DUE TO THIS EXTREME MISMANAGEMENT YOU HAVE NOT ONLY BEEN IMPEACHED AND "
                      "THROWN OUT OF OFFICE BUT YOU HAVE ALSO BEEN DECLARED 'NATIONAL FINK' !! "
                      "SO LONG FOR NOW.")


def impeached():
    return play(IMPEACHED, "YOU STARVED 30 PEOPLE IN ONE YEAR!!! DUE TO THIS EXTREME "
                           "MISMANAGEMENT YOU HAVE NOT ONLY BEEN IMPEACHED AND THROWN OUT OF "
                           "OFFICE BUT YOU HAVE ALSO BEEN DECLARED 'NATIONAL FINK' !! SO LONG FOR NOW.")


TESTS = [
    (NAME, term),
    (NAME, impeached),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
