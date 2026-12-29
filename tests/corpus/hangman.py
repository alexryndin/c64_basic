"""Hangman (emreyigitcbc/c64-hangman, Apache-2.0).

Pure BASIC V2 plus `SYS 58732` ($E56C, the stock KERNAL `.stupt` routine:
sets the screen pointer from the poked row 214 and column 211). Six multicolour
sprites.
The word is chosen with RND(0) (one CIA sample per game), so the scenario only
guesses letters that are in every word (R) or in none of them; two games are
played to the lose screen and the first one is restarted. Arrow keys are fed
to the KERNAL queue as PETSCII 17 (down), 29 (right) and RETURN; every guess
starts at A. Keys are typed at a stop and consumed by the following GETs, so
each stop skips as many GET hits as the previous guess had keys.
"""
import sys
sys.path.insert(0, "tests")
sys.path.insert(0, "tests/corpus")
import games  # noqa: E402
import convert  # noqa: E402

NAME = "text-hangman.bas"
SOURCES = {NAME: (
    "emreyigitcbc/c64-hangman/ed3d8855fe8633a100e59ba8bdef318d4c2054f8/hangman.bas",
    "961dad3b192708fbb05e936b01bbea7448d0ee1d1b45c65367c74104c9cfd60e")}
games.SOURCES.update(SOURCES)
# CBM prg Studio's shifted space; everything else tokenises as is.
games.CONVERTERS[NAME] = convert.convert(remap={"sh space": '"+chr$(160)+"'})

DOWN, RIGHT, ENTER = chr(17), chr(29), "\r"


def keys(letter):
    """Arrow keys from A (row 7, column 20) to a letter of the 5x6 grid."""
    row, column = divmod(ord(letter) - 65, 5)
    return DOWN * row + RIGHT * column + ENTER


def after(previous_keys, line, text_keys, text):
    """Stop once the keys of the previous guess were consumed; type the next."""
    return games.Step("get", line, text_keys, text, skip=len(previous_keys))


def scenario():
    yield games.Step("get", 340, " ", "PRESS ANY KEY TO START")
    yield games.Step("get", 610, keys("R"), "SELECT A CHARACTER", random_calls=1)
    yield after(keys("R"), 610, keys("D"), "P Q S T")            # R revealed, R blanked
    yield after(keys("D"), 610, keys("G"), "A B C E")            # first sprite
    yield after(keys("G"), 610, keys("H"), "F H I J")
    yield after(keys("H"), 610, keys("J"), "F I J")
    yield after(keys("J"), 610, keys("O"), "F I")
    yield after(keys("O"), 610, keys("W"), "K L M N")
    yield after(keys("W"), 1070, " ", "YOU LOSE, WORD WAS")     # six wrong: lost
    yield games.Step("get", 340, " ", "PRESS ANY KEY TO START")
    # Second game: the arrays still hold the first word beyond the new length.
    yield games.Step("get", 610, keys("R"), "A B C D E", random_calls=1)
    yield after(keys("R"), 610, keys("Q"), "P Q S T")
    yield after(keys("Q"), 610, keys("V"), "P S T")
    yield after(keys("V"), 610, keys("X"), "U W X Y")
    yield after(keys("X"), 610, keys("D"), "U W Y")
    yield after(keys("D"), 610, keys("G"), "A B C E")
    yield after(keys("G"), 610, keys("W"), "F H I J")
    yield after(keys("W"), 1070, " ", "YOU LOSE, WORD WAS")


_state = games.state


def state(ram, name):
    """The harness regions plus the sprites, their registers and the text colour."""
    regions = _state(ram, name)
    if name == NAME:
        regions["sprites"] = ram[0x3200:0x3380] + ram[0x07f8:0x07fe]      # shapes, pointers
        # Line 250 enables all sprites before lines 280-330 position them.
        # The VIC-II can latch a transient overlap at $D01E/$D01F. The
        # game never reads those flags. Compare the sprite colours instead.
        regions["vic"] = (ram[0xd000:0xd011] + ram[0xd015:0xd019]        # x/y, enable, expand
                          + ram[0xd01a:0xd01e] + ram[0xd025:0xd02d]      # controls, colours
                          + ram[646:647])
    return regions


games.state = state


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
