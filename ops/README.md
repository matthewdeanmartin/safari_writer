# ops/ — recurring procedures

Checklists for jobs that come around again: upgrading Python, cutting a release, auditing help text. Each file is written so a human can follow it by hand and an AI agent can follow it as an instruction set.

Rules for this folder:

- One procedure per file. Name it after the job (`upgrade_python.md`, not `notes3.md`).
- Start with **when to run it**, then **steps**, then **how to verify**, then **known traps**.
- If a procedure changes because the repo changed, fix the procedure in the same commit.
- Agent skills under `.claude/skills/` and `.github/skills/` are thin pointers to these files. The procedure text lives here so there is one copy to maintain.

| Procedure | When |
|---|---|
| [changelog_and_release.md](changelog_and_release.md) | Every user-visible change (changelog entry), and when a release is wanted |
| [upgrade_python.md](upgrade_python.md) | A new CPython version reaches beta/RC, or the oldest supported version reaches end of life |
| [release_readiness.md](release_readiness.md) | Before publishing a release |
| [performance_check.md](performance_check.md) | After editor changes, Textual upgrades, or reports of lag |
| [help_sync.md](help_sync.md) | After a feature, shortcut, screen or command changes |
| [shortcut_audit.md](shortcut_audit.md) | After adding or changing key bindings, and before release |
| [translations.md](translations.md) | After user-visible text changes: bring every catalog up to date (routine; suitable for a smaller model) |
| [i18n_audit.md](i18n_audit.md) | Before release: check how i18n is wired (architecture audit) |

Where other things live:

- `spec/` — roadmap, sprints, feature specs, learnings. Start at [spec/README.md](../spec/README.md).
- `docs/` — documentation for users, published with mkdocs. Updated in batches once code stabilizes.
- `AGENTS.md` — the short rules every agent session must follow.
