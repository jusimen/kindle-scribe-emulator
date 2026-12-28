ARM_CC := arm-none-eabi-gcc
ARM_FLAGS := -mcpu=cortex-a7 -marm -mfloat-abi=soft -ffreestanding -fno-builtin \
             -nostdlib -O2 -g -Wall -Wextra -Werror
SOURCES := $(wildcard firmware/*.c firmware/*.S)
BOARD := firmware/boot.S firmware/board.c firmware/board.h firmware/device.h firmware/link.ld
PYTHON := python3
PORT ?= 8765
APP ?= scribe

.PHONY: run firmware test test-starter store package stock-verify stock-boot stock-userspace
run: firmware
	$(PYTHON) server.py --port $(PORT) --firmware "build/$(APP).elf"

firmware: build/$(APP).elf

# A standalone guest needs only the virtual board and one C entry point.
build/%.elf: examples/%.c $(BOARD) | build
	$(ARM_CC) $(ARM_FLAGS) -Ifirmware -T firmware/link.ld $(filter %.c %.S,$^) -lgcc -o $@

build/scribe.elf: $(SOURCES) $(wildcard firmware/*.h) firmware/link.ld font/atlas.h build/font.bin build/art.bin
	$(ARM_CC) $(ARM_FLAGS) -T firmware/link.ld $(SOURCES) -lgcc -o $@

build/font.bin: font/atlas.c font/atlas.h | build
	clang -O2 -Wall -Wextra -framework CoreText -framework CoreGraphics -framework CoreFoundation $< -o build/atlas
	build/atlas $@

build/art.bin: art.c | build
	clang -O2 -Wall -Wextra -Werror $< -o build/art
	build/art $@

build:
	mkdir -p $@

store:
	$(PYTHON) store/build.py

test-starter: build/starter.elf
	$(PYTHON) -m unittest -v test_machine.StarterTests

test: build/scribe.elf build/starter.elf
	$(PYTHON) -m unittest -v test_machine store.test_preview stock.test_viewer stock.test_guest stock.test_notebooks

package: | build
	@test -e .git || { echo "Run make package from the root of your Git checkout."; exit 1; }
	git archive --format=zip --prefix=scribe-emulator/ -o build/scribe-emulator.zip HEAD

# These targets never load the sample ELF or write to the connected Kindle.
stock-verify:
	$(PYTHON) -m stock.baseline

stock-boot:
	$(PYTHON) -m stock.boot

stock-userspace: stock-verify
	sh stock/run-probe.sh

.PHONY: stock-build stock-home stock-library stock-check stock-timings stock-viewer-test stock-windows-test
stock-build: stock-verify
	sh stock/kernel/build.sh
	sh stock/runtime/build.sh

stock-home:
	$(PYTHON) -m stock.home --profile

stock-library:
	$(PYTHON) -m stock.home

stock-check:
	$(PYTHON) -m stock.check_home

stock-timings:
	$(PYTHON) -m stock.check_home --timings

stock-viewer-test:
	node --test stock/test_viewer.cjs

stock-windows-test:
	sh stock/runtime/test-windows.sh
