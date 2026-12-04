"""Connector operation for the story board's own checks (BUILD 131 Part 5). Loaded with every ops_*.py.

    story.check   read    pacing along each path, side quests that open nothing, the lock, people across the eras —
                          written to out/story_checks/<game>/report.md, one line each for the Status page
"""
from __future__ import annotations


def install(ns) -> None:
    op, done = ns.op, ns.done

    @op("story.check", "read", "The story board checks itself: more than two quiet beats in a row (or three loud) along a "
        "path; side quests that open nothing; an adult scene that can start with a child present; people there in one era "
        "and gone in the next. Writes out/story_checks/<game>/report.md.", {})
    def _check(c, inp):
        from ..suite import storycheck
        r = storycheck.run(c.cfg, c.gid)
        return done({"lines": r["lines"], "pacing": r["pacing"][:40], "rewards": r["rewards"][:60],
                     "lock": r["lock"], "gone": r["eras"]["gone"][:60], "files": r["files"]})
