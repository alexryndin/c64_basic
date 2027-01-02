"""Interactive driver for VICE's native monitor over a pseudo-terminal.

Unlike a playback script (games.py) this reads memory after each stop and
decides what to inject next, which is what a branching game menu needs.
pirates.py is built on it.

Random inputs are recorded and replayed. A game that seeds its random
numbers from the CIA timers (RND(0)) or from the SID oscillators takes
different paths on two machines whose timing differs. The stock run records
every such read and the native run is fed the same bytes, so both machines
execute the identical game.
"""
import os
import pty
import re
import select
import subprocess
import time
from pathlib import Path

from vice import cia_sample, environment, firmware, symbol


# The monitor prompt, e.g. "(C:$a474) ". VICE buffers stdout when it is a
# pipe, so the emulator runs on a pseudo-terminal and the output is per line.
PROMPT = re.compile(rb"\((?:C|8):\$[0-9a-f]{4}\) ")
STOP = re.compile(r"#(\d+) \(Stop on  exec ([0-9a-f]{4})\)")
# The register line ends with the number of cycles the C64 CPU has executed.
CYCLES = re.compile(r"\.C:[0-9a-f]{4}[^\n]*? (\d+)\s*$", re.M)
ANSI = re.compile(rb"\x1b\[[0-9;]*[A-Za-z]")
IRQ = 0xEA31          # the KERNAL interrupt entry, the same address on both ROM pairs


class CycleLimit(RuntimeError):
    """VICE quit because `limit` emulated seconds have passed: no machine left."""


