"""Dungeon of Doom (HAnthonyHoyt/c64-dungeon-of-doom, no licence file):
three Usborne "Write your own fantasy games" listings for the C64.

Pure BASIC V2: two-dimensional arrays, string arrays, VAL, many prints with
POKE 214/211 cursor positioning (no SYS), RND(1) for the eight attributes,
the money and the haggling. Keys: a/z move, +/- change, SPACE confirms, offers
are typed. Keep the short scenario up to OPEN, then run all three programs
with the Datasette. Each machine plays using the other machine's saves.
"""
from pathlib import Path
import sys
sys.path.insert(0, "tests")
import games  # noqa: E402
from monitor import Machine  # noqa: E402
from vice import BLANK_TAP, symbol, workspace  # noqa: E402

NAME = "text-dd-character.bas"
LEVEL = "text-dd-dungeon.bas"
GAME = "text-dd-game.bas"
SOURCE = "HAnthonyHoyt/c64-dungeon-of-doom/088fd3aab226ec51984c6de2773d525441b35e8d/"
games.SOURCES[NAME] = (SOURCE + "character.bas",
                       "8d11a04738a156d78d534e69b82c8edc25f26aeeabef33e0572c69de229085e6")
games.SOURCES[LEVEL] = (SOURCE + "dungeon.bas",
                        "8fb390e0ba18d0e0473a1bd64670780e8ac0a4f3b6aa2f8af0cb3db9fbd3816e")
games.SOURCES[GAME] = (SOURCE + "game.bas",
                       "935271f22f089609213d01e172948d5a3f160c2bc25eb4b06ee6042d1e1ae351")


def scenario():
    # Attribute menu (a/z move, +/- change), SPACE confirms.
    yield games.Step("get", 720, "+", "CHARACTER CREATION")
    yield games.Step("get", 720, "-", "CHARACTER CREATION", skip=1)
    yield games.Step("get", 720, "Z", ">STRENGTH 3", skip=1)
    yield games.Step("get", 720, "A", ">VITALITY 3", skip=1)
    # Three shops (armoury, accoutrements, emporium): - asks for an offer,
    # + buys, SPACE leaves the shop. A wanderer may not buy the two-hand sword.
    yield games.Step("get", 720, " ", ">STRENGTH 3", skip=1)
    yield games.Step("get", 720, "-", "CHOOSE WELL SIRE!", skip=1)
    yield games.Step("get", 1710, "10\r", "YOUR OFFER", skip=1)
    yield games.Step("get", 720, "+", "NOT FOR WANDERER", skip=3)
    yield games.Step("get", 720, " ", "NOT FOR WANDERER", skip=1)
    yield games.Step("get", 720, " ", "ACCOUTREMENTS", skip=1)
    yield games.Step("get", 720, " ", "EMPORIUM", skip=1)
    yield games.Step("get", 1710, "FRED\r", "NAME THY CHARACTER", skip=1)
    yield games.Step("newstt", 400, text="NAME THY CHARACTER", at_line=True)   # name accepted
    yield games.Step("open", 530, text="ONE MOMENT PLEASE")


def record(ram):
    """Read the S$ scalar before PRINT# or after the last INPUT#."""
    start = int.from_bytes(ram[45:47], "little")
    stop = int.from_bytes(ram[47:49], "little")
    for pos in range(start, stop, 7):
        if ram[pos:pos+2] == b"S\x80":
            address = int.from_bytes(ram[pos+3:pos+5], "little")
            return ram[address:address+ram[pos+2]]
    raise AssertionError("missing S$")


