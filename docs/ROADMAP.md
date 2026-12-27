# `audiox` Roadmap

## Completed Milestones

* [x] **v1.0–v2.3:** Broadcast FFmpeg voice leveling, cumulative `[MM:SS]`
  stitching, sidecar `context.md` fusion, 24-slot `Turn1Pad`, and `PackEof`
  truncation checks.
* [x] **v2.4.0:** Modular orchestration refactor, Top-Layer `<gem-menu>`
  selection, and `ACTIONS_FROM_TRANSCRIPTS` batch mode.
* [x] **v2.5.0:** Categorized `mxy.core.{workspace,chromex,markdown}`
  migration, concurrent per-tab Side Panel state/lock isolation, `MAIN`-world
  Quill/rollback resilience, offline symlink hints, same-version addendum
  guard, and symmetric speaker-blind `(A)/(B)/(C)` fact-checking.
* [x] **v2.6.0:** Collapsible `ConversationHtmlRenderer` (`conversation.html`),
  staged `transcript.partial.md` + 1:1 chunk-cleanup parity, lexical symlink
  `/prepare` support, `Origin`-guarded localhost bridge, stale-chip purging +
  replay-send turn verification, Turn-1 `Turn1Pad` verification, and handle-
  pinned `context.md` + cold-start state hardening.

## Future Enhancements

* [ ] One-click `[ADD]` / `[TODO]` candidate export from `actions-*_v<N>.md`
  rollup outputs into `tasks/bin/sync_todos.py`.
