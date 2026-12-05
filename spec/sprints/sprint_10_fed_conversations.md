# Sprint 10: Conversations: threads, replies, profiles, search

**Epic:** 3, Safari Fed as a daily Mastodon driver (`spec/ROADMAP.md`)
**Status:** Not started (after sprint 09)

## Goal

Everything needed to take part, not just read: follow a thread, reply in context, look at who someone is, find people and hashtags.

## Design

- **Thread view:** Enter on a post with replies (or a key) opens the conversation (`status_context`): ancestors above, the post highlighted, replies below, indented by depth. Moving through the thread works like the timeline.
- **Reply in context:** reply from the reader or thread view opens Writer's compose (as today) pre-filled with the mentions, the original's visibility, and its CW; the status bar shows "Replying to NAME". Character count against the server limit; posting confirms.
- **Compose options:** visibility (public / unlisted / followers / direct) and CW editable before posting.
- **Profile screen:** name, bio, counts, follow state; their recent posts (`account_statuses`); follow / unfollow / mute (asks first).
- **Search:** one prompt; results grouped as people, hashtags, posts (`search_v2`). A hashtag opens its timeline (`timeline_hashtag`).
- **Delete your own post** (asks first).

## Tasks

- [ ] Client: `status_context`, `account`, `account_statuses`, follow/unfollow/mute, `search_v2`, `timeline_hashtag`, `status_delete`.
- [ ] Thread screen; profile screen; search screen; hashtag timeline (reuse the timeline list).
- [ ] Compose: reply prefill, visibility, CW, character count, confirm.
- [ ] Tests against `mastodon_mock` where the mock supports the endpoint (check `test_integration/README_fed_mock.md`); otherwise unit tests with recorded responses.
- [ ] Help screen and `spec/14_safari_fed.md` "As-built notes"; changelog; status log.

## Status log

Newest first.

- 2026-12-05: Planned.
