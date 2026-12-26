"""vsorts64 (tafens/vsorts64, GPL-3.0): sorting algorithms visualised on the text screen.

Ten tokenized programs share one skeleton: line 900 prints a title and fills the
800 cells of rows 0-19 with random characters (`RND(1)` from the cold start seed,
two calls per cell), line 800 prints the labels, line 101 stores TI in T, sorts
the cells in place (lines 300-399) and line 950 prints the elapsed jiffies.
Nothing reads the keyboard.

The random fill is the deterministic part and is compared here cell by cell.  The
sort itself stores TI in T before it starts, so its result cannot be compared
(the sorted screen is the same, the printed time differs by design).
"""
import sys

sys.path.insert(0, "tests")
import games

QUICKSORT = "arcade-vsorts-quicksort-l.prg"
games.SOURCES[QUICKSORT] = ("tafens/vsorts64/e6c039adc3f341c96d4795260a5c958d0bdc4348/QuickSort/quicksort-l.prg",
                            "17b55ef73d945041f42a5f03ae99c40e08b8f831a476935d4cb32890204f1222")
BUBBLE = "arcade-vsorts-bubblesort.prg"
games.SOURCES[BUBBLE] = ("tafens/vsorts64/e6c039adc3f341c96d4795260a5c958d0bdc4348/BubbleSort/bubblesort.prg",
                         "faa4974a87ed646fb539b85a190275248162708b77e3fdb7de7619dc6e4f3f4c")


def fill(label):
    # Cells 1, 301, 601 and 800 of the random fill (one POKE per cell), then the
    # cleared title and the labels, and the entry of line 101 (T=TI), the last
    # statement before the clock is stored.
    yield games.Step("poke", 925, text="VISUALIZED SORTS", at_line=True)
    yield games.Step("poke", 925, skip=299)
    yield games.Step("poke", 925, skip=298)
    yield games.Step("poke", 925, skip=199)
    yield games.Step("print", 933, at_line=True)
    yield games.Step("print", 853, text="ALGORITHM:", at_line=True)
    yield games.Step("let", 101, text=label, at_line=True)


def quicksort():
    return fill("QUICK SORT (LOMUTO)")


def bubblesort():
    return fill("BUBBLE SORT")


TESTS = [
    (QUICKSORT, quicksort),
    (BUBBLE, bubblesort),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)


# The whole quick sort as a speed measurement on a real program. The result
# must be identical; the elapsed jiffies that line 950 prints are the timing.
def quicksort_timed():
    from pathlib import Path
    import re
    image = games.disk_image(QUICKSORT)
    steps = [games.Step("endcon", 102, text="ALGORITHM: QUICK SORT")]
    stock, expected, _ = games.replay("", image, steps, limit=300)
    native, actual, _ = games.replay("native", image, steps, limit=300)
    times = []
    for ram in (expected[-1], actual[-1]):
        found = re.search(r"(\d+)\s+ALGORITHM: QUICK SORT", games.display(ram))
        assert found, games.display(ram)[:200]
        times.append(int(found[1]))
    left, right = games.state(expected[-1], QUICKSORT), games.state(actual[-1], QUICKSORT)
    variables = int.from_bytes(expected[-1][45:47], "little")      # VARTAB
    offset = next(i for i in range(variables, variables + 200)     # the entry of T: name,
                  if expected[-1][i:i + 2] == b"\x54\x00") - variables  # type, four bytes
    for regions in (left, right):
        # Everything but the elapsed time: the digits of the line that starts
        # with the jiffies (the data rows contain digits as well) and the value of T.
        rows = [re.sub(rb"^[\x30-\x39]+", b"0", regions["screen"][40 * n:40 * (n + 1)])
                for n in range(25)]
        regions["screen"] = b"".join(rows)
        regions["variables"] = (regions["variables"][:offset + 2] + b"\0" * 5
                                + regions["variables"][offset + 7:])
    for region in left:
        assert left[region] == right[region], (region, games.display(actual[-1])[:200])
    print(f"{QUICKSORT:32} full sort: {times[0]} jiffies on stock, {times[1]} on native  "
          f"{times[0] / times[1]:.3f}x")


TESTS.append(quicksort_timed)
