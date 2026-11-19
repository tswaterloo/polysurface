PYTHON ?= python3
BUILD_DIR := build

.PHONY: study all build test bench serve fetch-live record-live clean

build:
	cmake -S . -B $(BUILD_DIR) -DCMAKE_BUILD_TYPE=Release
	cmake --build $(BUILD_DIR) -j

study:
	PYTHONPATH=src $(PYTHON) -m polysurface.quote_audit

test: build
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

bench: build
	./$(BUILD_DIR)/polysurface_bench

all: build test
	PYTHONPATH=src $(PYTHON) -m polysurface.run_pipeline

serve:
	$(PYTHON) -m http.server 8766 --directory docs

fetch-live:
	PYTHONPATH=src $(PYTHON) -m polysurface.live_market_study --fetch-only --analyze

record-live:
	PYTHONPATH=src $(PYTHON) -m polysurface.live_market_study --record --interval $${INTERVAL:-300}

clean:
	rm -rf $(BUILD_DIR)
