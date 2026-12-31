"""Play games with the IRQ clock running, then replay just their time inputs."""
from pathlib import Path
import shutil

import games
from monitor import Machine
from vice import symbol, workspace


def compare(name, steps, clocks, cia=0, boot='load"*",8\\nrun\\n'):
    image = games.disk_image(name)
    out = Path("build/clock") / image.stem
    out.mkdir(parents=True, exist_ok=True)

    def play(rom, samples=None):
        disk = workspace / "clock.d64"
        shutil.copyfile(image, disk)
        tag = "replay" if samples else rom or "stock"
        states = []
        with Machine(rom, disk=disk, keybuf=boot, limit=210, log=out / f"{tag}.log") as m:
            m.until(0xa871)  # RUN
            # PACKCLOCK, after RDTIM and before the three registers enter
            # the FAC. Neither the clock at $A0 nor the IRQ vector is changed.
            m.sources["clock"] = 0xaf87
            m.registers["clock"] = ("a", "x", "y")
            if samples:
                m.replay = {key: iter(values) for key, values in samples.items()}
            for i, step in enumerate(steps):
                assert not (step.commands or step.skip or step.joystick), step
                pc = symbol(rom, step.routine)
                if step.at_line:
                    m.at_line(step.line, address=pc)
                else:
                    m.until(pc)
                assert m.line() == step.line, (name, tag, step)
                m.cmd("bank io")
                ram = m.dump(out / f"{tag}-{i}.bin")
                m.cmd("bank ram")
                assert ram[0x314:0x316] == b"\x31\xea"  # normal IRQ handler
                assert step.text in games.display(ram), (name, tag, step, games.display(ram))
                state = games.state(ram, name)
                state["RND seed"] = ram[0x8b:0x90]
                states.append(state)
                if step.keys:
                    m.keys(step.keys.encode("ascii"))
            m.check_replay()
            if not samples:
                ticks = [int(y + x + a, 16) for a, x, y in m.samples["clock"]]
                assert len(ticks) == clocks and ticks[0] > 0, (tag, ticks)
                assert all(a < b for a, b in zip(ticks, ticks[1:])), (tag, ticks)
                assert len(m.samples.get("rnd", [])) == cia, (tag, m.samples)
            return states, m.samples

    expected, inputs = play("")
    play("native")  # own times and random choices, same input prompts
    actual, _ = play("native", inputs)
    for i, (left, right) in enumerate(zip(expected, actual, strict=True)):
        for region in left:
            assert left[region] == right[region], (name, i, region, out)
    print(f"{name}: live clocks on both machines; {len(expected)} states match "
          f"after replaying {clocks} TI and {cia} CIA reads")
