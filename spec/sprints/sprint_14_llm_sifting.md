# Sprint 14: LLM sifting (opt-in): rank and summarize what's new

**Epic:** 4, Reading, long form (`spec/ROADMAP.md`)
**Status:** Not started (**maintainer to confirm** provider and budget first)

## Goal

The maintainer: "Maybe with LLMs to sift the shit before me, I'd resume reading." Use a language model to rank new feed items (and optionally Mastodon posts) by how well they match the reader's stated interests, and give each a one-line summary, so a morning's reading starts with the five things worth the time.

## Principles

- **Opt-in and visible.** Off until configured. Every ranked list says it was ranked by a model and can be switched back to plain date order with one key. Nothing is hidden silently: low-ranked items go to a "Later" pile, not away.
- **Your interests, in your words.** A plain text file (e.g. `~/.safari/interests.txt`: "long essays on history of computing; city planning; no crypto, no productivity hacks") that the model is given. Editable in Writer.
- **Costs bounded.** A daily item cap and a token budget; results cached per item so nothing is scored twice; the status line shows today's usage.
- **Private by default.** Only titles, feeds' summaries and (optionally) the first part of the article text are sent; never the reader's library or history.

## Design (proposal)

- Provider: the Anthropic API with the latest Claude models (per the project's environment notes), via the `anthropic` SDK, key in `ANTHROPIC_API_KEY` (same `.env` pattern as Mastodon). Check `scripts/audit_wheels.py` for the SDK's dependencies on 3.15 first (pydantic-core, jiter had 3.15 wheels on 2026-12-05). Keep the provider behind a small interface so a local model could be added later.
- Batch scoring: one request per batch of new items, returning score + one-line summary per item as structured output.
- Where it shows: a "Best of today" view in the feed reader; optionally the same for Fed's timeline digest (sprint 11).

## Tasks

- [ ] Provider interface + Anthropic implementation; settings (key, model, daily caps)
- [ ] Interests file; batch scoring with caching; usage counter
- [ ] "Best of today" view; one key to return to date order
- [ ] Tests with a fake provider (no network); a live smoke test in `test_integration/` that skips without a key
- [ ] Docs page in `docs/usage/` once stable; changelog; status log

## Questions for the maintainer

1. Provider: Anthropic API (proposed), another API, or a local model?
2. A monthly budget you're comfortable with (sets the default caps)?
3. Apply to Mastodon too, or feeds only?

## Status log

Newest first.

- 2026-12-05: Planned; waiting on the questions above.
