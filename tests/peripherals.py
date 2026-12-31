"""Use VICE's emulated peripherals with the paired ROMs."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import pty
import select
import subprocess
import tty

from vice import run, symbol, workspace


def tape_prompts():
    # Stop while the KERNAL is waiting for the physical PLAY switch.
    for command, message in [('LOAD', 'PRESS PLAY ON TAPE'),
                             ('SAVE"TEST"', 'PRESS RECORD & PLAY ON TAPE')]:
        screens = []
        for rom in (False, "native"):
            _, screen = run(command + "\n", extension=rom, extra_args=["+trapdevice1"],
                            stop_at=symbol(rom or "", "cs40"))
            assert message in " ".join(screen.split()), screen
            screens.append(screen)
        assert screens[0] == screens[1], screens
    print("Datasette: PLAY and RECORD prompts match stock ROMs")


def tape_round_trip():
    # A TAP v1 with some short pulses. VICE rejects a zero-length recording.
    tape = workspace / "drive.tap"
    initial = b"C64-TAPE-RAW" + bytes([1, 0, 0, 0]) + (2048).to_bytes(4, "little") + b"\x30" * 2048
    for writer, reader in (("native", False), (False, "native")):
        tape.write_bytes(initial)
        program = '10 PRINT "TAPE";6*7\nSAVE"DEMO",1\n'
        before, screen = run(program, extension=writer, tape=tape, record=True)
        assert "ERROR" not in screen and tape.stat().st_size > len(initial), screen
        after, screen = run('LOAD"DEMO",1\nRUN\n', extension=reader, tape=tape)
        end = int.from_bytes(before[45:47], "little")
        assert before[0x801:end] == after[0x801:end] and "TAPE 42" in screen, screen
    # The last TAP was written by stock ROMs. Bare LOAD must accept
    # the first header even though no filename was supplied.
    after, screen = run('LOAD\nRUN\n', extension="native", tape=tape)
    assert before[0x801:end] == after[0x801:end] and "TAPE 42" in screen, screen
    assert "SEARCHING FOUND DEMO LOADING" in " ".join(screen.split()), screen

    def load_at(secondary, address, data):
        # SETNAM, SETLFS and LOAD: request $40F9 so the end address
        # returned in X/Y must carry into the next page on relocation.
        commands = ('POKE780,0:SYS65469\n'
                    f'POKE780,1:POKE781,1:POKE782,{secondary}:SYS65466\n'
                    'POKE780,0:POKE781,249:POKE782,64:SYS65493\n')
        ram, screen = run(commands, extension="native", tape=tape)
        end = address + len(data)
        assert ram[address:end] == data and not ram[783] & 1, screen
        assert int.from_bytes(ram[781:783], "little") == end, screen

    load_at(0, 0x40f9, before[0x801:end])
    load_at(1, 0x801, before[0x801:end])
    # A fixed-address header overrides the requested destination even for SA=0.
    tape.write_bytes(initial)
    before, screen = run('POKE44,16:POKE4096,0:NEW\n10 PRINT "FIXED"\nSAVE"FIXED",1,1\n',
                         extension="native", tape=tape, record=True)
    assert "SAVING FIXED" in screen and "ERROR" not in screen, screen
    end = int.from_bytes(before[45:47], "little")
    load_at(0, 0x1001, before[0x1001:end])
    print("Datasette: stock/native TAP exchange, relocatable and fixed headers OK")
    tape.write_bytes(initial)
    _, screen = run('10 OPEN 3,1,1,"DATA":PRINT#3,"ALPHA":CLOSE3\nRUN\n',
                    extension="native", tape=tape, record=True)
    assert "ERROR" not in screen, screen
    _, screen = run('10 OPEN 3,1,0,"DATA":INPUT#3,A$:PRINT "GOT:";A$:CLOSE3\nRUN\n',
                    extension="native", tape=tape)
    assert "GOT:ALPHA" in screen, screen
    print("Datasette: sequential file through PRINT# and INPUT# OK")


def serial_disk():
    disk = workspace / "drive.d64"
    subprocess.run(["c1541", "-format", "test,01", "d64", disk],
                   check=True, stdout=subprocess.DEVNULL)
    args = dict(disk=disk, extra_args=["+trapdevice8", "-drive8truedrive"], extension="native")
    _, screen = run('10 OPEN 1,8,15,"I0"\n'
                    '20 INPUT#1,A,B$,C,D:PRINT A,B$,C,D:CLOSE1\nRUN\n', **args)
    assert "RUN 0 OK 0 0 READY." in " ".join(screen.split()), screen
    _, screen = run('10 OPEN 3,8,3,"DATA,S,W":PRINT#3,"ALPHA";:CLOSE3\n'
                    '20 OPEN 4,8,4,"DATA,S,R":INPUT#4,A$:PRINT A$,ST:CLOSE4\nRUN\n', **args)
    assert "ALPHA 64" in " ".join(screen.split()) and "ERROR" not in screen, screen
    _, screen = run('10 OPEN 3,8,3,"HEX,S,W":PRINT#3,"-[FF],+[10],[FFFF]":CLOSE3\n'
                    '20 OPEN 4,8,4,"HEX,S,R":INPUT#4,A,B,C:CLOSE4:PRINT A;B;C\nRUN\n', **args)
    assert "RUN -255 16 65535 READY." in " ".join(screen.split()), screen
    for i, field in enumerate(('"[G]"', '"[10000]"', '"[C"+CHR$(150)+"]"', '"[FF"')):
        _, screen = run(f'10 OPEN 3,8,3,"BAD{i},S,W":PRINT#3,{field}:CLOSE3\n'
                        f'20 OPEN 4,8,4,"BAD{i},S,R":INPUT#4,A:CLOSE4:PRINT A\nRUN\n', **args)
        assert "?FILE DATA ERROR IN 20" in " ".join(screen.split()), screen
    _, screen = run('10 PRINT "TEST"\nSAVE"TEST",8\nVERIFY"TEST",8\n'
                    '10 PRINT "OOPS"\nVERIFY"TEST",8\n', **args)
    assert "VERIFYING OK" in " ".join(screen.split()), screen
    assert "?VERIFY ERROR" in " ".join(screen.split()), screen
    _, screen = run('LOAD"NOSUCH",8\n', **args)
    assert "FILE NOT FOUND ERROR" in " ".join(screen.split()), screen
    print("IEC: sequential file, status, VERIFY and missing file OK")


def disk_exchange():
    """Cross sector boundaries and switch between two open IEC devices."""
    for writer, reader in (("", "native"), ("native", "")):
        disks = [workspace / f"drive{unit}-{writer}.d64" for unit in (8, 9)]
        for disk in disks:
            subprocess.run(["c1541", "-format", "test,03", "d64", disk],
                           check=True, stdout=subprocess.DEVNULL)
        args = dict(disk=disks[0], extra_args=["+trapdevice8", "-drive8truedrive"],
                    cycle_limit=120000000)
        _, screen = run('10 OPEN 3,8,3,"CROSS,S,W"\n'
                        '20 FOR I=0 TO 511:PRINT#3,CHR$(I AND 255);:NEXT:CLOSE3\nRUN\n',
                        extension=writer, **args)
        assert "ERROR" not in screen, screen
        # GET# represents a zero byte as an empty string. Save ST immediately
        # after each byte so that EOI must occur on the very last one.
        ram, screen = run('10 OPEN 4,8,4,"CROSS,S,R"\n'
                          '20 FOR I=0 TO 511:GET#4,A$:S=ST:IF S AND I<511 THEN STOP\n'
                          '30 POKE 49152+I,ASC(A$+CHR$(0)):NEXT\n'
                          '40 CLOSE4:PRINT S;I\nRUN\n', extension=reader, **args)
        assert "RUN 64 512 READY." in " ".join(screen.split()), screen
        assert ram[0xc000:0xc200] == bytes(range(256))*2
        args["extra_args"] += ["-drive9type", "1541", "+trapdevice9", "-drive9truedrive",
                               "-9", str(disks[1])]
        _, screen = run('10 OPEN 3,8,3,"ONE,S,W":OPEN 4,9,4,"TWO,S,W"\n'
                        '20 PRINT#3,"DEVICE8":PRINT#4,"DEVICE9":CLOSE4:CLOSE3\n'
                        '30 OPEN 3,8,3,"ONE,S,R":OPEN 4,9,4,"TWO,S,R"\n'
                        '40 INPUT#4,B$:INPUT#3,A$:CLOSE3:CLOSE4:PRINT A$;B$\nRUN\n',
                        extension=reader, **args)
        assert "RUN DEVICE8DEVICE9 READY." in " ".join(screen.split()), screen
    print("IEC: all 256 bytes across sectors in both directions, EOI and two 1541 drives OK")


def rs232():
    # KERNAL 901227-03 leaves RINONE ($a9) unset on the first OPEN.
    # Arm the start-bit check explicitly, just as on the stock ROM.
    program = ('10 OPEN 2,2,0,CHR$(6)+CHR$(0)\n'
               '15 POKE169,1:GET#2,A$:PRINT#2,"ABC";\n'
               '20 FOR I=1 TO 300:GET#2,A$:B$=B$+A$:IF LEN(B$)<5 THEN NEXT\n'
               '30 PRINT "CHAR:";B$:CLOSE2:PRINT ST,PEEK(56)\nRUN\n')

    def reply(port):
        received = b""
        while len(received) < 3:
            if not select.select([port], [], [], 30)[0]:
                raise TimeoutError(f"RS-232 received {received!r}")
            received += os.read(port, 32)
        assert received == b"ABC", received
        os.write(port, b"HELLO")

    for extension in (False, "native"):
        host, device = pty.openpty()
        try:
            tty.setraw(device)
            with ThreadPoolExecutor(max_workers=1) as peer:
                exchange = peer.submit(reply, host)
                ram, screen = run(program, extension=extension, extra_args=[
                    "-userportdevice", "2", "+rsuserup9600", "-rsuserbaud", "300",
                    "-rsdev1baud", "300", "-rsuserdev", "0", "-rsdev1", os.ttyname(device)])
                exchange.result()
            assert "CHAR:HELLO 0 160" in " ".join(screen.split()), screen
            assert ram[0x37:0x39] == b"\x00\xa0"
        finally:
            os.close(host)
            os.close(device)
    print("RS-232: 300 baud in both directions and buffer release OK")


def reu():
    # Copy the assembled six bytes from $c000 through the REU to $c100.
    program = Path("examples/border.bas").read_text() + """80 FOR I=0 TO 1
90 POKE57090,0:POKE57091,192+I:POKE57092,0:POKE57093,0:POKE57094,0
100 POKE57095,6:POKE57096,0:POKE57089,144+I:NEXT
RUN
"""
    ram, screen = run(program, extension="native", extra_args=["-reu", "-reusize", "512"])
    assert ram[0xc000:0xc006] == ram[0xc100:0xc106] == bytes.fromhex("a9028d20d060"), screen
    print("REU: assembled code transferred in both directions")


if __name__ == "__main__":
    serial_disk()
    disk_exchange()
    tape_prompts()
    tape_round_trip()
    rs232()
    reu()
