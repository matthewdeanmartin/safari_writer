# LLMs: conserve tokens. Use the quiet default targets first.
# If something fails or you need more context, rerun the matching *-verbose target.
# Use the *-writer, *-dos, and *-all targets to scope work to one module or both.

WRITER_MODULE := safari_writer
CORE_MODULE := safari_core
SHELL_MODULE := safari_shell
# The Writer app as shipped: the writer module plus the shared core and the suite shell.
WRITER_APP := $(WRITER_MODULE) $(CORE_MODULE) $(SHELL_MODULE)
# Modules under active development (not frozen); `make mypy` / `make check` type-check these.
ACTIVE_MYPY = -p $(WRITER_MODULE) -p $(CORE_MODULE) -p $(SHELL_MODULE) -p $(BASE_MODULE) -p $(DOS_MODULE) -p $(FED_MODULE)
DOS_MODULE := safari_dos
CHAT_MODULE := safari_chat
BASE_MODULE := safari_base
FED_MODULE := safari_fed
ASM_MODULE := safari_asm
READER_MODULE := safari_reader
VIEW_MODULE := safari_view
REPL_MODULE := safari_repl
SLIDES_MODULE := safari_slides
BASIC_MODULE := safari_basic
ALL_MODULES := $(WRITER_APP) $(DOS_MODULE) $(CHAT_MODULE) $(FED_MODULE) $(ASM_MODULE) $(READER_MODULE) $(VIEW_MODULE) $(REPL_MODULE) $(SLIDES_MODULE) $(BASIC_MODULE)
MYPY_MODULES := $(WRITER_APP) $(DOS_MODULE) $(CHAT_MODULE) $(BASE_MODULE) $(FED_MODULE) $(ASM_MODULE) $(READER_MODULE) $(VIEW_MODULE) $(REPL_MODULE) $(SLIDES_MODULE) $(BASIC_MODULE)
PYTEST_COVERAGE_MODULES := $(WRITER_APP) $(DOS_MODULE) $(CHAT_MODULE) $(BASE_MODULE) $(FED_MODULE) $(ASM_MODULE) $(READER_MODULE) $(VIEW_MODULE) $(REPL_MODULE) $(SLIDES_MODULE) $(BASIC_MODULE)
FORMAT_TARGETS := $(ALL_MODULES) tests

PYLINT_RULES := --disable=all --enable=E,F,W0611,W0612
UV_SYNC_DEFAULT_FLAGS := --quiet --no-progress
UV_SYNC_VERBOSE_FLAGS := --verbose
# Computed on first use, then fixed, so `make` / `make help` stay instant.
PYTEST_RANDOM_SEED = $(eval PYTEST_RANDOM_SEED := $(shell uv run python -c "import secrets; print(secrets.randbits(32))"))$(PYTEST_RANDOM_SEED)
PYTEST_RANDOM_FLAGS = --randomly-seed=$(PYTEST_RANDOM_SEED)
PYTEST_PARALLEL_FLAGS := -n 8
PYTEST_DEFAULT_FLAGS = -q --disable-warnings $(PYTEST_PARALLEL_FLAGS) $(PYTEST_RANDOM_FLAGS)
PYTEST_VERBOSE_FLAGS = -v $(PYTEST_PARALLEL_FLAGS) $(PYTEST_RANDOM_FLAGS)
PYTEST_COVERAGE_REPORT_FLAGS := --cov-report=term-missing --cov-report=xml:coverage.xml
RUFF_CHECK_DEFAULT_FLAGS := --quiet --fix
RUFF_CHECK_VERBOSE_FLAGS := --verbose --fix
RUFF_FORMAT_DEFAULT_FLAGS := --quiet
RUFF_FORMAT_VERBOSE_FLAGS := --verbose
PYLINT_DEFAULT_FLAGS := $(PYLINT_RULES) --score=n --reports=n
PYLINT_VERBOSE_FLAGS := -v $(PYLINT_RULES)
MYPY_DEFAULT_FLAGS := --config-file pyproject.toml --no-pretty --hide-error-context --no-error-summary
MYPY_VERBOSE_FLAGS := -v
TOX_DEFAULT_FLAGS := -q
TOX_VERBOSE_FLAGS := -v