def run_tape(name, rom, tapes):
    folder = Path("build/known/doom") / (rom or "stock")
    folder.mkdir(parents=True, exist_ok=True)
    states = []
    with Machine(rom, disk=games.disk_image(name), keybuf='load"*",8\\nrun\\n',
                 limit=200, log=folder / f"{name}.log") as m:
        m.cmd('resset "TrapDevice1" "0"')
        m.until(symbol(rom, "run"))
        start = m.cycles

        def check(step):
            address = symbol(rom, step.routine)
            if step.at_line:
                m.at_line(step.line, address=address)
            else:
                m.until(address, skip=step.skip)
            m.cmd("bank io")
            ram = m.dump(folder / f"{name}-{len(states)}.bin")
            m.cmd("bank ram")
            base = 0x400 if name == NAME else 0x8000
            text = games.display(ram, base)
            assert m.line() == step.line and step.text in text, (name, step, m.line(), text)
            assert ram[0x288] == base >> 8
            state = games.state(ram, name)
            state["seed"] = ram[0x8b:0x90]
            state["tape"] = (ram[0x90], ram[0x98], ram[0x99], ram[0x9a])
            if base == 0x8000:
                assert ram[0xdd00] & 3 == 1 and ram[0xd018] == 3
                state["game screen"] = ram[base:base+1000]
                state["charset"] = ram[0x8800:0x9000]
            states.append(state)
            if step.keys:
                m.keys(step.keys.encode("ascii"))
            return ram

        def eject():
            m.cmd("tapectrl 0\ndetach 1")

        if name != GAME:
            if name == NAME:
                for step in scenario():
                    ram = check(step)
                assert record(ram).endswith(b"FRED -WANDERER")
            else:
                # Entrance at (1,1), wall to the south; vase, chest and idol east.
                for key in "5Z1AM2M3M4S":
                    check(games.Step("get", 100, key, "THIS IS LEVEL: 1"))
                check(games.Step("get", 430, " ", "ANY KEY TO SAVE"))
                ram = check(games.Step("open", 550))
                assert record(ram) == b"khij" + b"f"*11 + b"g" + b"f"*209 + b"aaa"
            path = workspace / f"{name}-{rom or 'stock'}.tap"
            path.write_bytes(BLANK_TAP)
            m.attach(path, 1)
            m.cmd("tapectrl 4")
            if name == LEVEL:
                check(games.Step("get", 100, "F", "THIS IS LEVEL: 2"))
            end = check(games.Step("stop", 560 if name == NAME else 220, at_line=True))
            eject()
            assert end[0x98] == 0 and path.stat().st_size > len(BLANK_TAP)
            tapes[name] = path, record(ram)
        else:
            for source, prompt, op, close in ((NAME, "HERO", 2030, 2050),
                                              (LEVEL, "DUNGEON", 1790, 1810)):
                path, expected = tapes[source]
                check(games.Step("get", 390, " ", f"PREPARE {prompt} TAPE"))
                check(games.Step("open", op))
                m.attach(path, 1)
                m.cmd("tapectrl 1")
                loaded = check(games.Step("close", close))
                eject()
                assert record(loaded) == expected, (rom, source)
            # Turn south, try the wall, turn east, collect and use supplies,
            # take the treasure, then reach for the idol.
            for key in "NNNMBGMPGMG":
                check(games.Step("get", 40, key, "FRED -WANDERER"))
            final = check(games.Step("stop", 340, text="THY QUEST IS OVER! THY SCORE= 201",
                                     at_line=True))
            assert final[0x98] == 0
            assert states[10]["game screen"][281] == 0xc7  # wall below the player
            assert states[-1]["game screen"][241:245] == bytes.fromhex("cbc6c4ca")
        return states, m.cycles - start


def compare_tapes():
    tapes = {"": {}, "native": {}}
    for name in (NAME, LEVEL, GAME):
        stock, original = run_tape(name, "", tapes["native" if name == GAME else ""])
        native, cycles = run_tape(name, "native", tapes["" if name == GAME else "native"])
        for i, (a, b) in enumerate(zip(stock, native, strict=True)):
            for region in a:
                assert a[region] == b[region], (name, i, region)
        print(f"{name}: TAP, {len(stock)} stops, {original/games.PAL_HZ:.3f}s "
              f"{cycles/games.PAL_HZ:.3f}s {original/cycles:.3f}x")


TESTS = [
    (NAME, scenario),
    compare_tapes,
]


if __name__ == "__main__":
    import replay
    replay.run(TESTS)
