"""DiceOfSengoku (Justin Baldock, no licence file in the repository): a CBM prg
Studio BASIC V2 skeleton of the board game "Age of War". The player setup is
implemented (title, number of players, CPU/human, names with a confirmation);
the turns are not (line 160 ends the program right after the setup).

Exercises: 14 territory cards from DATA/READ into a numeric and a string array,
a 128-character font from DATA poked to $3800 with POKE 53272, string arrays,
INPUT with validation loops (wrong answers are asked again).

The font at $3800-$3bff and $d018 are not part of games.state(), so they are
compared separately at the last stop.
"""
import sys
sys.path.insert(0, "tests")
import games

games.SOURCES["board-sengoku.prg"] = (
    "JustinBaldock/C64-DiceOfSengoku/977b50daaaabff5552665b0339278353c425b2f4/diceofsengoku.prg",
    "16a0fc11cf2a99c22a444aaa24192cbfd34eb322a6c03caa98221e15cd7ec768")


def diceofsengoku():
    yield games.Step("input", 50020, "1\r", "HOW MANY PLAYERS (2-6)")
    yield games.Step("input", 50020, "7\r", "HOW MANY PLAYERS (2-6) ? 1")     # out of range
    yield games.Step("input", 50020, "3\r", "HOW MANY PLAYERS (2-6) ? 7")
    yield games.Step("input", 50055, "X\r", "IS PLAYER 1 CPU OR HUMAN [C/H]")
    yield games.Step("input", 50055, "H\r", "CPU OR HUMAN [C/H] ? X")          # not C or H
    yield games.Step("input", 51010, "SAM\r", "ENTER PLAYER NAME")
    yield games.Step("input", 51020, "N\r", "NAME IS SAM CORRECT? Y/N")
    yield games.Step("input", 51010, "FRED\r", "NAME IS SAM CORRECT? Y/N ? N")
    yield games.Step("input", 51020, "Y\r", "NAME IS FRED CORRECT? Y/N")
    yield games.Step("input", 50055, "C\r", "IS PLAYER 2")
    yield games.Step("input", 50055, "H\r", "IS PLAYER 3")
    yield games.Step("input", 51010, "AMY\r", "ENTER PLAYER NAME")
    yield games.Step("input", 51020, "Y\r", "NAME IS AMY CORRECT? Y/N")
    yield games.Step("end", 160, text="NAME IS AMY CORRECT? Y/N ? Y")
    yield games.Step("inlin", 160, text="READY.")


def compare_font(name, scenario, boot=None, limit=183):
    """games.compare() plus the font and the VIC register at the last stop."""
    games.compare(name, scenario, boot=boot, limit=limit)
    image = games.disk_image(name)
    steps = list(scenario())
    _, expected, samples = games.replay("", image, steps, boot=boot, limit=limit)
    _, actual, _ = games.replay("native", image, steps, samples, boot=boot, limit=limit)
    for label, lo, hi in (("font $3800-$3bff", 0x3800, 0x3c00), ("$d018", 0xd018, 0xd019)):
        assert expected[-1][lo:hi] == actual[-1][lo:hi], label
    print(f"{name:16} font at $3800 and $d018 identical at the last stop")


def custom():
    compare_font("board-sengoku.prg", diceofsengoku)
TESTS = [custom]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