.DEFAULT_GOAL := help

##@ Start here

.PHONY: help
help: ## List the jobs (this screen)
	@echo "Usage: make <job>   (most jobs also have a -verbose variant, e.g. make test-verbose)"
	@awk 'BEGIN {FS = ":.*## "} /^##@ / {printf "\n%s\n", substr($$0, 5)} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-22s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

.PHONY: locale locale-verbose \
	install install-verbose \
	run run-verbose run-writer run-writer-verbose run-dos run-dos-verbose run-chat run-chat-verbose run-fed run-fed-verbose run-reader run-reader-verbose \
	dev dev-verbose dev-writer dev-writer-verbose dev-dos dev-dos-verbose dev-chat dev-chat-verbose dev-fed dev-fed-verbose dev-reader dev-reader-verbose \
	test test-verbose coverage coverage-verbose tox tox-verbose check check-verbose \
	lint lint-verbose lint-all lint-all-verbose lint-writer lint-writer-verbose lint-dos lint-dos-verbose lint-chat lint-chat-verbose lint-fed lint-fed-verbose lint-reader lint-reader-verbose \
	lint-ruff lint-ruff-verbose lint-ruff-all lint-ruff-all-verbose lint-ruff-writer lint-ruff-writer-verbose lint-ruff-dos lint-ruff-dos-verbose lint-ruff-chat lint-ruff-chat-verbose lint-ruff-fed lint-ruff-fed-verbose lint-ruff-reader lint-ruff-reader-verbose \
	pylint pylint-verbose pylint-all pylint-all-verbose pylint-writer pylint-writer-verbose pylint-dos pylint-dos-verbose pylint-chat pylint-chat-verbose pylint-fed pylint-fed-verbose pylint-reader pylint-reader-verbose \
	mypy mypy-verbose mypy-platforms mypy-all mypy-all-verbose mypy-writer mypy-writer-verbose mypy-dos mypy-dos-verbose mypy-chat mypy-chat-verbose mypy-base mypy-base-verbose mypy-fed mypy-fed-verbose mypy-asm mypy-asm-verbose mypy-repl mypy-repl-verbose mypy-reader mypy-reader-verbose mypy-slides mypy-slides-verbose mypy-view mypy-view-verbose mypy-basic mypy-basic-verbose \
	format format-verbose format-all format-all-verbose format-writer format-writer-verbose format-dos format-dos-verbose format-chat format-chat-verbose format-fed format-fed-verbose format-reader format-reader-verbose \
	publish publish-verbose

locale: ## Recompile translation catalogs (.po -> .mo)
	@uv run --no-sync python scripts/compile_mo.py

locale-verbose:
	@uv run --no-sync python scripts/compile_mo.py

install: ## Install / sync dependencies with uv
	@uv sync $(UV_SYNC_DEFAULT_FLAGS)

install-verbose:
	@uv sync $(UV_SYNC_VERBOSE_FLAGS)

##@ Run the apps

run: run-writer ## Run Safari Writer, the main app

run-verbose: run-writer-verbose

run-writer:
	@uv run safari-writer --quiet

run-writer-verbose:
	@uv run safari-writer --verbose

run-dos: ## Run Safari DOS (file manager) on its own
	@uv run --quiet safari-dos

run-dos-verbose:
	@uv run --verbose safari-dos

run-chat:
	@uv run --quiet safari-chat

run-chat-verbose:
	@uv run --verbose safari-chat

run-fed:
	@uv run --quiet safari-fed

run-fed-verbose:
	@uv run --verbose safari-fed

run-reader:
	@uv run --quiet safari-reader

run-reader-verbose:
	@uv run --verbose safari-reader

dev: dev-writer ## Run Safari Writer with Textual dev tools

dev-verbose: dev-writer-verbose

dev-writer:
	@uv run textual run safari_writer/main.py

dev-writer-verbose:
	@uv run textual run --dev safari_writer/main.py

dev-dos:
	@uv run textual run safari_dos/main.py

