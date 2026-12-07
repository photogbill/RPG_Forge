# The story board checks itself

**Story → Checks** (or `story.check` through the connector) runs four checks over whatever the game's data holds, and
writes `out/story_checks/<game>/report.md`:

- **Pacing** — along each path (a mission's beats in order): more than two quiet beats in a row (dialogue, fragments,
  dates, skits, footage) with no fight, chase or infiltration between; or more than three loud ones with no rest.
- **Every side quest opens something** — gear or a blueprint, a change in the world, music or radio, a story payoff, a
  fighting skill. Experience alone is not something opened.
- **The lock** — an adult-tagged scene that can start while someone tagged child or child-presenting is present. It
  watches only what is tagged: with no scene tagged adult it says so, never "passed".
- **People across the eras** — a table of each place's quests and people in each era, and every person there in one era
  and gone the next (an echo to plan, or someone who vanishes without a word).

A game hands its story over as plain beats through its adapter (`story_beats()`, `story_people()`); a game without them
is read from its quests. Code: `forge/suite/storycheck.py`.
