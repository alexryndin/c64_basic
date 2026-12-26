"""Towers of Hanoi (justforthefunofit/towers-of-hanoi, no licence file).

Pure BASIC V2: six disks are sprites 0-5 (shapes `read`/`poke`d to 12800,
pointers 2040-2045, x = 48+63*pole, y = 100+10*level), poles are typed as
1-3 through two `input` statements. No RND, no timing. The game has no end
detection (and never enforces disk sizes), so the scenario plays the first
15 moves of the optimal four-disk transfer from pole 1 to pole 2, after two
false moves (an empty pole, the same pole).
"""
import sys
sys.path.insert(0, "tests")
sys.path.insert(0, "tests/corpus")
import games  # noqa: E402
import convert  # noqa: E402

NAME = "text-towers-of-hanoi.bas"
SOURCES = {NAME: (
    "justforthefunofit/towers-of-hanoi/d6a2ca4f47d34ce0603b044277aa6b802b5c892e/towers-of-hanoi.bas",
    "0d6d2a354e06e08e4e4affcd530def9b624cf79aec7edecccc06c91c61be9511")}
games.SOURCES.update(SOURCES)
# CBM prg Studio: `{down*25}` repeats and two statements abbreviated with `?`.
convert.CONVERTERS[NAME] = convert.convert(repeat=True, question=True)
convert.install()

MOVES = [(2, 1), (1, 1),                                     # false moves
         (1, 3), (1, 2), (3, 2), (1, 3), (2, 1), (2, 3), (1, 3),   # three disks to pole 3
         (1, 2),                                                  # the fourth disk
         (3, 2), (3, 1), (2, 1), (3, 2), (1, 3), (1, 2), (3, 2)]   # three disks onto it


def scenario():
    for index, (frm, to) in enumerate(MOVES):
        # The counters of the previous move stay on screen; a same-pole move
        # (line 950) jumps back to the prompt without refreshing them.
        if index == 0:
            counters = "TOWERS OF HANOI"     # no counters yet
        elif index <= 2:
            counters = "MOVES DONE: 0 FALSE MOVES: 1"
        else:
            counters = f"MOVES DONE: {index - 2} FALSE MOVES: 2"
        yield games.Step("input", 840, f"{frm}\r", counters)
        yield games.Step("input", 890, f"{to}\r", f"MOVE FROM : ? {frm}")
    yield games.Step("input", 840, "", "MOVES DONE: 15 FALSE MOVES: 2")


_state = games.state


def state(ram, name):
    """The harness regions plus the disk sprites."""
    regions = _state(ram, name)
    if name == NAME:
        regions["sprites"] = ram[0x3200:0x3380] + ram[0x07f8:0x07fe]
        regions["vic"] = (ram[0xd000:0xd00c] + ram[0xd015:0xd016] + ram[0xd017:0xd018]
                          + ram[0xd01d:0xd01e] + ram[0xd027:0xd02d])
    return regions


games.state = state


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
