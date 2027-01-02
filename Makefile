ROM := $(abspath .deps/c64rom)
BIN := $(abspath .deps/cc65/bin)
CA := $(BIN)/ca65
LD := $(BIN)/ld65
VICE := /usr/share/vice/C64

.PHONY: all bootstrap original prototype size test test-quick run compact cartridge demo native test-native run-native
.PHONY: benchmark bench-baseline test-games test-pirates test-listings test-replay
.PHONY: test-differential test-colour test-ntsc test-stress test-asm-stability
.DELETE_ON_ERROR:
all: native prototype cartridge size

# Share one ROM build and serialize the suites even under make -j. The
# games share downloads and the listings runner starts its own VICE pool.
.NOTPARALLEL: test
test: test-quick demo test-ntsc test-differential test-asm-stability benchmark test-games test-replay test-colour test-listings test-pirates test-stress
	@echo "All scheduled suites finished. See the benchmark's slowest workloads, listing counts and Pirates! status above."

# Minutes: every build in VICE plus direct comparisons with the stock ROMs.
test-quick: all compact test-native
	python3 -u tests/vice.py
	python3 -u tests/constants.py cart ram
	python3 -u tests/exports.py cart ram

build/py65/py65-1.2.0.dist-info/METADATA: | build
	python3 -m pip install --target build/py65 --upgrade py65==1.2.0

test-differential: native build/py65/py65-1.2.0.dist-info/METADATA
	PYTHONPATH=build/py65 python3 -u tests/differential.py

test-asm-stability: native cartridge prototype build/py65/py65-1.2.0.dist-info/METADATA
	PYTHONPATH=build/py65 python3 -u tests/asm_stability.py
	python3 -u tests/asm_recovery.py

test-stress: native cartridge prototype build/py65/py65-1.2.0.dist-info/METADATA
	PYTHONPATH=build/py65 python3 -u tests/stress_math.py
	python3 -u tests/generated.py --count 128 --jobs 8
	python3 -u tests/generated_asm.py --count 32 --jobs 8

test-colour: native
	python3 -u tests/corpus/known-skyscrape-colour.py --check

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

native: original build/opcodes.inc build/messages.bin
	python3 tools/native.py

run-native: native
	python3 tests/vice.py --native --interactive

benchmark: native
	python3 -u tests/benchmark.py

# Accept the current timings as the reference for later runs of `make benchmark`.
bench-baseline: native
	python3 -u tests/benchmark.py --record

test-games: native
	python3 -u tests/games.py

# Needs the two disk images of the original game in .deps/games/pirates-esi/.
test-pirates: native
	python3 -u tests/pirates.py

# Downloads two archives of type-in listings from books and magazines.
test-listings: native
	python3 tests/check_listings.py
	python3 -u tests/listings.py

# Replays the community scenarios in tests/corpus/ (downloads their sources).
test-replay: native
	python3 tests/check_monitor.py
	python3 -u tests/replay.py

test-native: native
	python3 -u tests/vice.py --native
	python3 -u tests/constants.py native
	python3 -u tests/exports.py native
	python3 -u tests/compat.py
	python3 -u tests/peripherals.py

test-ntsc: native
	C64_TEST_VIDEO=ntsc python3 -u tests/compat.py
	C64_TEST_VIDEO=ntsc python3 -u tests/peripherals.py
	C64_TEST_VIDEO=ntsc python3 -u tests/exports.py native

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

demo: native cartridge
	python3 tests/vice.py --demo

prototype: build/inline.bin

size: build/rom.map build/inline.bin build/basic.bin build/easyflash.bin
	grep -E '^(LOBASIC|HIBASIC) ' build/rom.map
	grep -E '^(CODE|GATE|BOOT|VECTORS) ' build/easyflash.map
	python3 tools/size.py

compact: original build/compact.bin

build/messages.bin: tools/messages.py build/basic.bin
	python3 $<

build/compact.bin: build/basic.bin src/messages.s build/messages.bin tools/compact.py
	$(CA) --bin-include-dir build src/messages.s -o build/messages.o
	$(LD) -t none -S 0xa19e -o build/messages.patch build/messages.o
	python3 tools/compact.py
	python3 $(ROM)/checksum.py --new $@ 0xa0 0x1f52

run: original cartridge
	python3 tests/vice.py --interactive
