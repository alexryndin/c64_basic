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
    failures = 0
    for path in sorted((HERE / "corpus").glob("*.py")):
        # known-*.py reproduce documented differences and are run by hand.
        if path.stem in ("convert", "__init__") or path.stem.startswith("known-"):
            continue
        if words and not any(word in path.stem for word in words):
            continue
        module = importlib.import_module(path.stem)
        try:
            run(getattr(module, "TESTS", []))
        except (AssertionError, RuntimeError) as error:
            failures += 1
            print(f"FAILED in {path.name}: {str(error)[:300]}", flush=True)
        for text in getattr(module, "KNOWN", []):
            print(f"known difference, not run here: {path.stem}: {text}")
    sys.exit(1 if failures else 0)
