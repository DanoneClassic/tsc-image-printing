TEXT ?= Привет
VENV := .venv

# uv, если установлен (сам ставит Python и зависимости); иначе обычный venv + pip
ifneq ($(shell command -v uv 2>/dev/null),)
RUN := uv run $(empty)
ENV :=
else
RUN := $(VENV)/bin/
ENV := $(VENV)/bin/print-label
endif

.DEFAULT_GOAL := help
.PHONY: help gui run test dry check build release clean

help: ## показать команды
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

$(VENV)/bin/print-label:
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q -e . pytest

gui: $(ENV) ## запустить GUI (http://127.0.0.1:8765)
	$(RUN)print-label-gui

run: gui

test: $(ENV) ## прогнать тесты (без принтера и сети)
	$(RUN)pytest

dry: $(ENV) ## собрать метку из TEXT="..." без печати
	$(RUN)print-label --text "$(TEXT)" --dry-run --dpi 203

check: $(ENV) ## опросить принтер (модель, DPI)
	$(RUN)print-label --check

build: ## собрать исполняемые файлы в dist/ (нужен uv)
	uv run --group build python scripts/build_exe.py

release: ## выпустить релиз: make release VERSION=1.2.0
	@sh scripts/release.sh "$(VERSION)"

clean: ## удалить кэши, сборки и сгенерированные .prn / preview
	find . -name __pycache__ -not -path './.venv/*' -prune -exec rm -rf {} +
	rm -rf .pytest_cache build dist
	rm -f *.prn preview-*.png
