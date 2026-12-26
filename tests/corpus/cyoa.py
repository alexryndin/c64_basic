"""Choose-your-own-adventure (morarupasukaru/cyoa, MIT).

The repository is a Java web application that turns a JSON adventure into a
Commodore BASIC V2 listing (`AdventuresBasicService.toBasic`): every location
is a block of PRINT lines, the options, `INPUT "CHOICE";C`, one `IF C=n THEN
GOTO` per option and a `GOTO` back for any other number; a location without
options prints "THE END" and ends. No RND, no SYS. The generator is ported
here line for line (same line numbers) and `convert.py` tokenises the result
(lower-cased, as the web application tells its users to paste it).
The scenario walks `rainbow-bell-adventure.json` (24 locations, 2 ends) from
the village gate through the cave to the island and the festival, including an
invalid choice.
"""
import json
import re
import sys
import unicodedata
sys.path.insert(0, "tests")
sys.path.insert(0, "tests/corpus")
import games  # noqa: E402
import convert  # noqa: E402

NAME = "text-cyoa-rainbow-bell.json"
SOURCES = {NAME: (
    "morarupasukaru/cyoa/d25d83c33f9b629c6acf6f73e7ace3326a16b167/adventures-examples/rainbow-bell-adventure.json",
    "3f0c0ace55cf3ec8bbad84e20bff9024200ff08764c5af74e096cf73ddf804d6")}
games.SOURCES.update(SOURCES)

REPLACES = [("\u0153", "oe"), ("\u0152", "OE"), ("\u00e6", "ae"), ("\u00c6", "AE"), ("\u00df", "ss"),
            ("\u201c", '"'), ("\u201d", '"'), ("\u2019", "'"), ("\u2013", "-"), ("\u2014", "-"),
            ("\u2026", "...")]


# escape(), lines_of(), line_numbers() and to_basic() are a Python port of
# AdventuresBasicService from https://github.com/morarupasukaru/cyoa,
# distributed under the MIT licence:
#
# MIT License
#
# Copyright (c) 2026 morarupasukaru
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.


def escape(text):
    """AdventuresBasicService.escape(): ASCII only, upper case, "" for a quote."""
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    for old, new in REPLACES:
        text = text.replace(old, new)
    text = "".join(c for c in text if " " <= c <= "~").upper()
    return text.replace('"', '""')


def lines_of(text):
    return re.split(r"\r\n|\r|\n", text)


def line_numbers(adventure):
    numbers, number = {}, 100
    for location in adventure["locations"]:
        numbers[location["id"]] = number
        count = 1 + len(lines_of(location["text"]))
        options = location.get("options") or []
        if not options:
            number += (count + 2) * 10
            continue
        count += 1 + sum(len(lines_of(f"{i + 1}. {o['text']}")) for i, o in enumerate(options))
        number += (count + 2 + len(options)) * 10
    return numbers


def to_basic(adventure):
    numbers = line_numbers(adventure)
    out = []

    def emit(number, statement):
        out.append(f"{number} {statement}")

    def prints(number, text):
        for line in lines_of(text):
            emit(number, f'PRINT "{escape(line)}"')
            number += 10
        return number - 10

    number = 10
    emit(number, "REM CHOOSE YOUR OWN ADVENTURE")
    emit(number + 10, "PRINT CHR$(147)")
    emit(number + 20, f"GOTO {numbers[adventure['startLocationId']]}")
    choice_lines = {}
    for location in adventure["locations"]:
        number = numbers[location["id"]]
        emit(number, "PRINT CHR$(147)")
        number = prints(number + 10, location["text"])
        options = location.get("options") or []
        if not options:
            emit(number + 10, 'PRINT "THE END"')
            emit(number + 20, "END")
            continue
        emit(number + 10, 'PRINT ""')
        number += 10
        for index, option in enumerate(options):
            number = prints(number + 10, f"{index + 1}. {option['text']}")
        emit(number + 10, 'INPUT "CHOICE";C')
        choice_lines[location["id"]] = number + 10
        number += 10
        for index, option in enumerate(options):
            emit(number + 10, f"IF C={index + 1} THEN GOTO {numbers[option['locationId']]}")
            number += 10
        emit(number + 10, f"GOTO {numbers[location['id']]}")
    return "\n".join(out) + "\n", choice_lines


def listing(data):
    return to_basic(json.loads(data))[0].encode("ascii")


convert.CONVERTERS[NAME] = listing
convert.install()

# (location, choice): the second entry is an invalid choice that re-asks.
PATH = [("village-gate", 1), ("flower-garden", 2), ("dark-woods", 2), ("friendly-cave", 9),
        ("friendly-cave", 1), ("shining-crystal", 1), ("little-island", 1), ("tall-lighthouse", 1),
        ("old-village", 1), ("little-bakery", 1), ("village-square", 1), ("village-festival", 2)]


def adventure():
    from hashlib import sha256
    from pathlib import Path
    from urllib.request import urlopen
    path, digest = games.SOURCES[NAME]
    source = Path(".deps/games", NAME)
    data = source.read_bytes() if source.exists() else urlopen(
        "https://raw.githubusercontent.com/" + path, timeout=30).read()
    assert sha256(data).hexdigest() == digest
    return json.loads(data)


def scenario():
    story = adventure()          # same pinned file and digest as the harness
    _, choices = to_basic(story)
    texts = {location["id"]: escape(lines_of(location["text"])[0]) for location in story["locations"]}
    for place, choice in PATH:
        yield games.Step("input", choices[place], f"{choice}\r", texts[place])
    end = line_numbers(story)["happy-home"] + 10 * (2 + len(lines_of(story["locations"][-1]["text"])))
    yield games.Step("endcon", end, text="THE END")


TESTS = [
    (NAME, scenario),
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
