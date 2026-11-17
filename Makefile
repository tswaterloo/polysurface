PYTHON ?= python3
BUILD_DIR := build

.PHONY: all build test bench serve fetch-live clean

build:
	cmake -S . -B $(BUILD_DIR) -DCMAKE_BUILD_TYPE=Release
	cmake --build $(BUILD_DIR) -j

test: build
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

bench: build
	./$(BUILD_DIR)/polysurface_bench

all: build test
	PYTHONPATH=src $(PYTHON) -m polysurface.run_pipeline

serve:
	$(PYTHON) -m http.server 8766 --directory docs

fetch-live:
	PYTHONPATH=src $(PYTHON) -m polysurface.data_connector --fetch-live

clean:
	rm -rf $(BUILD_DIR)
