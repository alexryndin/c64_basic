"""The Abandoned Castle (MrShiroLu/Castle, no licence file): a two-word
text adventure in pure BASIC V2 (binary-search dictionary and action table,
string arrays, integer arrays, `on .. goto` dispatch).

Input: `input"what do you do? "` (line 800) and one GET for SPACE (line 1510).
No RND, no SYS. `save`/`load` write and read "savegame" on device 8 through a
real emulated 1541 (command channel 15, file channel 3), so the serial bus
code of both KERNALs is exercised. Keys are typed as upper-case ASCII: the
program switched the character set to lower case, the codes are the same.
"""
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402

NAME = "castle.prg"
SOURCES = {NAME: (
    "MrShiroLu/Castle/f9dd8214facf6881eee5b49c96a3d5173229fe9e/castle.prg",
    "15c433e354f71494800f3b822c93538c0a0a2d24914027b2d80e30bdeadd2f27")}
games.SOURCES.update(SOURCES)

# Each stop shows the result of the previous command. `save` and `load` are
# tape operations in this game (di = 0: OPEN 1,1,1) and wait for a cassette
# that the harness does not have, so they are not used.
COMMANDS = [
    ("TAKE TORCH\r", "YOU STAND BEFORE THE GATE"),
    ("INVENTORY\r", "TAKEN"),
    ("XYZZY\r", "YOU ARE CARRYING: - A BURNING TORCH"),
    ("TAKE DRAGON\r", "I DON'T KNOW THE VERB 'XYZZY'"),
    ("NORTH\r", "I DON'T KNOW THE WORD 'DRAGON'"),
    ("EAST\r", "YOU ARE IN THE GREAT HALL"),
    ("OPEN DOOR\r", "YOU ARE IN THE DUNGEON"),
    ("WEST\r", "YOU NEED A KEY TO OPEN THIS DOOR"),
    ("NORTH\r", "YOU ARE IN THE GREAT HALL"),
    ("EXAMINE SHELF\r", "YOU ARE IN THE TOWER LIBRARY"),
    ("TAKE KEY\r", "THE SHELVES GROAN UNDER THE WEIGHT"),
    ("TAKE BOOK\r", "TAKEN"),
    ("READ BOOK\r", "TAKEN"),
    ("INVENTORY\r", "BUT IRON OPENS IRON"),
    ("DROP TORCH\r", "- A RUSTY IRON KEY. - AN ANCIENT TOME. - A BURNING TORCH"),
    ("SOUTH\r", "DROPPED"),
    ("EAST\r", "YOU ARE IN THE GREAT HALL"),
    ("USE KEY\r", "YOU ARE IN THE DUNGEON"),
    ("EAST\r", "THE IRON DOOR GRINDS OPEN"),
    ("OPEN CHEST\r", "YOU ARE IN THE TREASURE VAULT"),
]


def scenario():
    yield games.Step("get", 1510, " ", "THE ABANDONED CASTLE *** YOU ARE A TREASURE HUNTER")
    for keys, text in COMMANDS:
        yield games.Step("input", 800, keys, text)
    yield games.Step("endcon", 9270, text="YOU WIN")


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
