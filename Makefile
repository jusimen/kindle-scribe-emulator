PYTHON := python3

.PHONY: run test package stock-verify stock-boot stock-userspace
run: stock-home

test:
	$(PYTHON) -m unittest -v stock.test_viewer stock.test_guest stock.test_notebooks

package:
	@test -e .git || { echo "Run make package from the root of your Git checkout."; exit 1; }
	mkdir -p build
	git archive --format=zip --prefix=scribe-emulator/ -o build/scribe-emulator.zip HEAD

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