dev-dos-verbose:
	@uv run textual run --dev safari_dos/main.py

dev-chat:
	@uv run textual run safari_chat/main.py

dev-chat-verbose:
	@uv run textual run --dev safari_chat/main.py

dev-fed:
	@uv run textual run safari_fed/main.py

dev-fed-verbose:
	@uv run textual run --dev safari_fed/main.py

dev-reader:
	@uv run textual run safari_reader/main.py

dev-reader-verbose:
	@uv run textual run --dev safari_reader/main.py

##@ Test and check

test: ## Run unit tests (tests/)
	@echo pytest-randomly seed: $(PYTEST_RANDOM_SEED)
	@uv run pytest tests/ $(PYTEST_DEFAULT_FLAGS)

test-verbose:
	@echo pytest-randomly seed: $(PYTEST_RANDOM_SEED)
	@uv run pytest tests/ $(PYTEST_VERBOSE_FLAGS)

# safari_fed's Mastodon client driven against the local mastodon_mock server (no
# live instance, no API keys). Self-skips if mastodon_mock isn't installed. See test_integration/README_fed_mock.md.
test-fed-integration: ## Run Safari Fed against the local Mastodon mock
	@uv run pytest test_integration/test_fed_against_mock.py -v

coverage: ## Unit tests with coverage report
	@echo pytest-randomly seed: $(PYTEST_RANDOM_SEED)
	@uv run pytest tests/ $(PYTEST_DEFAULT_FLAGS) $(foreach module,$(PYTEST_COVERAGE_MODULES),--cov=$(module)) $(PYTEST_COVERAGE_REPORT_FLAGS)

coverage-verbose:
	@echo pytest-randomly seed: $(PYTEST_RANDOM_SEED)
	@uv run pytest tests/ $(PYTEST_VERBOSE_FLAGS) $(foreach module,$(PYTEST_COVERAGE_MODULES),--cov=$(module)) $(PYTEST_COVERAGE_REPORT_FLAGS)

tox: ## Run tests on every supported Python version
	@uv run tox $(TOX_DEFAULT_FLAGS)

tox-verbose:
	@uv run tox $(TOX_VERBOSE_FLAGS)

check: test lint mypy ## Everything that must pass before calling work done

# CI alias: what the build server runs. Mirrors `check` but named explicitly so
# workflows can target a stable name. No format-check here — formatting happens
# locally, not on paid build minutes.
check-ci: test lint mypy

check-verbose: test-verbose lint-verbose mypy-verbose

lint: lint-all ## ruff (with fixes) + pylint on all modules

lint-verbose: lint-all-verbose

lint-all: lint-ruff-all pylint-all

lint-all-verbose: lint-ruff-all-verbose pylint-all-verbose

lint-writer: lint-ruff-writer pylint-writer

lint-writer-verbose: lint-ruff-writer-verbose pylint-writer-verbose

lint-dos: lint-ruff-dos pylint-dos

lint-dos-verbose: lint-ruff-dos-verbose pylint-dos-verbose

lint-chat: lint-ruff-chat pylint-chat

lint-chat-verbose: lint-ruff-chat-verbose pylint-chat-verbose

lint-fed: lint-ruff-fed pylint-fed

lint-fed-verbose: lint-ruff-fed-verbose pylint-fed-verbose

lint-reader: lint-ruff-reader pylint-reader

lint-reader-verbose: lint-ruff-reader-verbose pylint-reader-verbose

lint-ruff: lint-ruff-all

lint-ruff-verbose: lint-ruff-all-verbose

lint-ruff-all:
	@uv run ruff check $(RUFF_CHECK_DEFAULT_FLAGS) $(ALL_MODULES)

lint-ruff-all-verbose:
	@uv run ruff check $(RUFF_CHECK_VERBOSE_FLAGS) $(ALL_MODULES)

lint-ruff-writer:
	@uv run ruff check $(RUFF_CHECK_DEFAULT_FLAGS) $(WRITER_APP)

lint-ruff-writer-verbose:
	@uv run ruff check $(RUFF_CHECK_VERBOSE_FLAGS) $(WRITER_APP)

