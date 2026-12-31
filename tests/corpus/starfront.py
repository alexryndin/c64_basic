"""STARFRONT: TACTICAL COMMAND (John Chirillo, MIT licence): a Star Trek style
strategy game on a 6x6 sector grid, pure BASIC V2, 94 blocks, 704 lines.

The title music keeps MT=TI and the galaxy is seeded with RND(-TI-1) when the
title key is pressed, so both clocks are pinned. In line 11820 the IRQ vector
CINV ($0314) is saved in the unused cassette buffer and pointed at a stub that
only acknowledges the CIA timer (the KERNAL entered it with A/X/Y pushed), and
TI is zeroed: the jiffy clock stands still, MT becomes 0 and line 175 reads
RND(-1). CINV is restored as soon as the seed is assigned (GOSUB 9500 in line
175), so the whole game runs with the normal IRQ handler.

With that seed: colonies at (3,3) (start), (2,1), (2,2), (4,1); first mission
"colony delivery" to (2,3); a raider in (2,2), two dreadnoughts in (3,2).
"""
import sys
sys.path.insert(0, "tests")
import games

games.SOURCES["board-starfront.d64"] = (
    "retrobridge-jc/starfront-tactical-command/316859e0c6d6d5415c3d09f8027ba43848bc68d6/STARFRONT.D64",
    "db23559e94b37997f5298f5a75bf6e9dfc71515c6c30d740a11430791ff93794")

# Freeze the jiffy clock: CINV := stub in the cassette buffer, TI := 0.
# Stub: LDA $DC0D / PLA TAY / PLA TAX / PLA / RTI (no keyboard scan meanwhile).
FREEZE_TI = ("t 0314 0315 033c", "> 033e ad 0d dc 68 a8 68 aa 68 40",
             "> 0314 3e 03", "> 00a0 00 00 00")
THAW_TI = ("t 033c 033d 0314",)
TITLE = "PRESS ANY KEY TO BEGIN MISSION"
MENU = "2 WARP 3 SCAN 4 BATTLE 5 DOCK"
HEADING = "WARP: 1 NORTH 2 SOUTH 3 WEST 4 EAST"


def wait(text):
    """The waiting GET of subroutine 8800 ("press any key")."""
    return games.Step("get", 8820, " ", text, at_line=True)


def order(number, text=MENU):
    return games.Step("input", 250, f"{number}\r", text)


def warp(heading):
    return games.Step("input", 3020, f"{heading}\r", HEADING)


def starfront():
    # Title screen with a frozen clock, the start key, then the seed RND(-1).
    yield games.Step("newstt", 11820, text=TITLE, at_line=True, commands=FREEZE_TI)
    yield games.Step("get", 11824, " ", TITLE, at_line=True)
    yield games.Step("gosub", 175, text=TITLE, at_line=True, commands=THAW_TI)
    # Mission one: deliver to the colony in (2,3).
    yield wait("MISSION: COLONY DELIVERY OBJECTIVE SECTOR 2 , 3")
    yield order(6)
    yield wait("SECTOR 3 , 3 DAY 0 HULL 100 SHIELDS 70 ENERGY 180 TORPEDOES 8 ARRAY SHIPS REMAINING 22")
    yield order(1)
    yield wait("FRONTIER / SECTOR CHART")
    yield order(8)
    yield wait("PRESS ANY KEY FOR CREW REPORT")
    yield games.Step("input", 10010, "1\r", "VANGUARD CREW BRIEFING")
    yield wait("CHIEF ENGINEER")
    yield games.Step("input", 10010, "5\r", "VANGUARD CREW BRIEFING")
    yield wait("CAPTAINS LOG")
    yield games.Step("input", 10010, "6\r", "VANGUARD CREW BRIEFING")
    # West to (2,3) and dock: the delivery is accomplished.
    yield order(2)
    yield warp(3)
    yield wait("MISSION SECTOR REACHED SECTOR 2 , 3")
    yield order(5)
    yield wait("MISSION ACCOMPLISHED")
    yield wait("ALL SYSTEMS REPAIRED SCORE 150")
    # Second mission (deliver to (3,3)): scan, chart, status.
    yield order(3)
    yield wait("LONG RANGE SCAN")
    yield wait("MISSION: COLONY DELIVERY OBJECTIVE SECTOR 3 , 3")
    yield order(1)
    yield wait("DAYS LEFT 9 MISSION: COLONY DELIVERY")
    yield order(6)
    yield wait("SECTOR 2 , 3 DAY 3")
    # North to (2,2): a raider fires first; target scan, aim at the engines, two beams.
    yield order(2)
    yield warp(1)
    yield wait("RAIDER FIRES PLASMA INCOMING DAMAGE 13")
    yield order(4)
    yield games.Step("input", 5080, "5\r", "RAIDER / MEDIUM ENEMY VESSELS 1")
    yield wait("TARGET LOCK / ARRAY CONTACT")
    yield games.Step("input", 5080, "6\r", "TARGET INTEGRITY 45")
    yield games.Step("input", 8940, "3\r", "TARGETING COMPUTER")
    yield wait("TARGET SELECTED 3")
    yield games.Step("input", 5080, "1\r", "TARGET INTEGRITY 45")
    yield wait("ENEMY ENGINES DAMAGED TARGET DAMAGE 38")
    yield games.Step("input", 5080, "1\r", "TARGET INTEGRITY 7")
    yield wait("SECTOR SECURED ALL HOSTILE CONTACTS ELIMINATED TOTAL SCORE 250")
    # East to (3,2): two dreadnoughts fire; no colony, the manual, the repair menu.
    yield order(1)
    yield wait("DAYS LEFT 6 MISSION: COLONY DELIVERY")
    yield order(2)
    yield warp(4)
    yield wait("DREADNOUGHT HEAVY SALVO")
    yield order(5)
    yield wait("NO COLONY IN THIS SECTOR")
    yield order(7)
    yield wait("STARFRONT FIELD MANUAL")
    yield order(9)
    yield games.Step("input", 8978, "1\r", "VANGUARD DAMAGE CONTROL")
    yield wait("WEAPONS ALREADY ONLINE")
    yield order(4)


BOOT = 'load"starfront",8\\nrun\\n'


def live():
    import live_clock
    steps = [games.Step("get", 11824, " ", TITLE, at_line=True),
             wait("OBJECTIVE SECTOR"), games.Step("input", 250, text=MENU)]
    live_clock.compare("board-starfront.d64", steps, clocks=2, boot=BOOT)


TESTS = [
    ("board-starfront.d64", starfront, dict(boot=BOOT, limit=183)),
    live,
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
