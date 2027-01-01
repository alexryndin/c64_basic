"""Verify that trace output cannot change inputs or timings at a VICE stop."""
from monitor import CYCLES, STOP, Machine


with Machine(limit=30, log="build/check-monitor.log") as m:
    # LDA #$11 / LDA #$22 / LDA #$33 / STA $C010 / NOP / NOP
    m.cmd("> c000 a9 11 a9 22 a9 33 8d 10 c0 ea ea\nr pc = $c000")
    m.sources["value"] = 0xc006
    m.traces = ["trace exec c002", "trace exec c009"]
    out = m.until(0xc00a)
    assert m.samples == {"value": [("33",)]}, m.samples
    assert m.memory(0xc010, 0xc010) == b"\x33"
    assert "Trace  exec c009" in out
    assert m.cycles == int(CYCLES.search(out, STOP.search(out).end())[1])
    assert m.spent["active"] == m.cycles
print("VICE: preceding traces do not affect sampled registers or stop cycles")
