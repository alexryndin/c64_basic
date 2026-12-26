"""8 Bit Island (Guillermo Power, MIT licence): a 439-line pure BASIC V2 text
adventure with a two-level parser (32 KB, "eadventure.prg"). No RND, no TI:
fully deterministic. The disk is only used by SAVE/LOAD (not exercised here).

The replay plays the game to an ending: get changed, take the wallet and the
bus ticket, ride the bus to the mall, pick up rocks, fail to afford coffee and
a kiddy meal, meet Micro Bill, and attack the troll bare handed (ending 1/8),
then the credits and END in line 20000. "press any key" is WAIT 198,1 after
POKE 198,0, so exactly one key is injected at the WAIT routine itself.
"""
import sys
sys.path.insert(0, "tests")
import games

games.SOURCES["board-8bitisland.prg"] = (
    "gpowerf/8bitisland/f3d91c3357084a892569808a384567a0cb2b1641/eadventure.prg",
    "b0f6d28ba606623a8ec6b581bdb3d8a29c32f205ca09ee1cb63e26c4d9a8116c")


def command(text, response):
    """One command typed at the "type command" prompt; `response` must be on screen."""
    return games.Step("input", 90, text + "\r", response)


def presskey(line, text):
    return games.Step("fnwait", line, " ", text)


def island8bit():
    yield command("LOOK", "FOR INSTRUCTIONS (V1.0)")
    yield command("OPEN CLOSET", "YOU ARE IN YOUR BEDROOM")
    yield command("LOOK NOTE", "YOU GET CHANGED")
    yield command("EAST", "YOUR MAGAZINE DIDN'T ARRIVE")
    yield command("LOOK PANTRY", "YOU ARE STANDING IN YOUR KITCHEN")
    yield command("TAKE WALLET", "YOUR WALLET IS THERE TOO")
    yield command("LOOK FRIDGE", "YOU TAKE YOUR WALLET FROM THE PANTRY")
    yield command("TAKE BUS TICKET", "BUS TICKET UNDER A FRIDGE MAGNET")
    yield command("SOUTH", "YOU TAKE THE BUS TICKET")        # the living room
    yield command("USE C64", "YOU ARE IN YOUR SMALL LIVING ROOM")
    yield command("SOUTH", "MAYBE LATER AFTER YOU BUY WARRIOR CHICKEN")   # outside
    yield command("LOOK CONVY MART", "YOU ARE OUTSIDE AT THE SIDE OF THE ROAD")
    yield command("TAKE BOTTLE", "PERHAPS THE MILKMAN FORGOT")
    yield command("OPEN WALLET", "YOU TAKE THE BOTTLE")
    yield command("INVENTORY", "VIDEO RENTAL CARD AND 3 DOLLARS")
    yield command("EAST", "3 DOLLARS")                      # bus stop
    yield command("EAST", "TO BOARD THE BUS, WALK EAST")    # the bus
    yield presskey(9030, "YOU RIDE THE BUS")
    yield command("SOUTH", "GOES BACK TO YOUR HOUSE")
    yield command("TAKE ROCKS", "YOU ARE STANDING IN FRONT OF YOUR LOCAL MALL")
    yield command("SOUTH", "YOU TAKE SOME ROCKS")
    yield command("BUY COFFEE", "YOU ARE IN MEGA CAFE")
    yield command("SOUTH", "YOU BUY A COFFEE")                # $3 are enough for coffee
    yield command("BUY KIDDY MEAL", "YOU ARE AT BARRON BURGER")
    yield command("SOUTH", "YOU DON'T HAVE ENOUGH MONEY")
    yield command("TALK", "THIS IS SUPER MICRO MART")
    yield command("SOUTH", "WE HAVE PLENTY OF COPIES OF WARRIOR CHICKEN")
    yield command("KILL TROLL", "SURFER TERRITORY")
    yield presskey(9820, "ENDING 1/8 (BAD ENDING)")         # score, press any key
    yield presskey(9880, "DEVELOPMENT: GPOWERF")            # credits, press any key
    yield games.Step("end", 20000, text="THANK YOU FOR PLAYING")
    yield games.Step("inlin", 20000, text="THANK YOU FOR PLAYING")


TESTS = [
    ("board-8bitisland.prg", island8bit),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
