# The right route, and a picture judged before the card

Image-to-3D is the slow, expensive step, and some things fail it every time: a poster comes back thick and warped, lettering
melts into gibberish, glass turns to white plastic. Others fail because of their picture: a person drawn mid-stride, hands
full (the body grows a second pair of arms), something standing beside the thing (it is fused to it). The forge now
catches these before the graphics card spends a minute on them.

## Routes (forge/threed/route.py)

Every prop on the world list is given a route when the list is read; the entry shows it (`route`, `route_why`):

| Route | What | How it is made |
|---|---|---|
| **flat** | posters, framed pictures, paintings, calendars, notices | the picture is painted as usual, then the rule kit's `panel` carries it |
| **lettered** | signs, boards, placards, menus, a handwritten sheet on a door | the rule kit's `lettered_sign`, lettered from the entry's `lettering`; blank when it has none (the game letters it) |
| **glass** | display cases, glass-fronted cabinets, cooler doors | the rule kit's `glass_case`, real glass; what it holds is painted alone, cut out and stood on its shelves |
| **card** | everything else | image-to-3D, as before |

The route is read from the noun the words are about, not any word in them: "a painting easel" is an easel, "a cutting
board" is not lettered, "a poster pinned to a wall" is a poster. Glass that is not a case (a riot shield, a shower, a
jug) is **held with the reason**: there is no glass route for it yet, and the card would turn it to plastic. An entry's
own `"route": "flat" | "lettered" | "glass" | "card"` overrules the guess; `"lettering": "baked"` keeps a sign on the card.

A rule-built thing gets the same checks, report, checks picture and Review try as a made model, and its licence line is
the rule kit's (`forge_rulekit`, plus the picture model's when a picture was painted).

## The judge (forge/threed/judge.py)

**Before painting**, the words are put right (and the change is written in the thing's notes):
- a person: what is in their hands, walking words and whatever stands beside them are taken out; "empty hands", "standing
  still, both feet on the ground" and "alone" are added. `"hands": "busy"` or `"pose": "walking"` keeps them. A cane stays.
- a thing: a sling or strap is taken out; a hand prop is asked "no sling, evenly lit", and black as charcoal grey.
- anything with a sign, label or poster the card will make: asked blank, no lettering.

**After painting**, in the picture gate (bodies and, now, things too): is it **alone** (no second large shape, unless the
words ask for a pair or a stack), **whole** (not running off the picture), and, for a person, **standing** (feet under
30% of their height apart)? A miss is painted again with a new seed; three misses hold it, the tries side by side.

**Dark things** are lifted a stop for the 3D step only and their colours matched back to the picture before Review;
**pale shelving** has its colours matched before Review instead of offered in it. `"lift_stop": 0` or
`"match_colours": false` turns either off for one entry.

## Through the connector

`route.preview` (what goes where, and why), `route.remake` (held or failed things whose route is now by rule, put back in
line; their old try withdrawn from Review), `words.sheet` (the redo's "needs better words" list as contact sheets, each
with its last picture, why it keeps missing and its words). Settings: `forge.json → threed.judge`.