lint-ruff-dos:
	@uv run ruff check $(RUFF_CHECK_DEFAULT_FLAGS) $(DOS_MODULE)

lint-ruff-dos-verbose:
	@uv run ruff check $(RUFF_CHECK_VERBOSE_FLAGS) $(DOS_MODULE)

lint-ruff-chat:
	@uv run ruff check $(RUFF_CHECK_DEFAULT_FLAGS) $(CHAT_MODULE)

lint-ruff-chat-verbose:
	@uv run ruff check $(RUFF_CHECK_VERBOSE_FLAGS) $(CHAT_MODULE)

lint-ruff-fed:
	@uv run ruff check $(RUFF_CHECK_DEFAULT_FLAGS) $(FED_MODULE)

lint-ruff-fed-verbose:
	@uv run ruff check $(RUFF_CHECK_VERBOSE_FLAGS) $(FED_MODULE)

lint-ruff-reader:
	@uv run ruff check $(RUFF_CHECK_DEFAULT_FLAGS) $(READER_MODULE)

lint-ruff-reader-verbose:
	@uv run ruff check $(RUFF_CHECK_VERBOSE_FLAGS) $(READER_MODULE)

pylint: pylint-all

pylint-verbose: pylint-all-verbose

pylint-all:
	@uv run pylint $(PYLINT_DEFAULT_FLAGS) $(ALL_MODULES)

pylint-all-verbose:
	@uv run pylint $(PYLINT_VERBOSE_FLAGS) $(ALL_MODULES)

pylint-writer:
	@uv run pylint $(PYLINT_DEFAULT_FLAGS) $(WRITER_APP)

pylint-writer-verbose:
	@uv run pylint $(PYLINT_VERBOSE_FLAGS) $(WRITER_APP)

pylint-dos:
	@uv run pylint $(PYLINT_DEFAULT_FLAGS) $(DOS_MODULE)

pylint-dos-verbose:
	@uv run pylint $(PYLINT_VERBOSE_FLAGS) $(DOS_MODULE)

pylint-chat:
	@uv run pylint $(PYLINT_DEFAULT_FLAGS) $(CHAT_MODULE)

pylint-chat-verbose:
	@uv run pylint $(PYLINT_VERBOSE_FLAGS) $(CHAT_MODULE)

pylint-fed:
	@uv run pylint $(PYLINT_DEFAULT_FLAGS) $(FED_MODULE)

pylint-fed-verbose:
	@uv run pylint $(PYLINT_VERBOSE_FLAGS) $(FED_MODULE)

pylint-reader:
	@uv run pylint $(PYLINT_DEFAULT_FLAGS) $(READER_MODULE)

pylint-reader-verbose:
	@uv run pylint $(PYLINT_VERBOSE_FLAGS) $(READER_MODULE)

mypy: mypy-writer ## Type-check active modules: writer, core, shell, base, dos, fed (mypy-all: every module)

mypy-verbose: mypy-writer-verbose

# CI type-checks on Linux and macOS too; mypy follows sys.platform checks, so
# Windows-only code (ctypes.windll) can pass here and fail there. This checks
# the active modules as each platform, from any machine.
MYPY_PLATFORMS := win32 linux darwin

mypy-platforms: ## Type-check active modules as Windows, Linux and macOS (what CI sees)
	@for platform in $(MYPY_PLATFORMS); do \
		echo "mypy --platform $$platform"; \
		uv run mypy $(MYPY_DEFAULT_FLAGS) --platform $$platform $(ACTIVE_MYPY) || exit 1; \
	done

mypy-all: mypy-writer mypy-dos mypy-chat mypy-base mypy-fed mypy-asm mypy-repl mypy-reader mypy-slides mypy-view mypy-basic

mypy-all-verbose: mypy-writer-verbose mypy-dos-verbose mypy-chat-verbose mypy-base-verbose mypy-fed-verbose mypy-asm-verbose mypy-repl-verbose mypy-reader-verbose mypy-slides-verbose mypy-view-verbose mypy-basic-verbose

mypy-writer:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(ACTIVE_MYPY)

mypy-writer-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) $(ACTIVE_MYPY)

