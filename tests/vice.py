from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path("tools").resolve()))
from opcodes import rows

# Separate monitor scripts, RAM snapshots and VICE state for concurrent builds.
session = tempfile.TemporaryDirectory(dir="build")
workspace = Path(session.name).resolve()


def environment():
    home = workspace / "home"
    for folder in [".local/state/vice", ".config/vice"]:
        (home / folder).mkdir(parents=True, exist_ok=True)
    return dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                XDG_STATE_HOME=str(home / ".local/state"))


def check_cold_boot():
    # No monitor, generated ROMs, or RAM loader. Only the assembled 6510
    # program can signal success by writing 42 to VICE's debug port.
    program = ("10 !org $c000\n20 !lda #42\n30 !sta $d7ff\n40 !rts\n"
               "50 !end\n60 sys49152\nrun\n")
    for standard in ("-pal", "-ntsc"):
        args = ["x64sc", "-default", "-console", standard, "+sound", "-warp",
                "+easyflashcrtwrite", "-cartcrt", "build/inline.crt", "-debugcart",
                "-limitcycles", "7000000", "-keybuf", program.replace("\n", "\\n")]
        result = subprocess.run(args, env=environment(), capture_output=True, timeout=15)
        assert result.returncode == 42, (standard, result.stdout, result.stderr)
    print("PAL and NTSC cold boots OK with only the cartridge attached")


def run(program, interactive=False, extension="cart", rom="basic.bin", disk=None):
    args = ["x64sc", "-default", "-basic", str((Path("build") / rom).resolve()),
            "-kernal", str(Path("build/kernal.bin").resolve())]
    monitor = []
    if extension == "cart":
        # VICE 3.10's flash writeback resets the CRT subtype and title.
        args += ["+easyflashcrtwrite", "-cartcrt", str(Path("build/inline.crt").resolve())]
    elif extension == "ram":
        monitor.append('bload "build/inline.bin" 0 9b00')
        program = "sys39680\nclr\n" + program
    elif extension:
        raise ValueError(extension)
    if disk:
        args += ["-8", str(disk)]
    if not interactive:
        args += ["-console", "-nativemonitor", "+sound", "-warp", "-limitcycles", "30000000"]
        monitor += ["break cfff"]
        program += "sys53247\n"
    if monitor:
        monitor += ["delete 1", "x"]
        if not interactive:
            monitor += [f'bsave "{workspace}/dump.bin" 0 0000 ffff', "quit"]
        script = workspace / "start.mon"
        script.write_text("\n".join(monitor) + "\n")
        args += ["-initbreak", "0xa474", "-moncommands", str(script)]
    args += ["-keybuf", program.lower().replace("\n", "\\n")]
    env = environment()
    if interactive:
        subprocess.run(args, env=env, check=True)
        return
    dump = workspace / "dump.bin"
    dump.unlink(missing_ok=True)
    result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=15)
    Path("build/vice.log").write_bytes(result.stdout)
    if result.returncode or not dump.exists():
        raise RuntimeError(result.stdout.decode(errors="replace")[-1800:])
    ram = dump.read_bytes()
    Path("build/dump.bin").write_bytes(ram)
    assert len(ram) == 65536
    screen = "".join(chr(c+64 if c < 32 else c) for c in ram[1024:2024])
    return ram, screen


def check_messages():
    # SYS reads the X register from 781. $A437 invokes the BASIC error vector.
    for first in range(1, 31, 3):
        program = "".join(f"POKE781,{i}:SYS42039\n" for i in range(first, first+3))
        stock, screen = run(program, extension=False)
        compact, actual = run(program, extension=False, rom="compact.bin")
        assert screen.count("ERROR") == 3, screen
        assert compact[0xa000:0xc000] == Path("build/compact.bin").read_bytes()
        assert stock[1024:2024] == compact[1024:2024], (first, screen, actual)
    print("All 30 error vector messages match the original screen")


