"""xmassnake (rosdec/xmassnake, GPL-3.0): a Christmas snake in pure BASIC V2.

The snake is steered with a joystick in port 2 (`J=NOTPEEK(56320)`).
With no input the snake heads right and falls after twelve steps. A turn
upwards at the start takes it to the star and the next level.
"""
import sys

sys.path.insert(0, "tests")
import games

NAME = "arcade-xmassnake.prg"
games.SOURCES[NAME] = ("rosdec/xmassnake/1f68ef7f3e61be92731e09db6c67f2db9c945033/snake.prg",
                       "13626835caba5420ca3d2e2eda8a47b290df60904dbcf237308cd77bc44564ff")


def xmassnake():
    # WAIT 198,1 returns as soon as the keyboard count is odd: inject exactly one key.
    yield games.Step("fnwait", 166, " ", "XMAS SNAKE")
    # Each turn of the loop pokes the head, prints the score (ten points per
    # step), moves the snake and tests the cell ahead (line 350): stop there for
    # the first three turns.
    yield games.Step("if", 350, text="PUNTI: 10", at_line=True)
    yield games.Step("if", 350, text="PUNTI: 20", at_line=True)
    yield games.Step("if", 350, text="PUNTI: 30", at_line=True)
    # Step twelve: the cell ahead is empty, the snake falls.  Line 350 centres its
    # message with the KERNAL PLOT entry (SYS 65520 with POKE 781-783), then waits.
    yield games.Step("fnwait", 350, " ", "PUNTI: 120 * SEI CADUTO!")
    yield games.Step("endcon", 350, text="SEI CADUTO!")


def joystick():
    yield games.Step("fnwait", 166, " ", "XMAS SNAKE")
    yield games.stick(250, 2, 1)
    yield games.Step("fnwait", 360, " ", "PUNTI: 220 * BUON NATALE!")
    yield games.stick(250, 2, 8)
    yield games.Step("fnwait", 350, " ", "PUNTI: 340 * SEI CADUTO!")
    yield games.Step("endcon", 350, text="SEI CADUTO!")


TESTS = [
    (NAME, xmassnake),
    (NAME, joystick),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
