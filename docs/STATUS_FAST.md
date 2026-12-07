# Status in seconds, and an honest clock

- **Kept until it changes.** The two slow parts of Status (reading the whole world list; counting approvals) are kept with
  a fingerprint of exactly what they read — the item states, the world list's files, the tries in Review, the approvals
  log (names, sizes and times; no file opened) — and worked out again only when that changes. `took_seconds` and
  `world_queue.cache` say whether this answer was kept or fresh.
- **Running only while the engine answers.** A picture job is counted as running only while ComfyUI answers; otherwise
  Status says how many wait for the engine. The worker leaves `jobs/WAITING_FOR_ENGINE.json` while it waits.
- **Who stopped the queue.** `world_queue.stop_line` says when and how in plain words ("the window was closed by the
  person — not a fault") and the one file to double-click to start it again.
- **Playable minutes**, on Home: minutes from the title in real art with no stand-in, from the game's own stand-in ledger
  in story order (the adapter's `playable_places()`). It stops at the first place with a stand-in and says what it is. A
  place whose length the game doesn't record counts as five minutes, and the line says how many are counted that way.

Code: `forge/suite/fast_status.py`.
