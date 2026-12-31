"""Horse Race v4 (Eyvind Ebsen 2025, no licence file in the repository): a nine
player betting game in pure BASIC V2 (180 lines, one file "horserace").

Only the computer players' RND(0) picks read CIA1. Each race reseeds with
RND(-TI) (line 45); freeze TI at 1, 2, 3 times 65536 before each reseed. Both machines
calculate the whole RND(1) sequence of the animation independently.

The replay covers the settings menu (hi-score table, "force keypress" waits,
statistics), nine player names, three complete races with their results and
the first eliminations ("cant afford to play"). The races are slow: each takes
about 47 emulated seconds, hence the raised limit.
"""
import sys
sys.path.insert(0, "tests")
import games

games.SOURCES["board-horserace.d64"] = (
    "eyvindebsen/horserace/3464dcc5d0004a9a5020259ced8420bcaec83b42/horseracev4.d64",
    "e281fb1df8a34eb096c3f052678cbbbbec9c867c8e43fdc451cb9b406208ac01")

THAW_TI = ("t 033c 033d 0314",)


def freeze_ti(value):
    """CINV := IRQ stub in the cassette buffer. TI is big endian, starting at $A0."""
    return ("t 0314 0315 033c", "> 033e ad 0d dc 68 a8 68 aa 68 40",
            "> 0314 3e 03", f"> 00a0 {value:02x} 00 00")


def wait(text, **extra):
    """The waiting GET in subroutine 500 (line 507); a key continues at once."""
    return games.Step("get", 507, " ", text, at_line=True, **extra)


def race(number, price, seed, horse, top3, winners, coins, left):
    """One race: the pick, the five key waits, with the timer samples counted in between."""
    yield games.Step("input", 29, f"{horse}\r",
                     f"# {number} RACE OF THE DAY. BET PRICE IS {price} PLAYER SAM PICK A HORSE (1-9)")
    yield wait("LETS GET READY FOR THE RACE!", random_calls=8, commands=freeze_ti(seed))
    yield wait(top3, commands=THAW_TI)
    yield wait(winners)
    yield wait(coins)
    yield wait(left)


def setup():
    # "-1" as the first name opens the settings menu.
    yield games.Step("input", 23, "-1\r", "TYPE NAME OF HUMAN PLAYER")
    yield games.Step("input", 964, "2\r", "GAME SETTINGS: 1. KEY WAIT (SET: 300 )")
    yield wait("20. ....... 3999 KEY")                      # hi-score table
    yield games.Step("input", 964, "1\r", "GAME SETTINGS: 1. KEY WAIT (SET: 300 )")
    yield games.Step("input", 1016, "0\r", "SET KEYPRESS TIMEOUT")
    yield games.Step("input", 964, "3\r", "ENTER DELAY:? 0 GAME SETTINGS: 1. KEY WAIT (SET: 0 )")
    yield games.Step("input", 964, "0\r", "STATISCTICS NOT AVAILABLE YET!")    # "0" ends the menu
    yield games.Step("input", 23, "SAM\r", "WELCOME TO THE HORSE RACE STADIUM!")
    yield games.Step("input", 23, "\r", "NAME OF PLAYER 1 ? SAM NAME OF PLAYER 2")
    for player in range(3, 10):
        yield games.Step("input", 23, "\r",
                         f"NAME OF PLAYER {player - 1} ? CPU {player - 2} ENTERED THE GAME NAME OF PLAYER {player}")


def horserace():
    yield from setup()
    # Race 1: SAM's horse 1 loses; race 2: horse 2 is second; race 3: horse 3 is second.
    # The computer players' picks come from RND(0), so only SAM's lines and the
    # race itself (TOP 3, seeded) are asserted; the coins of CPU players vary.
    yield from race(1, 33, 1, 1, "TOP 3: # 1. HORSE 4 # 2. HORSE 3 # 3. HORSE 8",
                    "WINNING PLAYERS:",
                    "PLAYER COINS SAM 100 ",
                    "BET PRICE GOES UP TO 43 COINS 9 PLAYERS LEFT IN THE GAME!")
    yield from race(2, 43, 2, 2, "TOP 3: # 1. HORSE 6 # 2. HORSE 2 # 3. HORSE 5",
                    "PLAYER SAM WINS X2.5 ( 107 )",
                    "PLAYER COINS SAM 164 ",
                    "BET PRICE GOES UP TO 53 COINS 9 PLAYERS LEFT IN THE GAME!")
    yield from race(3, 53, 3, 3, "TOP 3: # 1. HORSE 5 # 2. HORSE 3 # 3. HORSE 1",
                    "PLAYER SAM WINS X2.5 ( 132 )",
                    "PLAYER COINS SAM 243 ",
                    "PLAYERS LEFT IN THE GAME!")
    yield games.Step("input", 29, "5\r", "# 4 RACE OF THE DAY. BET PRICE IS 63 PLAYER SAM PICK A HORSE (1-9)")


BOOT = 'load"horserace",8\\nrun\\n'


def live():
    import live_clock
    steps = [*setup(), games.Step("input", 29, "1\r", "PLAYER SAM PICK A HORSE"),
             wait("LETS GET READY FOR THE RACE!"), wait("TOP 3:")]
    live_clock.compare("board-horserace.d64", steps, clocks=1, cia=8, boot=BOOT)


TESTS = [
    ("board-horserace.d64", horserace, dict(boot=BOOT, limit=210)),
    live,
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
