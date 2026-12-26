"""Dungeon of Doom, character creator (HAnthonyHoyt/c64-dungeon-of-doom, no
licence file): `character.bas`, the Usborne "Write your own fantasy games"
listing for the C64.

Pure BASIC V2: two-dimensional arrays, string arrays, VAL, many prints with
POKE 214/211 cursor positioning (no SYS), RND(1) for the eight attributes,
the money and the haggling. Keys: a/z move, +/- change, SPACE confirms, offers
are typed. The program ends with `open 1,1,1,"hero"` (tape), which waits for a
cassette the harness does not have, so the scenario stops before that OPEN.
The game itself needs a character and a dungeon saved on tape, so it cannot be
loaded here.
"""
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402

NAME = "text-dd-character.bas"
SOURCES = {NAME: (
    "HAnthonyHoyt/c64-dungeon-of-doom/088fd3aab226ec51984c6de2773d525441b35e8d/character.bas",
    "8d11a04738a156d78d534e69b82c8edc25f26aeeabef33e0572c69de229085e6")}
games.SOURCES.update(SOURCES)


def scenario():
    # Attribute menu (a/z move, +/- change), SPACE confirms.
    yield games.Step("get", 720, "+", "CHARACTER CREATION")
    yield games.Step("get", 720, "-", "CHARACTER CREATION", skip=1)
    yield games.Step("get", 720, "z", "CHARACTER CREATION", skip=1)
    yield games.Step("get", 720, "a", "CHARACTER CREATION", skip=1)
    # Three shops (armoury, accoutrements, emporium): - asks for an offer,
    # + buys, SPACE leaves the shop. A wanderer may not buy the two-hand sword.
    yield games.Step("get", 720, " ", "CHARACTER CREATION", skip=1)
    yield games.Step("get", 720, "-", "CHOOSE WELL SIRE!", skip=1)
    yield games.Step("get", 1710, "10\r", "YOUR OFFER", skip=1)
    yield games.Step("get", 720, "+", "NOT FOR WANDERER", skip=3)
    yield games.Step("get", 720, " ", "NOT FOR WANDERER", skip=1)
    yield games.Step("get", 720, " ", "ACCOUTREMENTS", skip=1)
    yield games.Step("get", 720, " ", "EMPORIUM", skip=1)
    yield games.Step("get", 1710, "FRED\r", "NAME THY CHARACTER", skip=1)
    yield games.Step("newstt", 400, text="NAME THY CHARACTER", at_line=True)   # name accepted
    yield games.Step("open", 530, text="ONE MOMENT PLEASE")             # tape not present


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
