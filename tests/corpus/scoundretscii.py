"""ScoundretSCII (Mardeg / underscore, CC0 1.0): a card-dungeon roguelike in pure
BASIC V2 (239 lines, source `scoundretscii.bas`; the shipped `.prg` is a
compiled build and was not used). Sprites, raster WAIT 53266,255, GET with the
cursor keys and a high-score file "SCORES" on the disk (created by the game).

Fix TI at both clock reads used for the seed RND(-(TI-Z+HS)). The 51-step
shuffle and the "last monster" word use RND(1), so both machines must
generate the same deck themselves. Check the title, the first room and
the menu lines, cursor moves, one flee and one discard.
"""
import sys
sys.path.insert(0, "tests")
import games

games.SOURCES["board-scoundretscii.bas"] = (
    "Mardeg/scoundretscii/52cfd8d7bbced53caafd0b14f62e03f3248881de/scoundretscii.bas",
    "2b66d8aff3ee72b2b981c20d644332b7655fc233c98a21d7bfdac1d82d9d8e84")

ROOM = "SELECTS A CARD"
STATUS = "HP 20 WEAP 0 SCORE 0 HI 0 DECK 48"
# Line 10 keeps Z=TI (the title time is later used in the seed), so the jiffy
# clock is frozen at zero in the first line and released at the title screen.
FREEZE_TI = ("t 0314 0315 033c", "> 033e ad 0d dc 68 a8 68 aa 68 40",
             "> 0314 3e 03", "> 00a0 00 00 00")
THAW_TI = ("t 033c 033d 0314",)


def key(code):
    """One key code (cursor keys are above ASCII) written into the KERNAL queue."""
    return (f"> 0277 {code:02x}", "> 00c6 01")


def scoundretscii():
    # Before line 10 (Z=TI) the clock is frozen; released again at the title screen,
    # where the music loop polls the keyboard queue in line 7420.
    yield games.Step("dim", 4, text="READY.", commands=FREEZE_TI)
    yield games.Step("peek", 7420, " ", "SCOUNDRETSCII", at_line=True, commands=THAW_TI)
    # 317 jiffies between title and shuffle. Release the clock after seeding.
    yield games.Step("let", 1050, at_line=True, commands=(*FREEZE_TI, "> 00a0 00 01 3d"))
    yield games.Step("for", 1050, at_line=True, commands=THAW_TI)
    # Every stop below is the GET in line 30; the key goes in at the stop.
    yield games.Step("get", 30, "\x1d", STATUS, at_line=True)                        # right
    yield games.Step("get", 30, "\x1d", STATUS, at_line=True)                        # right
    yield games.Step("get", 30, commands=key(0x9d), text=STATUS, at_line=True)        # left
    # Flee (UP): the four room cards go to the bottom of the deck, a new room is dealt.
    yield games.Step("get", 30, commands=key(0x91), text=ROOM, at_line=True)
    yield games.Step("get", 30, "\x11", STATUS, at_line=True)                        # down
    # Discard (DOWN) the first card; its effect depends on the shuffle.
    yield games.Step("get", 30, "\x1d", "LAST MONSTER", at_line=True)
    yield games.Step("get", 30, commands=key(0x9d), text=ROOM, at_line=True)
    yield games.Step("get", 30, text="LAST MONSTER", at_line=True)


def live():
    import live_clock
    steps = [games.Step("peek", 7420, " ", "SCOUNDRETSCII", at_line=True),
             games.Step("get", 30, text=STATUS, at_line=True)]
    live_clock.compare("board-scoundretscii.bas", steps, clocks=2)


TESTS = [
    ("board-scoundretscii.bas", scoundretscii),
    live,
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
