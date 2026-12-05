# Sprint 11: Calm: filters, mutes, digest, reading limits

**Epic:** 3, Safari Fed as a daily Mastodon driver (`spec/ROADMAP.md`)
**Status:** Not started (optional; **maintainer to confirm** before starting)

## Goal

The maintainer calls their own Mastodon use an addiction, and the spec's first pillar is "calm batch processing". This sprint adds the tools that make a Mastodon session end on purpose. Everything is opt-in; nothing nags by default.

## Candidate features (pick before starting)

- **Server filters and mutes:** show and use the account's existing keyword filters (`filters_v2`: hide or warn) and muted accounts, so Fed hides what the web client hides.
- **Local quiet rules:** hide boosts from some accounts, hide replies to people you don't follow, collapse threads you've already read.
- **Digest mode** (from the spec): instead of a stream, a once-a-day page: "42 new posts from 18 people; 3 mentions; top 5 most-boosted", read in one pass.
- **Session budget:** an optional "N posts or M minutes" budget per session; when reached, Fed says so and offers to set the read marker and close. Never blocks.
- **Caught up:** a clear "You're all caught up" end of timeline, instead of endless scrolling.

## Questions for the maintainer

1. Which of these would you actually use? (Proposed minimum: server filters/mutes and "all caught up"; the rest only if wanted.)
2. Should digest mode replace the timeline on startup, or be a folder you choose?

## Status log

Newest first.

- 2026-12-05: Planned as optional.
