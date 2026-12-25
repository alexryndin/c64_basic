ROM := $(abspath .deps/c64rom)
BIN := $(abspath .deps/cc65/bin)
CA := $(BIN)/ca65
LD := $(BIN)/ld65
VICE := /usr/share/vice/C64

.PHONY: all bootstrap original prototype size test run compact cartridge demo
.DELETE_ON_ERROR:
all: original prototype cartridge size

bootstrap:
	bash tools/bootstrap.sh

build:
	mkdir -p $@

build/basic.o: $(wildcard $(ROM)/basic/*.s) | build
	$(CA) -g $(ROM)/basic/basic.s -o $@

build/kernal.o: $(wildcard $(ROM)/kernal/*.s) | build
	$(CA) -g $(ROM)/kernal/kernal.s -o $@

build/basic.bin build/kernal.bin build/rom.lbl build/rom.map &: build/basic.o build/kernal.o $(ROM)/rom.cfg
	cd build && $(LD) -C $(ROM)/rom.cfg -o rom.bin basic.o kernal.o -Ln rom.lbl -m rom.map
	python3 $(ROM)/checksum.py --old build/basic.bin 0xa0 0x1f52
	python3 $(ROM)/checksum.py --new build/kernal.bin 0xe0 0x4ac

original: build/basic.bin build/kernal.bin
	cmp build/basic.bin $(VICE)/basic-901226-01.bin
	cmp build/kernal.bin $(VICE)/kernal-901227-03.bin

build/rom.inc: build/rom.lbl tools/symbols.py
	python3 tools/symbols.py > $@.tmp
	mv $@.tmp $@

build/opcodes.inc: tools/opcodes.py | build
	python3 $< > $@.tmp
	mv $@.tmp $@

build/inline.bin: src/inline.s build/opcodes.inc build/rom.inc
	$(CA) -I build -l build/inline.lst $< -o build/inline.o
	$(LD) -t none -S 0x9b00 -o $@ build/inline.o -Ln build/inline.lbl

build/easyflash.bin: src/inline.s src/cartridge.inc src/easyflash.cfg build/opcodes.inc build/rom.inc
	$(CA) -D CART=1 -I build -g $< -o build/easyflash.o
	$(LD) -C src/easyflash.cfg -o $@ build/easyflash.o -Ln build/easyflash.lbl -m build/easyflash.map

build/inline.crt: build/easyflash.bin Makefile
	cartconv -q -p -t easy -s 1 -i $< -o $@ -n "INLINE 6510"
	cartconv -c $@

cartridge: build/inline.crt

demo: original cartridge
	python3 tests/vice.py --demo

prototype: build/inline.bin

size: build/rom.map build/inline.bin build/basic.bin build/easyflash.bin
	grep -E '^(LOBASIC|HIBASIC) ' build/rom.map
	grep -E '^(CODE|GATE|BOOT|VECTORS) ' build/easyflash.map
	python3 tools/size.py

compact: original build/compact.bin

build/compact.bin: build/basic.bin src/messages.s tools/messages.py tools/compact.py
	python3 tools/messages.py
	$(CA) --bin-include-dir build src/messages.s -o build/messages.o
	$(LD) -t none -S 0xa19e -o build/messages.patch build/messages.o
	python3 tools/compact.py
	python3 $(ROM)/checksum.py --new $@ 0xa0 0x1f52

test: all compact
	python3 tests/vice.py

run: all
	python3 tests/vice.py --interactive
