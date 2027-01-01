"""Compare ROM behaviour against a separate stock C64, including stored values."""
from vice import run


def statement(address, body, argument=False):
    """Call a V2 statement from a SYS extension at $C000."""
    # Drop the SYS return address, leaving the BASIC dispatcher on the
    # stack. CHRGET consumes the comma in SYS49152,100; CHRGOT reads EOL.
    code = [0x68, 0x68, 0x20, 0x73 if argument else 0x79, 0, 0x4c, address & 255, address >> 8]
    return ('10 FOR I=0 TO 7:READ A:POKE49152+I,A:NEXT\n'
            '20 DATA ' + ','.join(map(str, code)) + '\n' + body + 'RUN\n')


cases = [
    '10 FOR I=1 TO 5\n20 PRINT I;\n30 NEXT\nRUN\n',
    '10 A=B:C$=D$:PRINT A;LEN(C$)\nRUN\n',
    '10 FOR I=1 TO 5:GOSUB 12345:NEXT:END\n12345 PRINT I;:RETURN\nRUN\n',
    'PRINT (4),INT(-1.5),SQR(4),2^3,2^-3\n',
    '10 A=.123456789:B=-9876.54321:C=A/B:D=A*B:E=B+A:F=B-A\n'
    '20 PRINT A;B;C;D;E;F\nRUN\n',
    '10 A=LOG(2):B=EXP(.72):C=SIN(1):D=COS(2):E=TAN(3):F=ATN(4)\n'
    '20 PRINT A;B;C;D;E;F\nRUN\n',
    '10 A=RND(-9):B=RND(1):C=RND(1)\n20 PRINT A;B;C;RND(0+1)\nRUN\n',
    # 5tookitoptimized.bas calls QSETNR directly from its shape painter.
    # Enter the same address on both machines and observe the next number.
    'A=RND(-1):SYS57534:PRINT RND(1)\n',
    'PRINT 1E-25;1E25;-.3;(.1+.2)-.3;1/3;5/7;ABS(-1);SGN(-1)\n',
    '10 FOR I=-25 TO 25:S=S+I/7:T=T+I*I:U=U+SIN(I):NEXT\n'
    '20 PRINT S;T;U\nRUN\n',
    'PRINT "A"="B";"A"<"B";"B">"A";""="";"AB">"A";"X"<>"XY"\n',
    '10 A$="ABC":B$=LEFT$(A$,2)+RIGHT$(A$,2)+MID$(A$,2,1)\n'
    '20 PRINT B$;CHR$(65);ASC(A$);VAL("123.5");STR$(12);LEN(A$)\nRUN\n',
    '10 DIM A$(5),B%(3,2),C(1):B%(3,2)=-1000:C(1)=3.25\n'
    '20 FOR I=0 TO 5:A$(I)="ITEM"+STR$(I):NEXT:X$=A$(3)+"!"\n'
    '30 PRINT FRE(0);A$(0);A$(3);X$;C(1);B%(3,2)\nRUN\n',
    '10 DATA 3,"XY",-5:READ A,B$,C%:RESTORE:READ D\n'
    '20 ON A-1 GOSUB 40,50:PRINT D;C%:END\n40 STOP\n50 PRINT B$:RETURN\nRUN\n',
    '10 DEF FNF(X)=X*X+1:X=77:PRINT FNF(4);X\nRUN\n',
    '10 TI$="123456":PRINT TI$;ST;TI(2);ST(2);TI$(1)\nRUN\n',
    '10 FOR I=1 TO 5:PRINT I;:NEXT\n20 PRINT "END"\n15 PRINT "TEST"\n'
    '10 PRINT "REPLACE"\n15\nLIST\nRUN\n',
    '10 OPEN 1,3:PRINT#1,"SCREEN":CLOSE 1:PRINT "OK"\nRUN\n',
    # Llamato's clprg.bas and clraw.bas call PLSV before KERNAL LOAD.
    '10 F$="TEST":D=8:SYS57812 F$,D,0\n'
    '20 PRINT PEEK(183);PEEK(186);PEEK(185)\nRUN\n',
    # CLOSE moves the last file into the vacated slot, including when
    # both slots are the same. The remaining channels must still work.
    '10 OPEN1,0:OPEN2,3:OPEN3,3:OPEN4,3:CLOSE2:PRINT#4,"STILL OPEN"\n'
    '20 CLOSE4:CLOSE1:CLOSE3:PRINT PEEK(152)\nRUN\n',
    'LOAD"",8\nSAVE"",8\nLOAD"DEV",3\nSAVE"TEST",0\n',
    'OPEN\nOPEN 1,\nOPEN 1,3,\nOPEN 1,3,2,\nCLOSE\n',
    'OPEN 1,3,:PRINT 42\nSAVE"ABC",\nVERIFY"B",8,\n',
    # CHKOUT can clobber A. PRINT must still see the first separator or
    # formatting token, as well as the end-of-statement flag for PRINT#1.
    '10 OPEN 1,3:PRINT#1,TAB(9);"HERE":PRINT#1,SPC(5)"OK"\n'
    '20 PRINT#1,;"LEFT":PRINT#1,,"RIGHT":PRINT#1:CLOSE 1\nRUN\n',
    '10 OPEN 1,3:CMD 1,TAB(12);"TEST":PRINT#1:CLOSE 1\nRUN\n',
    '10 PRINT#1,TAB(4);"UNOPENED"\nRUN\n',
    '10 PRINT 1/0\nRUN\n',
    '10 PRINT 1E40\nRUN\n',
    '10 PRINT (-2)^.5\nRUN\n',
    '10 A$=4\nRUN\n',
    '10 PRINT CHR$(147);TAB(4);"HI";SPC(3);"ABC"\n'
    '20 FOR I=1 TO 32:PRINT I;" HELLO":NEXT\nRUN\n',
    # Both Brotquest loaders call SCROL by its KERNAL 901227-03 address.
    '10 PRINT CHR$(147);"ONE":PRINT "TWO":SYS59626:PRINT "DONE"\nRUN\n',
    # Scrolling a two-row line with the cursor at HOME wraps TBLX to $FF.
    # Cursor up then looks up the row offset beyond the end of LDTB2.
    *('10 PRINT CHR$(147);:FOR I=1 TO 41:PRINT "A";:NEXT:PRINT CHR$(19);\n'
      '15 SYS59626:X=PEEK(214)\n'
      f'20 PRINT CHR$({key});:A=PEEK(214):B=PEEK(209):C=PEEK(211)\n'
      '30 PRINT CHR$(147);X;A;B;C\nRUN\n' for key in (145, 17)),
    '10 A=7:B=9:PRINT A>B;A<B;A=B;A<>B;A<=B;A>=B;A=B-2;A=7 AND B=9\n'
    '20 IF A<>B THEN PRINT "DIFFERENT"\nRUN\n',
    'PRINT 4=4;4<>4;4>0;4<0;"ABC"<"ABD";"AB">="ABC";"">""\n',
    '10 FOR I=8 TO -2 STEP -2:FOR J=1 TO 3:PRINT I+J;:NEXT J,I\nRUN 10\n',
    # FOR stacks a five-byte limit and a six-byte signed step.
    '10 FOR I=-1.25 TO 1.25 STEP .25:PRINT I;:NEXT\n'
    '20 FOR J=2.5 TO -2.5 STEP -1.25:PRINT J;:NEXT\nRUN\n',
    '10 FOR I=1 TO 2 STEP 0:PRINT I;:IF X=1 THEN END\n20 X=1:NEXT\nRUN\n',
    '10 FOR I=5 TO 1 STEP -2:FOR J=1 TO 3:GOSUB 100:NEXT I:END\n'
    '100 FOR K=0 TO 1 STEP .5:PRINT I;J;K:NEXT:RETURN\nRUN\n',
    # LINPRT prints the unsigned integer in A:X. Exercise the entry
    # directly, independent of LIST and BASIC's error message path.
    'POKE780,128:POKE781,1:SYS48589\nPOKE780,255:POKE781,255:SYS48589\n',
    '10 S=5:STOP\n20 PRINT "FINISH";S:END\nRUN\nCONT\n',
    '10 GOSUB 100:PRINT "DONE":END\n100 STOP\n110 PRINT "CONT":RETURN\nRUN\nCONT\n',
    '10 PRINT "X":REM ABC:PRINT 2\n63999 PRINT "HELLO"\nLIST\nRUN\n64000 PRINT 1\n',
    '65535 PRINT 1\n65536 PRINT 2\n99999 PRINT 3\nLIST\n',
    '10 INPUT "PROMPT";A$,N:PRINT A$,N\nRUN\nXYZ,42\n',
    # A bad field must take the caller's normal error path. INPUT repeats
    # the whole prompt; READ reports the DATA line, not the READ line.
    '10 INPUT A,B:PRINT A;B\nRUN\n1,[G]\n2,3\n',
    '10 INPUT A:PRINT A\nRUN\n[]\n-[FF\n+[G]\n[10000]\n$FF\n42\n',
    '10 DATA 1,[G]\n20 READ A,B\nRUN\n',
    '10 DATA [10000]\n20 X=123:READ X\nRUN\nPRINT X\n',
    '10 A%=123:INPUT A%:PRINT A%\nRUN\n[   \n\nPRINT A%\n',
    # Inject a PETSCII $96 immediately after [ in the DATA field.
    '10 DATA [F]\n20 READ X:PRINT X\nPOKE2056,150\nRUN\n',
    '10 PRINT 1E-36;INT(-1E-37);INT(-1E-38);INT(1E-35);1.23456789E38\nRUN\n',
    'PRINT 2^(-127.5)+3;EXP(-88.5)+4;2^(-127);2^(-128);EXP(-89)\n',
    'PRINT 3=-(-3);A(1)=0;2^3^2;(2^3)^2;2^(3^2);0^0\n',
    '10 PRINT (-2)^3;(-2)^1;(-2)^4;(-2)^(-3)\nRUN\n',
    '10 PRINT "X"\n20 PRINT "Y"\n30 PRINT "Z"\nLIST 10-20\nLIST -20\nLIST 20-\n',
    # LIST at $A69C expects the CHRGOT flags for end of input.
    '10 PRINT "TEST"\nPOKE780,0:POKE783,35:SYS42652\n',
    # Temporarily install INC $C100 / RTS at IGONE, JSR $A7E1, then
    # restore $A7E4. The hook must have run exactly once.
    '10 FOR I=0 TO 27:READ A:POKE49152+I,A:NEXT\n'
    '20 DATA 169,24,141,8,3,169,192,141,9,3,32,225,167\n'
    '30 DATA 169,228,141,8,3,169,167,141,9,3,96,238,0,193,96\n'
    '40 POKE49408,0:SYS49152\n50 PRINT PEEK(49408)\nRUN\n',
    # RESTORE at $A81D and RUN at $A871.
    '10 DATA 42,44:READ A:SYS43037:READ B:PRINT A;B\nRUN\n',
    '10 PRINT "RESTART":END\n'
    'POKE49152,104:POKE49153,104:POKE49154,32:POKE49155,121:POKE49156,0\n'
    'POKE49157,76:POKE49158,113:POKE49159,168:SYS49152\n',
    statement(0xa883, '30 SYS49152,100:PRINT "BACK":END\n100 PRINT "GOSUB":RETURN\n', True),
    statement(0xa8a0, '30 SYS49152,100\n40 PRINT "FAILED":END\n100 PRINT "GOTO":END\n', True),
    statement(0xa8d2, '30 GOSUB 100:PRINT "BACK":END\n100 PRINT "RETURN":SYS49152\n'),
    '10 A%=-32768:B%=32767:PRINT A%;B%;NOT B%;A% OR 3;B% AND 255\nRUN\n',
    '10 PRINT 32768;65535;65536;99999999.9;999999999;1E9;1E-3;1E-2\nRUN\n',
    '10 DATA 6399,6400,63999,64000,65535,65536,-65537,0000049152\n'
    '20 FOR I=1 TO 8:READ X:PRINT X;:NEXT\nRUN\n',
    '10 INPUT X,Y,Z:PRINT X;Y;Z;VAL("-0064000.75E-2")\nRUN\n-63999,+64000,65536\n',
    '10 POKE 49152,255:POKE 49153,PEEK(49152)-254:PRINT PEEK(49152);PEEK(49153)\nRUN\n',
    '10 PRINT 6 3 9 9 9;6 4 0 0 0;64000.5;65536E-2;9999999999;1.25E12\nRUN\n',
    '10 PRINT 0>0;0<0;0=0;-1<0;0>-1;2>1;1<>2;1<=2;-5>=-6\n'
    '20 PRINT ""="";""<"Z";"A"<"AA";"ZZ">"Z";"A"="AB";"A">="B"\nRUN\n',
    '10 PRINT 1.70141183E38;1.70141184E38\nRUN\n',
    'PRINT 999999999.25;999999999.5;999999999.75;-999999999.5\n',
    # VAL restores the byte after the string and stores an ordinary zero
    # even if some hex digits had already been accumulated.
    '10 A=VAL("[1FFFF]"):B=VAL("-[ABCDEF]"):C=VAL("[G]"):PRINT A;B;C\nRUN\nLIST\n',
    '10 DIM A$(1,2,3),B%(3,2,1):B%(3,2,1)=2\n'
    '20 A$(1,B%(3,2,1),3)="A"+"BC":B$=A$(1,2,3):A$(1,2,3)="XX"\n'
    '30 PRINT MID$(B$,LEN(A$(1,2,3)),LEN(RIGHT$(B$,1)));B$;FRE(0)\nRUN\n',
    '10 A$="ABC":B$=RIGHT$(A$,2)+LEFT$(A$,2):C$=A$+MID$(B$,2)\n'
    '20 D$=LEFT$(C$,3)+B$:PRINT FRE(0);A$;B$;C$;D$\nRUN\n',
    '10 A=32767:B=-32768:PRINT A OR B;A AND B;(-3 OR 4) AND -2\nRUN\n',
    '10 POKE49152,2:WAIT49152,2:WAIT49152,1,1:PRINT PEEK(49152)\nRUN\n',
    # USR returns the FAC unmodified. Call it with a nested argument.
    '10 POKE49152,96:POKE785,0:POKE786,192:PRINT USR(ABS(-12.5))\nRUN\n',
    # STA/STX/STY $C100..$C102 / RTS: capture the registers at the
    # machine-code entry, before the return to BASIC changes them.
    '10 DATA 141,0,193,142,1,193,140,2,193,96\n'
    '20 FOR I=0 TO 9:READ A:POKE49152+I,A:NEXT\n'
    '30 POKE785,0:POKE786,192\n'
    + ''.join(f'{i*10} X=USR({n}):PRINT X;PEEK(49408);PEEK(49409);PEEK(49410)\n'
              for i, n in enumerate(('0', '1', '255', '256', '63999', '64000', '65535',
                                     '65536', '-100', '12.25', '1E-2'), 4)) + 'RUN\n',
    # PHP/PLA saves the incoming SYS status; return changed registers and carry.
    '10 DATA 8,104,141,3,193,169,85,162,100,160,50,56,96\n'
    '20 FOR I=0 TO 12:READ A:POKE49152+I,A:NEXT\n30 POKE783,35:SYS49152\n'
    '40 PRINT PEEK(780);PEEK(781);PEEK(782);PEEK(783);PEEK(49411)\nRUN\n',
    # Force garbage collection while copying substrings across pages.
    '10 S$="0123456789":FOR I=1 TO 4:S$=S$+S$:NEXT\n'
    '20 FOR I=0 TO 500:A$=LEFT$(S$,I AND 127):B$=MID$(S$,100,80)\n'
    '30 C$=RIGHT$(S$,I AND 255):NEXT:PRINT LEN(A$);LEN(B$);LEN(C$);FRE(0)\nRUN\n',
    '10 DIM A$(3):X$="1234567890":S$=X$+X$\n'
    '20 FOR I=0 TO 600:A$(I AND 3)=STR$(I)+S$+S$+S$+S$:NEXT\n'
    '30 PRINT FRE(0);LEN(A$(0));A$(2);S$\nRUN\n',
    '10 DIM X$(4),Y%(5),Z(60):Z(60)=1.25:X$(2)="A"+"B":Y%(4)=-1\n'
    '20 A=1:B=2:C=3:D=4:PRINT FRE(0);X$(2);Z(60);Y%(4)\nRUN\n',
    # The array end has the same low byte as the first descriptor.
    '10 DIM A$(255),B$(1):A$(0)="A"+"B":A$(255)=STR$(42):B$(1)=A$(0)+"C"\n'
    '20 PRINT FRE(0);A$(0);A$(255);B$(1)\nRUN\n',
    # Allocating B, C and D shifts 255, 256, 257 or 512 bytes, including
    # the array header. Check both ends of each overlapping copy.
    '10 DIM A%(123):A%(0)=127:A%(123)=-456\n20 B=1:C=2:D=3:PRINT A%(0);A%(123);B;C;D\nRUN\n',
    '10 DIM A$(82):A$(0)="LEFT":A$(82)="RIGHT"\n20 B=1:C=2:D=3:PRINT A$(0);A$(82);B;C;D\nRUN\n',
    '10 DIM A(49):A(0)=127:A(49)=-456\n20 B=1:C=2:D=3:PRINT A(0);A(49);B;C;D\nRUN\n',
    '10 DIM A(100):A(0)=127:A(100)=-456\n20 B=1:C=2:D=3:PRINT A(0);A(100);B;C;D\nRUN\n',
    '10 DIM X(20000)\nRUN\n',
    '10 A(11)=0\nRUN\n',
    '10 OPEN 1,0:PRINT#1,"BAD":CLOSE1\nRUN\n',
    '10 OPEN 2,2,0,CHR$(6)+CHR$(0)\n'
    '20 PRINT PEEK(56):GET#2,A$:PRINT#2,"ABC";:CLOSE2:PRINT ST,PEEK(56)\nRUN\n',
    '10 PRINT CHR$(147);:FOR I=0 TO 255:PRINT CHR$(I);:NEXT\n'
    '20 PRINT CHR$(13);"END"\nRUN\n',
    '10 PRINT CHR$(147);:FOR I=1 TO 26:PRINT CHR$(28);"LINE";I;:NEXT\n'
    '20 PRINT CHR$(145);CHR$(157);CHR$(148);"X";CHR$(20);CHR$(17);"Y"\nRUN\n',
    '10 TI$="235959":PRINT TI$;ST;TI(1)\nRUN\n',
    '10 OPEN 1,3:CMD 1,"XYZ":PRINT "TEST":PRINT#1:CLOSE 1:PRINT ST\nRUN\n',
    '10 PRINT "!":REM !LABEL:\n20 DATA !HELLO\n30 READ A$:PRINT A$\nLIST\nRUN\n',
    'SYS 65517:PRINT PEEK(781),PEEK(782)\nSYS 65523:PRINT PEEK(781),PEEK(782)\n',
    # Hook IMAIN with INC $C100 / JMP $A483. Count returns from END,
    # direct mode, an error and an empty line using the same bytes on both ROMs.
    '10 FOR I=0 TO 5:READ B:POKE49152+I,B:NEXT\n'
    '20 DATA 238,0,193,76,131,164\n30 POKE49408,0:POKE770,0:POKE771,192:END\n'
    'RUN\n?PEEK(49408)\n?1/0\n?PEEK(49408)\n\n?PEEK(49408)\n',
    # Break the link to line 20 and rebuild it at the stock entry LNKPRG.
    '10 PRINT "X"\n20 PRINT "Y"\nPOKE2049,1:POKE2050,1:SYS42291\n'
    '?PEEK(2049);PEEK(2050);PEEK(781);PEEK(782)\nLIST\nRUN\n',
    # Clear, set cursor from RAM, home and query the screen dimensions.
    '10 SYS58692:POKE211,8:POKE214,7:SYS58732:PRINT "E56C"\n'
    '20 SYS58726:PRINT "HOME"\n30 SYS58629:PRINT PEEK(781),PEEK(782)\nRUN\n',
    # Call PRT, PANIC and DSPP at the original 901227-03 addresses.
    '10 POKE780,65:SYS59158:PRINT 42\nRUN\n',
    'POKE53280,2:POKE53281,4:POKE781,12:SYS58784:PRINT PEEK(53280)AND15\n',
    '10 PRINT CHR$(147);:POKE780,1:POKE781,5:SYS59923\n'
    '20 PRINT PEEK(1024)\nRUN\n',
    # SYS 59903 clears row X (including its colour RAM), as in Lander64.
    '10 PRINT CHR$(147);:FOR I=1503 TO 1544:POKE I,42:NEXT\n'
    '20 POKE646,1:POKE781,12:SYS59903\n'
    '30 PRINT PEEK(1503);PEEK(1504);PEEK(1543);PEEK(1544)\nRUN\n',
    '10 A=1\n' + ''.join(f'{i} REM {"A"*45}\n' for i in range(20, 32))
    + '35 PRINT A\n10 A=7\n21\n29\nLIST\nRUN\n',
]