class Machine:
    """One emulator. Checkpoints are re-created for every wait; their numbers
    only grow, so `delete` starts them from scratch each time:

        #1            RND(0), four bytes in the FAC
        #2...         other input sources, one or more registers
        last          the next stop: an address or a BASIC line
    """

    def __init__(self, rom="", disk=None, keybuf="", log="build/monitor.log", limit=None,
                 strict=True, registers=None, disk9=None, extra_args=()):
        self.rom = rom
        # Sources whose value spans several registers (e.g. RDTIM's A/X/Y);
        # the others are recorded from A alone.
        self.registers = registers or {}
        self.strict = strict       # fail when the recorded inputs do not suffice
        self.rnd = cia_sample(rom)
        self.sources = {}                      # name -> instruction after an input read
        self.conditions = {}                   # name -> optional VICE breakpoint condition
        self.samples = {}                      # name -> recorded values of the stock run
        self.replay = None                     # name -> iterator of recorded values
        self.traces = []                       # extra "trace" checkpoints kept across arm()
        self.commands = []
        self.log = []
        self.waiting = False
        self.cycles = 0
        self.spent = {"idle": 0, "active": 0}
        # Compare with identical power-on RAM, including bytes read by a
        # listing before it writes them (e.g. 2checker.bas at $C000).
        args = ["x64sc", "-default", "-pal", "-raminitrandomchance", "0",
                *firmware(rom), "-console", "-nativemonitor",
                "+sound", "-warp", "-initbreak", hex(symbol(rom, "readyx") if rom else 0xA474)]
        if disk:
            args += ["-drive8truedrive", "+trapdevice8", "-8", str(disk)]
        if disk9:
            args += ["-drive9type", "1541", "-drive9truedrive", "+trapdevice9", "-9", str(disk9)]
        if keybuf:
            args += ["-keybuf", keybuf]
        if limit:
            # Emulated seconds after power-on; VICE quits once they are over.
            args += ["-limitcycles", str(int(limit * 985248))]
        args += extra_args
        self.master, slave = pty.openpty()
        self.proc = subprocess.Popen(args, env=environment(), stdin=slave, stdout=slave,
                                     stderr=slave, bufsize=0, close_fds=True)
        os.close(slave)
        try:
            self.wait_prompt()
            self.cmd("bank ram\ndelete\nbreak " + self.rnd_hex())
        except Exception:
            self.close(log)
            raise
        self.log_path = log

    def rnd_hex(self):
        return f"{self.rnd:04x}"

    def wait_prompt(self, timeout=1800, count=1):
        """Read until `count` prompts appeared: one per command line."""
        buf = bytearray()
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                raise TimeoutError(bytes(buf[-300:]))
            ready, _, _ = select.select([self.master], [], [], min(left, 1))
            if not ready:
                if self.proc.poll() is not None:
                    raise EOFError(bytes(buf[-500:]))
                continue
            try:
                chunk = os.read(self.master, 65536)
            except OSError:
                chunk = b""
            if not chunk:
                # VICE quits by itself once the cycle limit is reached.
                if b"cycle limit" in buf:
                    raise CycleLimit(bytes(buf[-300:]))
                try:
                    code = self.proc.wait(timeout=5)
                except Exception:
                    code = "?"
                raise EOFError(f"VICE exited with code {code}: {bytes(buf[-500:])}")
            buf += chunk
            if buf.endswith(b" ") and len(PROMPT.findall(buf)) >= count:
                break
        self.log.append(bytes(buf))
        return ANSI.sub(b"", bytes(buf))

    def cmd(self, text, timeout=1800, record=True):
        os.write(self.master, text.encode() + b"\n")
        out = self.wait_prompt(timeout, text.count("\n") + 1).decode("latin-1")
        if record:
            self.commands.append(text)
        return out

    def run(self, timeout=3600):
        """Continue until a checkpoint other than a random source; return its output."""
        while True:
            os.write(self.master, b"x\n")
            out = self.wait_prompt(timeout).decode("latin-1")
            self.commands.append("x")
            hits = list(STOP.finditer(out))
            if not hits:
                if "cycle limit" in out:
                    raise CycleLimit(out[-600:])
                if "JAM" in out:
                    raise RuntimeError(out[-600:])
                continue
            if len(hits) != 1:
                raise RuntimeError(f"ambiguous stop:\n{out[-500:]}")
            # Each preceding trace has its own register dump and cycle count.
            # Keep those for callers that inspect the trace, but sample only
            # the instruction where execution actually stopped.
            stop = out[hits[0].start():]
            now = int(CYCLES.search(stop)[1])
            self.spent["idle" if self.waiting else "active"] += now - self.cycles
            self.cycles = now
            address = int(hits[0][2], 16)
            name = self.random_name(address)
            if name:
                self.sample(name, address, stop)
                continue
            return out

    def random_name(self, address):
        if address == self.rnd:
            return "rnd"
        return next((name for name, where in self.sources.items() if where == address), None)

    def sample(self, name, address, out):
        """Record a random input at `address`, or feed the recorded one.

        RND(0) has the four CIA timer bytes in the FAC. Other sources
        leave their input in A or the configured registers. Return the value
        supplied to the running program, including on replay."""
        stream = self.replay.get(name, iter(())) if self.replay is not None else None
        if name == "rnd":
            for _ in range(5):
                text = self.cmd("m 0062 0065", record=False)
                found = re.findall(r">C:0062 +((?:[0-9A-F]{2} ?){3}[0-9A-F]{2})", text, re.I)
                if found:
                    break
            else:
                raise RuntimeError("could not read the FAC at RND(0): " + repr(text[-200:]))
            current = found[0].strip()
        else:
            registers = self.registers.get(name, ("a",))
            current = tuple(re.search(rf" {reg.upper()}:([0-9A-F]{{2}})", out)[1]
                            for reg in registers)
        if stream is not None:
            try:
                current = next(stream)
            except StopIteration:
                if self.strict:
                    raise RuntimeError(f"this machine asked for more {name} samples "
                                       "than were recorded on stock") from None
                # Not strict: the recording simply continues from here.
                self.replay[name] = None
                stream = None
        if stream is None:
            self.samples.setdefault(name, []).append(current)
        if name == "rnd":
            self.cmd("> 0062 " + current)
        else:
            self.cmd("\n".join(f"r {reg} = ${value}" for reg, value in zip(registers, current)))
        return current

    def check_replay(self):
        for name, stream in (self.replay or {}).items():
            if stream is not None:
                assert next(stream, None) is None, f"unused inputs from {name}"

    def memory(self, start, stop):
        text = self.cmd(f"m {start:04x} {stop:04x}", record=False)
        # VICE separates four-byte groups with two spaces, then leaves at
        # least three spaces before the PETSCII preview (which may look hex).
        data = bytearray()
        for address, row in re.findall(r"^>C:([0-9a-f]{4}) +(.+)", text, re.I | re.M):
            if int(address, 16) != start + len(data):
                raise ValueError(f"unexpected memory row at ${address}")
            data.extend(bytes.fromhex(row.split("   ", 1)[0]))
        if len(data) != stop - start + 1:
            raise ValueError(f"read {len(data)} bytes at ${start:04x}-${stop:04x}")
        return bytes(data)

    def dump(self, path):
        path = Path(path)
        path.unlink(missing_ok=True)
        self.cmd(f'bsave "{path}" 0 0000 ffff', record=False)
        deadline = time.time() + 30
        while time.time() < deadline:
            if path.exists() and path.stat().st_size == 65536:
                return path.read_bytes()
            time.sleep(0.05)
        raise IOError(f"{path} was not written completely")

    def screen_snapshot(self, path, text):
        """Check a game screen, including colour RAM, not the RAM under I/O."""
        from games import display

        self.cmd("bank io")
        try:
            ram = self.dump(path)
        finally:
            self.cmd("bank ram")
        assert text in display(ram), (text, display(ram))
        return ram[1024:2024], bytes(c & 15 for c in ram[0xd800:0xdbe8] + ram[0xd020:0xd022])

    def arm(self, address=None, lines=None, skip=0, idle=False, addresses=()):
        """Make the next stop an address, the start of one of the BASIC `lines`
        or the first of several `addresses`.

        `idle` marks the time until this stop as waiting for the player."""
        commands = ["delete", "break " + self.rnd_hex()]
        for name, where in self.sources.items():
            condition = f" if {self.conditions[name]}" if name in self.conditions else ""
            commands.append(f"break {where:04x}{condition}")
        if lines:
            for number in lines:
                commands.append(f"break {address:04x} if (@ram:$39 == ${number & 255:02x}) "
                                f"&& (@ram:$3a == ${number >> 8:02x})")
        elif addresses:
            commands += [f"break {where:04x}" for where in addresses]
        else:
            commands.append(f"break {address:04x}")
        if skip:
            commands.append(f"ignore {2 + len(self.sources)} ${skip:x}")
        commands += self.traces
        self.waiting = idle
        self.cmd("\n".join(commands))

    def line(self):
        return int.from_bytes(self.memory(0x39, 0x3A), "little")

    def at_line(self, *lines, address=0xA7AE):
        """Run until the BASIC interpreter starts one of these lines (NEWSTT)."""
        self.arm(address, lines=lines)
        return self.run()

    def until(self, address, skip=0, idle=False):
        self.arm(address, skip=skip, idle=idle)
        return self.run()

    def until_any(self, addresses, skip=0):
        """Stop at any address, ignoring `skip` hits of the first address only."""
        self.arm(addresses=addresses, skip=skip)
        out = self.run()
        return int(STOP.search(out)[2], 16), out

    def set_register(self, name, value):
        self.cmd(f"r {name} = ${value:02x}")

    def wait_frames(self, count, checkpoint=IRQ):
        """Let `count` interrupts pass."""
        self.arm(checkpoint, skip=count - 1, idle=True)
        self.run()

    def type(self, text, gap=10):
        """Put `text` (str or bytes) into the keyboard queue one key per `gap` frames."""
        data = text.encode("ascii") if isinstance(text, str) else bytes(text)
        for byte in data:
            self.wait_frames(gap)
            self.keys(bytes([byte]))

    def keys(self, data):
        """Put bytes into the KERNAL keyboard queue."""
        self.cmd("> 0277 " + data.hex(" ") + f"\n> 00c6 {len(data):02x}")

    def screenshot(self, name):
        self.cmd(f'screenshot "{name}"')

    def attach(self, image, drive=8):
        self.cmd(f'attach "{Path(image).resolve()}" {drive}')

    def close(self, log=None):
        try:
            os.write(self.master, b"quit\n")
            self.proc.wait(timeout=60)
        except Exception:
            self.proc.kill()
        os.close(self.master)
        Path(log or self.log_path).parent.mkdir(parents=True, exist_ok=True)
        Path(log or self.log_path).write_bytes(b"".join(self.log))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
