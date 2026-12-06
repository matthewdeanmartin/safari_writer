# Sprint 11: Calm: filters, mutes, digest, reading limits

**Epic:** 3, Safari Fed as a daily Mastodon driver (`spec/ROADMAP.md`)
**Status:** Not started (scope confirmed 2026-12-05)

## Goal

The maintainer calls their own Mastodon use an addiction, and the spec's first pillar is "calm batch processing". This sprint adds the tools that make a Mastodon session end on purpose. Everything is opt-in; nothing nags by default.

## Features

- **Server filters and mutes:** show and use the account's existing keyword filters (`filters_v2`: hide or warn) and muted accounts, so Fed hides what the web client hides.
- **Local quiet rules:** hide boosts from some accounts, hide replies to people you don't follow, collapse threads you've already read.
- ~~**Digest mode**~~: dropped by the maintainer (2026-12-05).
- **Session budget:** an optional "N posts or M minutes" budget per session; when reached, Fed says so and offers to set the read marker and close. Never blocks.
- **Caught up:** a clear "You're all caught up" end of timeline, instead of endless scrolling.

## Decisions

- Maintainer (2026-12-05): no daily digest; filters/mutes, local quiet rules, session budget and "all caught up" are all wanted ("good or essential").

## Status log

Newest first.

- 2026-12-05: Planned as optional.
