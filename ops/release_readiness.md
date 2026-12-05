# Release readiness

Run before publishing a release. Replaces the retired `spec/go_live_tasks.md`.

Only the **active** modules need the full pass (see the status table in [spec/README.md](../spec/README.md)). For frozen modules, check that they still start and their tests pass.

## Spec vs code

- [ ] For each active module, compare the code with its spec. Record drift in the spec's **As-built notes** section and gaps in its **Open items** section. Do not create `_v2` or `_TODO` files.

## Help, docs and strings

- [ ] [help_sync.md](help_sync.md) for each changed area: F1 help, menu text, `README.md`.
- [ ] [translations.md](translations.md): `scripts/i18n_report.py` exits 0 (every catalog complete), `make locale` was run.
- [ ] [i18n_audit.md](i18n_audit.md): i18n wiring still sound (new screens use the `_()` helper, help text translated).
- [ ] [shortcut_audit.md](shortcut_audit.md): no clashes with Textual or terminal keys (e.g. Ctrl+P, Ctrl+M, Ctrl+[).
- [ ] CLI options match the code for each module (`--help` output vs `spec/08_cli_interface.md`).
- [ ] `docs/` updated for anything users will notice.

## Runtime checks

- [ ] Run every bundled example `.bas`, `.asm` and `.prg` file.
- [ ] Launch each active app and do one real task by hand (type, save, reopen).

## Code quality

- [ ] No vacuous tests or tests without meaningful assertions in changed areas.
- [ ] Any new skipped tests, `# type: ignore` or lint ignores are justified in a comment.
- [ ] `make check` passes. Run the slow/integration tests too: `uv run pytest test_integration`. Live-network tests (e.g. Gutenberg) can fail for reasons outside the repo; note them instead of "fixing" them.

## Changelog

- [ ] `uv run kaclm validate` passes and `[Unreleased]` describes the release. Then follow the release section of [changelog_and_release.md](changelog_and_release.md).
