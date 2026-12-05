# Upgrade Python

## Policy (decided 2026-12-05)

- Support **only the newest released Python** (currently 3.15). No older versions: this is a one-user project, and old versions only cost time.
- **Don't test pre-releases.** Move up once, after the new CPython final is out and its wheels have had time to appear (3.16: not before late 2027).
- Use **published wheels only**: no compiling dependencies from source. `uv sync --no-build` must succeed.

So an "upgrade" happens about once a year: the new version replaces the old one everywhere in one change.

## When to run

- A new CPython final release has been out long enough that the wheel audit (step 1) shows its wheels for the runtime dependencies.

## Step 1: wheel audit

```bash
uv run --no-sync python scripts/audit_wheels.py 3.15 3.16
```

It lists every locked package with native code and whether each platform has a wheel for each version (`exact`, `abi3`, `any-py`, or `-` = would build from source). Then, for every `-`:

```bash
uv tree --invert --package NAME --frozen   # who pulls it in
uv tree --no-dev --frozen                  # is it a runtime dependency at all?
```

What the audit showed on 2026-12-05 (3.15 final, 3.16 not yet released):

| Package | Needed by | 3.15 | 3.16 |
|---|---|---|---|
| **pillow** | **runtime** (Safari View, splash, slides) | wheels everywhere | none yet: the one runtime blocker to watch |
| pyenchant | runtime (proofreader) | Windows wheel bundles Enchant for any Python; Linux/macOS need the system Enchant library | same |
| markupsafe, msgpack | dev (`textual-dev`) | wheels | none yet |
| pydantic-core, orjson | dev (`mastodon_mock` for Fed integration tests) | wheels | none yet (Rust; building needs a Rust toolchain) |
| rpds-py | dev (`keepachangelog-manager-fork` via jsonschema) | wheels | none yet (Rust) |
| librt | dev (`mypy`) | wheels | none yet |
| cffi, cryptography | dev, **Linux only** (`secretstorage`, via hatch's keyring) | Linux wheels | cryptography abi3 ok; cffi none yet |
| pyyaml | was dev (`troml-dev-status`), which never imported it; dropped in troml-dev-status 0.8.0 | **no wheel** | none |
| hypothesis, ast-serialize | dev | abi3, fine for any version | fine |
| ruff, uv | dev | one binary per platform, any Python | fine |

Runtime is tiny on the native side: only Pillow (and the system Enchant library). Everything else with native code is a dev tool.

## Step 2: change the version everywhere

| File | What to change |
|---|---|
| `pyproject.toml` | `requires-python`, the `Programming Language :: Python :: 3.x` classifier, `[tool.mypy] python_version`, any `python_version` markers |
| `.python-version` | the supported version (uv uses it to create `.venv`) |
| `tox.ini` | `envlist` |
| `.github/workflows/*.yml` | `python-version` everywhere, including the `tox.yml` matrix |
| `README.md` | the Requirements section |
| `tests/test_packaging_metadata.py` | the asserted `requires-python` |
| `CHANGELOG.md` | via `kaclm` (see [changelog_and_release.md](changelog_and_release.md)) |

Find stragglers:

```bash
grep -rn "3\.1[0-9]" pyproject.toml tox.ini Makefile .github/workflows README.md .python-version
```

## Step 3: rebuild and check

```bash
uv lock
uv sync --no-build     # recreates .venv on the new Python; fails if anything would compile
make check
make test-fed-integration
```

- If `uv sync --no-build` fails on a **dev tool**, first check whether the tool really needs the package (`troml-dev-status` listed PyYAML but never imported it; dropping it fixed 3.15). Otherwise take the tool out of the dev group and run it with `uvx --python <older version>` from its Make target.
- If it fails on a **runtime** dependency, stop and ask the maintainer: options are waiting, pinning, or replacing the dependency.
- New Python versions bring new ruff rules (ruff reads `requires-python`). `make lint` applies safe fixes; unsafe ones need a look. On 3.15 the only one was `TypeAlias` → the `type` statement (`safari_writer/typed.py`).

## Known traps

- **A just-published release isn't visible to uv.** uv caches the package index, so `uv lock` reports "only X<=0.7.0 is available" right after you publish 0.8.0. Use `uv lock --refresh`. (On 2026-12-05 `--refresh-package troml-dev-status` was not enough; the full `--refresh` was.)
- **An old `.venv` keeps working on the old Python.** uv reuses the venv while it satisfies `requires-python`. That is how this repo ran on 3.13 for months. `.python-version` plus a tight `requires-python` prevents it.
- Optional extras can pull native packages with no wheels: `keepachangelog-manager-fork[all]` pulls `google-re2`, so use its `[stdlib]` extra.
- Don't record verification evidence in `README.md`; put it in the changelog or PR description.
- Never add AI attribution lines to commits.
