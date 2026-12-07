"""Connector operations for what each place needs (BUILD 137 Parts 1 and 2). Loaded with every ops_*.py.

    places.needs          change  write needs.json beside every built place (or these) and the per-region proposals;
                                  nothing is queued (the proposal files start with '_', which the world list never reads)
    places.needs_report   read    the last run's totals: reused, from the shelf, proposed, left for a writer, the hours
    places.needs_show     read    one place's needs.json
"""
from __future__ import annotations


def _ids(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw if str(x).strip()]
    return [x for x in str(raw or "").replace(",", " ").split() if x]


def install(ns) -> None:
    op, done, error = ns.op, ns.done, ns.error

    def _dry(c, inp):
        from .. import placesneeds
        places = placesneeds.built_places(c.cfg, c.gid, _ids(inp.get("only")) or None)
        return {"status": "dry_run", "would": f"write needs.json for {len(places)} built place(s) and the per-region "
                "proposal files (nothing queued)", "files_written": 0}

    @op("places.needs", "change", "What each built place needs to stop being a greybox: fixtures with their sizes, dressing "
        "by floor area and era, and an empty 'this place and no other' section for a writer — written as needs.json beside "
        "each place. Then find first: delivered models, the shelf (licence allows a sold game), and only then proposals, "
        "per region, in wanted_3d/_b137_proposals_<region>.json. Nothing is queued.",
        {"only": "optional: place ids", "shelf": "optional: false to skip the shelf"}, dry=_dry)
    def _needs(c, inp):
        from .. import placesneeds
        rep = placesneeds.run(c.cfg, c.gid, only=_ids(inp.get("only")) or None, shelf=inp.get("shelf") is not False,
                              log_=lambda *a: None)
        return done({k: v for k, v in rep.items() if k != "rows"},
                    "read the proposal files, rewrite the words, release what should be made")

    @op("places.needs_report", "read", "The last places.needs run: per place reused / from the shelf / proposed / left for a "
        "writer, and what a full fill costs on the world queue.", {})
    def _report(c, inp):
        from .. import placesneeds
        rep = placesneeds._read(placesneeds.report_dir(c.cfg, c.gid) / "report.json")
        if not rep:
            return error("not_found", "no places.needs run yet", "places.needs")
        return done(rep)

    @op("places.needs_show", "read", "One place's needs.json.", {"place": "required"})
    def _show(c, inp):
        from .. import placesneeds
        nd = placesneeds._read(placesneeds.runs_dir(c.cfg, c.gid) / str(inp["place"]) / "needs.json")
        if not nd:
            return error("not_found", f"{inp['place']}: no needs.json yet", "places.needs {only: [place]}")
        return done(nd)