mypy-dos:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(DOS_MODULE)

mypy-dos-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(DOS_MODULE)

mypy-chat:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(CHAT_MODULE)

mypy-chat-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(CHAT_MODULE)

mypy-base:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(BASE_MODULE)

mypy-base-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(BASE_MODULE)

mypy-fed:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(FED_MODULE)

mypy-fed-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(FED_MODULE)

mypy-asm:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(ASM_MODULE)

mypy-asm-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(ASM_MODULE)

mypy-repl:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(REPL_MODULE)

mypy-repl-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(REPL_MODULE)

mypy-reader:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(READER_MODULE)

mypy-reader-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(READER_MODULE)

mypy-slides:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(SLIDES_MODULE)

mypy-slides-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(SLIDES_MODULE)

mypy-view:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(VIEW_MODULE)

mypy-view-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(VIEW_MODULE)

mypy-basic:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) -p $(BASIC_MODULE)

mypy-basic-verbose:
	@uv run mypy $(MYPY_DEFAULT_FLAGS) $(MYPY_VERBOSE_FLAGS) -p $(BASIC_MODULE)

format: format-all ## Format code with ruff

format-verbose: format-all-verbose

format-all:
	@uv run ruff format $(RUFF_FORMAT_DEFAULT_FLAGS) $(FORMAT_TARGETS)

format-all-verbose:
	@uv run ruff format $(RUFF_FORMAT_VERBOSE_FLAGS) $(FORMAT_TARGETS)

format-writer:
	@uv run ruff format $(RUFF_FORMAT_DEFAULT_FLAGS) $(WRITER_APP)

format-writer-verbose:
	@uv run ruff format $(RUFF_FORMAT_VERBOSE_FLAGS) $(WRITER_APP)

format-dos:
	@uv run ruff format $(RUFF_FORMAT_DEFAULT_FLAGS) $(DOS_MODULE)

format-dos-verbose:
	@uv run ruff format $(RUFF_FORMAT_VERBOSE_FLAGS) $(DOS_MODULE)

format-chat:
	@uv run ruff format $(RUFF_FORMAT_DEFAULT_FLAGS) $(CHAT_MODULE)

format-chat-verbose:
	@uv run ruff format $(RUFF_FORMAT_VERBOSE_FLAGS) $(CHAT_MODULE)

format-fed:
	@uv run ruff format $(RUFF_FORMAT_DEFAULT_FLAGS) $(FED_MODULE)

format-fed-verbose:
	@uv run ruff format $(RUFF_FORMAT_VERBOSE_FLAGS) $(FED_MODULE)

format-reader:
	@uv run ruff format $(RUFF_FORMAT_DEFAULT_FLAGS) $(READER_MODULE)

format-reader-verbose:
	@uv run ruff format $(RUFF_FORMAT_VERBOSE_FLAGS) $(READER_MODULE)

publish: test ## Run tests, then build the wheel and sdist
	@uv run python -c "from pathlib import Path; import shutil; shutil.rmtree(Path('dist'), ignore_errors=True)"
	@uv run hatch -q build

publish-verbose: test-verbose
	@uv run python -c "from pathlib import Path; import shutil; shutil.rmtree(Path('dist'), ignore_errors=True)"
	@uv run hatch -v build

# ── Dogfooding targets (independent, not wired into check) ───────────────────

.PHONY: version-check
version-check:
	@uv run jiggle_version check

.PHONY: dev-status
dev-status:
	@uv run troml-dev-status validate .

.PHONY: prerelease-check
prerelease-check: version-check dev-status
	@echo "Pre-release checks passed."

.PHONY: dont-be-lazy
dont-be-lazy:
	@uv run dont_be_lazy --root . --no-color summary
	@uv run dont_be_lazy --root . --no-color scan safari_writer --no-config-suppressions || true

.PHONY: pydoc-docs
pydoc-docs:
	@uv run pydoc_fork safari_writer -o ./pydoc/

##@ Maintenance

.PHONY: bench
bench: ## Time the editor per keystroke on 10,000-line files (ops/performance_check.md)
	@uv run --no-sync python scripts/bench_editor.py
