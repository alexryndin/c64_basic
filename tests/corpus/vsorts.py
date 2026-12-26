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
    for regions, elapsed in zip((left, right), times):
        # Mask only T and its digits on row 21. Rows 0-19 contain the
        # sorted data, including digits which may start a row.
        screen = regions["screen"]
        assert screen[:800] == bytes(sorted(screen[:800]))
        digits = str(elapsed).encode()
        assert screen[840:].startswith(digits)
        regions["screen"] = screen[:840] + b" " * len(digits) + screen[840 + len(digits):]
        variables = regions["variables"]
        offset = next(i for i in range(0, len(variables), 7) if variables[i:i+2] == b"T\0")
        regions["variables"] = variables[:offset + 2] + b"\0" * 5 + variables[offset + 7:]
    for region in left:
        assert left[region] == right[region], (region, games.display(actual[-1])[:200])
    print(f"{QUICKSORT:32} full sort: {times[0]} jiffies on stock, {times[1]} on native  "
          f"{times[0] / times[1]:.3f}x")


TESTS.append(quicksort_timed)