def check():
    extension = "native"
    for i, program in enumerate(cases):
        orig, screen = run(program, extension=False)
        test, actual = run(program, extension=extension)
        assert orig[1024:2024] == test[1024:2024], (i, program, screen, actual)
        # Only the low nibble of each colour RAM cell is stored.
        assert all((a ^ b) & 15 == 0 for a, b in zip(orig[0xd800:0xdbe8], test[0xd800:0xdbe8])), program
        end = int.from_bytes(orig[0x31:0x33], "little")
        assert orig[0x2b:0x35] == test[0x2b:0x35], (program, orig[43:53], test[43:53])
        assert orig[0x801:end] == test[0x801:end], (program, orig[0x801:end], test[0x801:end])
        heap = int.from_bytes(orig[0x33:0x35], "little")
        top = int.from_bytes(orig[0x37:0x39], "little")
        assert orig[heap:top] == test[heap:top], (program, hex(heap), hex(top))
    print(f"{extension}: {len(cases)} BASIC comparisons OK")
    for first in range(1, 31, 3):
        program = "".join(f"POKE781,{i}:SYS42039\n" for i in range(first, first+3))
        stock = run(program, extension=False)[1]
        actual = run(program, extension=extension)[1]
        assert stock == actual, (first, stock, actual)
    print(f"{extension}: all 30 errors OK")


if __name__ == "__main__":
    check()