def check_opcodes(extension):
    forms = {"s": "", "r": " TARGET", "i": " #$42", "z": " $42",
             "x": " $42,X", "w": " $42,Y", "y": " ($42,X)", "p": " ($42),Y",
             "a": " $1234", "X": " $1234,X", "Y": " $1234,Y", "j": " ($1234)"}
    cases = [(name, mode) for name, row in rows.items() for mode in row]
    assert len(cases) == 151
    for pos in range(0, len(cases), 15):
        lines = [name + forms[mode] for name, mode in cases[pos:pos+15]]
        source = "\n".join(lines + ["TARGET:", "RTS", ""])
        Path("build/reference.s").write_text(source)
        subprocess.run([".deps/cc65/bin/ca65", "build/reference.s", "-o",
                        "build/reference.o"], check=True)
        subprocess.run([".deps/cc65/bin/ld65", "-t", "none", "-S", "0xc000",
                        "build/reference.o", "-o", "build/reference.bin"], check=True)
        expected = Path("build/reference.bin").read_bytes()
        program = "10 !ORG $C000\n" + "".join(
            f"{i} ! {line}\n" for i, line in enumerate(source.splitlines(), 20))
        ram, screen = run(program + "99 !END\nRUN\n", extension=extension)
        actual = ram[0xc000:0xc000+len(expected)]
        assert actual == expected and "ERROR" not in screen, (source, screen, actual.hex(), expected.hex())
    print(f"{extension}: 151 official opcode encodings match ca65")


def check_basic():
    program = """10 FOR I=1 TO 5:S=S+I:NEXT
20 DATA 4,"TEST":READ N,A$
30 IF S<>15 THEN STOP
40 GOSUB 60:END
60 PRINT A$;S*N:RETURN
LIST
RUN
"""
    snapshots = []
    for extension in (False, "cart", "ram"):
        ram, screen = run(program, extension=extension)
        assert "TEST 60" in screen and "ERROR" not in screen, screen
        snapshots.append(ram[0x801:int.from_bytes(ram[45:47], "little")])
    assert snapshots[0] == snapshots[1] == snapshots[2]
    print("BASIC V2 token stream and program results match")


def check_labels():
    ram, screen = run("""10 !ORG $C000
50 ! BNE LOOP
30 ! LOOP:
20 ! JMP START
40 ! INX
60 ! START:
70 ! LDX #%11
80 ! LDA $0400,X
90 ! AND #255 ; AND:OR
100 ! RTS
110 !END
RUN
LIST
""")
    assert ram[0xc000:0xc00e] == bytes.fromhex("4c06c0 e8 d0fd a203 bd0004 29ff 60"), screen
    assert "90 ! AND #255 ; AND:OR" in screen
    print("LIST, out-of-order input, forward and backward references OK")


def check_memory():
    ram, screen = run("")
    assert "38911 BASIC BYTES FREE" in screen
    assert ram[0x37:0x39] == b"\x00\xa0"
    assert ram[0x2b:0x2d] == b"\x01\x08"
    assert ram[0x304:0x306] != b"\x7c\xa5"
    assert ram[0x308:0x30a] != b"\xe4\xa7"
    # Move the entire BASIC source (and therefore the symbol table) under ROML.
    program = """POKE43,1:POKE44,128:POKE32768,0:NEW
10 !ORG $C000
20 ! JMP LONGERLABEL
30 ! LONG:
40 ! NOP
50 ! LONGERLABEL:
60 ! LDA #$44
70 ! STA $0400
80 ! BNE LONG
90 ! RTS
100 !END
110 PRINT "DONE"
RUN
RUN
"""
    ram, screen = run(program)
    assert ram[0x2b:0x2d] == b"\x01\x80"
    assert ram[0xc000:0xc00c] == bytes.fromhex("4c04c0 ea a944 8d0004 d0f8 60"), screen
    assert screen.count("DONE") == 3 and "ERROR" not in screen, screen
    # More than 128 labels; cross a page boundary in the table.
    labels = "".join(f"{30+i} !L{chr(65+i//26)}{chr(65+i%26)}:\n" for i in range(131))
    ram, screen = run("10 !ORG $C000\n20 !JMP LFA\n" + labels
                      + "200 !RTS\n210 !END\nRUN\n")
    assert ram[0xc000:0xc004] == bytes.fromhex("4c03c060"), screen
    block = """10 !ORG $C000
20 ! START:
30 ! LDA #$02
40 ! BNE START
50 !END
"""
    ram, screen = run('5 DIM A%(16000):A%(16000)=32767:A$="MEMORY"+" OK"\n'
                      + block + "60 PRINT A$;A%(16000)\nRUN\n")
    assert ram[0x32] >= 128 and ram[0x37:0x39] == b"\x00\xa0"
    assert ram[0xc000:0xc004] == bytes.fromhex("a902 d0fc")
    assert "MEMORY OK 32767" in screen, screen
    for available in (3, 4):
        ram, screen = run(f"5 POKE51,PEEK(49)+{available}:POKE52,PEEK(50)\n"
                          + block + "RUN\n")
        if available == 3:
            assert "OUT OF MEMORY ERROR IN 20" in " ".join(screen.split()), screen
        else:
            assert ram[0xc000:0xc004] == bytes.fromhex("a902 d0fc"), screen
    print("Cartridge: upper RAM, repeated RUN, arrays, strings and symbol bounds OK")


