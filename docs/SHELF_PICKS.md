# Props from the shelf (`forge/threed/shelf_match.py`)

The Libraries shelf holds photo-scanned models at real size with real material maps (Poly Haven, ambientCG; CC0). Where
one of them *is* the thing a world-list entry asks for, taking it is faster than making it and looks better. This page
says how a pick is made and kept, what the queue does with it, what Review & approve shows, and how to undo one.

## 1. Candidates — never a decision

    python -m forge shelf candidates --game <id> --ids a,b,c --json cands.json
    python -m forge shelf sheet --game <id> --candidates cands.json --out sheet.png

For each entry, best first:

1. **Words**: the entry's id (a short place prefix such as `xx_` dropped), the head of its words (what is named before
   the first comma or "with") and the rest of its words, against each shelf model's id, name and tags; plurals folded
   and a few synonyms (bin/can, cart/trolley, couch/sofa; "desk" may find a table, never the other way).
2. **Size**: the model's box at its own scale against the entry's `real_size_m`, kept within ×1.6 either way. One
   measure along the ground is read as the longer side; if the measure only fits the model's longest side (a thing
   lying flat) it is still a candidate.
3. **Kind**: a body, a tree, a building, a panel, cloth or an animal never takes a shelf model.

Only the API sources are searched (Poly Haven, ambientCG). Packs downloaded by hand are not.

The sheet shows each candidate from the front and from three quarters under one light, beside the entry's words.

## 2. The decision is a look

Someone looks at every candidate and decides: **pick** or **no fit**, with one line why. A pick must read as the thing,
in that place and time. Close but wrong (a vintage register where the list's is chrome on a counter; an empty bookcase
where the list's is full of handbooks; one desk where the list asks for a row of three) is a no fit: the queue makes it
as before. When in doubt, no fit.

The decisions belong to the game: `games/<id>/wanted_3d/_shelf_picks.json`

    {"<entry id>": {"from_shelf": "polyhaven/<asset id>", "scale": "own" | "longest" (optional),
                    "by": "<who>", "at": "<when>", "why": "<one line>"},
     "<entry id>": {"no_fit": "<one line>", "by": "...", "at": "..."}}

`scale`: leave it out normally (kept at the shelf's size within 5%, else scaled to the list's measure); `"own"` keeps the
shelf's real size whatever the list says (for a model whose box is wrong for the measure, e.g. a cable lying on the
floor); `"longest"` reads the list's one measure as the model's longest side. The world-list files are never rewritten.
A game may keep its decisions in its own script and data and write this file from them.

## 3. In the queue

An entry with a pick needs no card. Its route (`world._from_shelf`):

- the shelf files are copied, never moved, and packed into one `.glb` with its textures inside;
- its size: kept or scaled as above; the factor is said on the card;
- checked: **sits level**, **size** (when the list gives two measures), **blank glass**. *Loose pieces* is reported
  only: a modelled thing is made of separate parts, and nothing is taken off. It is not tidied (no LODs are made by tidy,
  and there is nothing to mend);
- stood on the floor and centred, then to Review & approve.

If the shelf model is missing, or its licence is not on the allowed list, the thing fails with the reason.

## 4. Review & approve

The card says, in blue: **"From the shelf: Poly Haven — Cash Register 01 (CC0). Not made here."**, then how it was sized,
and shows the shelf model's own picture. Its licence key is `shelf:<source>/<id>`; the delivery record and the game's
provenance carry the shelf's licence line ("<name> from Poly Haven (<address>): CC0"), and the forge's
`fetch credits` writes Poly Haven's credit line for every Poly Haven asset on the shelf. Approving is as for any model.

## 5. Undo a pick

Change its line to `{"no_fit": "…"}` (or delete it) in `_shelf_picks.json`. If it was not made yet, the queue makes it
from its words next. If it was made from the shelf already, press **Make again** on it in 3D → World list. A thing made
before its pick is never swapped by this: a better shelf model is a proposal for a person.

## 6. Held and failed things

    python -m forge shelf release --game <id> --who "<name>"

Held and failed entries that now have a pick go back in line with it (what was made is kept, renamed). Things made, in
Review or approved are left as they are.
