# Changelog and release

This repo uses `kaclm` (`keepachangelog-manager-fork`, console script `changelogmanager`) to manage `CHANGELOG.md`. Do not hand-edit the changelog when the CLI can do it.

## When to run

- **Every user-visible change:** add one `[Unreleased]` entry in the same commit.
- **Release:** only when the maintainer asks for one.

## Adding entries

```bash
uv run kaclm add -t fixed   -m "Typing a backslash before the cursor no longer crashes the editor."
uv run kaclm add -t added   -m "What is now possible."
uv run kaclm add -t changed -m "What behaves differently."
uv run kaclm validate
```

- `-t` is one of `added`, `changed`, `deprecated`, `removed`, `fixed`, `security`.
- The flags are required: `kaclm add fixed "..."` is a parse error.
- Write for a user reading release notes, not a description of the diff.
- Internal-only work (refactors, spec/ops edits, test-only changes) gets no entry unless users notice it.
- `uv run kaclm remove --list` shows unreleased entries; `edit` / `remove` fix mistakes.

## Releasing

CI owns releases:

- `.github/workflows/prepare_release.yml` (**Prepare Release**, started by hand) bumps the changelog and version on a branch, runs `make check` and a build, then opens a PR.
- `.github/workflows/create_draft_release.yml` drafts a GitHub release once that PR is merged.
- `.github/workflows/release.yml` runs when the draft is published. It builds from the tag, checks that the versions agree, and uploads to PyPI.

If a release fails, do not bump again. Fix it on `main`, run `kaclm release-rollback --tag TAG --retry --yes`, and publish the same version.

So the local job ends at "entries are in `[Unreleased]` and `make check` passes". Do **not** run `kaclm release` locally unless the maintainer explicitly asks; it would conflict with the CI bump.

If a local release is ever requested:

```bash
uv run kaclm release --dry-run
uv run kaclm release --yes
```

## Known traps

- **Never use `release --bump-versions`.** It searches too widely and has rewritten `__version__` in packages inside `.venv/` and `.tox/`, breaking the test tools. If a version string must change locally, use `--pyproject-only` or edit the project file directly.
- `--json` is a global flag and goes **before** the subcommand: `kaclm --json release-bump`.
- `docs/CHANGELOG.md` is a separate copy for mkdocs and has drifted from the root file. Refresh it during the docs batch; the root `CHANGELOG.md` is the source of truth.
- Never add `Co-authored-by` or other AI attribution lines to commits or PRs.