def check_disk(export=False):
    with tempfile.TemporaryDirectory(dir="build") as directory:
        disk = Path(directory).resolve() / "test.d64"
        subprocess.run(["c1541", "-format", "inline,01", "d64", str(disk)],
                       check=True, stdout=subprocess.DEVNULL)
        program = Path("examples/border.bas").read_text()
        before, screen = run(program + 'SAVE"DEMO",8\n', disk=disk)
        assert "ERROR" not in screen, screen
        after, screen = run('LOAD"DEMO",8\nRUN\n', disk=disk)
        end = int.from_bytes(before[45:47], "little")
        assert before[0x801:end] == after[0x801:end], screen
        assert after[0xc000:0xc006] == bytes.fromhex("a9028d20d060"), screen
        assert "BACK TO BASIC" in screen, screen
        if export:
            shutil.copyfile(disk, "build/demo.d64")
            print("Created build/demo.d64")
    print("SAVE and LOAD across cold boots preserve the inline program")


def check_errors(rom="basic.bin"):
    for body, error in [
        ("20 ! STA #1", "SYNTAX ERROR IN 20"),
        ("20 ! JMP MISSING", "SYNTAX ERROR IN 20"),
        ("20 ! HERE:\n30 ! HERE:", "SYNTAX ERROR IN 30"),
        ("20 ! LDA #256", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! BNE $C082", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! JMP 65536", "ILLEGAL QUANTITY ERROR IN 20"),
        ("20 ! RTS $10", "SYNTAX ERROR IN 20"),
        ("20 ! STA", "SYNTAX ERROR IN 20"),
        ("20 ! BNE #1", "SYNTAX ERROR IN 20"),
        ("20 ! LDB $2000", "SYNTAX ERROR IN 20"),
    ]:
        _, screen = run(f"10 !ORG $C000\n{body}\n40 !END\nRUN\n", rom=rom)
        assert error in " ".join(screen.split()), (body, screen)
    _, screen = run("10 !ORG $CFFF\n20 ! LDA #1\n30 !END\nRUN\n", rom=rom)
    assert "ILLEGAL QUANTITY ERROR IN 20" in " ".join(screen.split()), screen
    print(f"{rom}: invalid operands, labels, ranges and output bounds rejected")


if __name__ == "__main__":
    cartridge = Path("build/inline.crt")
    image = cartridge.read_bytes()
    assert image[0x16:0x1b] == bytes.fromhex("0020 0100 01"), "Expected EasyFlash subtype 1"
    example = Path("examples/border.bas").read_text()
    if "--interactive" in sys.argv:
        run(example + "list\n", interactive=True)
    elif "--demo" in sys.argv:
        check_disk(export=True)
    else:
        check_cold_boot()
        for rom in ("basic.bin", "compact.bin"):
            ram, screen = run(example + "run\n", rom=rom)
            assert ram[0xc000:0xc006] == bytes.fromhex("a9 02 8d 20 d0 60")
            assert ram[0xd020] & 15 == 2 and screen.count("BACK TO BASIC") == 2, screen
            print(f"{rom}: inline assembly, SYS and return to BASIC OK")
            check_errors(rom)
        check_basic()
        check_labels()
        check_memory()
        check_disk()
        for extension in ("cart", "ram"):
            check_opcodes(extension)
        check_messages()
    assert cartridge.read_bytes() == image, "VICE changed the cartridge image"
