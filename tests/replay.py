"""Replay the scenarios collected in tests/corpus/ on both ROM pairs.

Every module there describes one or more published C64 programs: where the
source comes from (pinned by commit and SHA-256, downloaded to .deps/),
what the program does and a scenario of real inputs. Each test runs the
program on the stock ROM pair and on the native one with the same random
inputs and asserts that both reach the identical state at every stop.

usage: python3 tests/replay.py [fragment of a program or file name ...]
"""
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "corpus")]

import games  # noqa: E402


def run(tests):
    for test in tests:
        if callable(test):
            test()
            continue
        name, scenario = test[0], test[1]
        games.compare(name, scenario, **(test[2] if len(test) > 2 else {}))


if __name__ == "__main__":
    # Arguments select programs by file name, e.g. `hangman castle`.
    words = sys.argv[1:]
    print("PAL, VICE x64sc:             stock     native    speed")
    failures = scheduled = 0
    unmatched = set(words)
    for path in sorted((HERE / "corpus").glob("*.py")):
        # Colour RAM's open-bus bits depend on VIC-II timing.
        if path.stem in ("convert", "__init__", "known-skyscrape-colour"):
            continue
        if words and not any(word in path.stem for word in words):
            continue
        unmatched.difference_update(word for word in words if word in path.stem)
        module = importlib.import_module(path.stem)
        if not module.TESTS:
            raise SystemExit(f"No scenarios in {path.name}")
        scheduled += len(module.TESTS)
        try:
            run(module.TESTS)
        except (AssertionError, RuntimeError) as error:
            failures += 1
            print(f"FAILED in {path.name}: {str(error)[:300]}", flush=True)
        for text in getattr(module, "KNOWN", []):
            print(f"known difference, not run here: {path.stem}: {text}")
    if unmatched:
        raise SystemExit(f"No matching programs: {', '.join(sorted(unmatched))}")
    # 53 entries, including one that exercises five compiled MOSpeed games.
    if not scheduled or (not words and scheduled < 53):
        raise SystemExit(f"Only {scheduled} scenario entries selected")
    sys.exit(1 if failures else 0)
