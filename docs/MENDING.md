# Mending before anyone looks

The checks after every model hold back a thing with a loose piece, and until now only two kinds were put right by the
queue itself: a piece wholly under the floor (taken off) and one a little through it (stood on it). Everything **in the
air** waited for a person. Most of those are crumbs — a dozen leaf clusters off a bush, a speck over a roof — or a piece
hanging a hand's width off the body. The mend puts those right and leaves the rest held, with the reason in numbers.

## What it does to a loose piece

| The piece | What the mend does |
|---|---|
| under 1% of the surface, in the air (a **crumb**) | taken off — while all the crumbs together are under 3% of the surface; more than that, a person looks |
| within 4% of the model's size from the body (**near**), and under a quarter of its surface | moved onto the body, a little into it, so it is joined. If it cannot be moved (it shares points with the body) and it is small, it is taken off |
| anything else (**a real part**: a pump's handle, a desk's shelf) | never touched; the thing stays held, and its report says how big the piece is and how far off |

Then every check runs again on the mended model, the queue's own colour, glass and lean fixes included. What passes goes
to **Art → Review & approve** like anything the queue makes, its report starting "Mended: 3 crumbs removed …", with
`mend_before_after.png` beside it (as made, left; mended, right). **The model as made is always kept.**

Never mended: a **body** (its face and hands are a person's to judge) and anything **edited by hand** (a round trip).

## Which way is up

For a thing the checks cannot stand up by themselves (the plane it rests on and its own walls disagree), the forge
proposes one turn by rule, in this order:

1. its centre of mass stands over its support;
2. its support is among the widest (a thing stands on its whole base or all its feet);
3. its own walls, floors and posts say it is level;
4. the picture it was made from: the outline's height to width (a tall thing lying down is stood up).

Candidates: the plane it rests on, its own walls, as made, and the four quarter turns and upside down (a scooter lying on
its side). The proposal is drawn turned that way (`up_proposed.png`); **one press accepts it**. A wrong proposal costs a
press; no proposal costs a look.

## What the held list is really waiting for

`mend.sort` reads the held list and says, for each thing, what it waits for: crumbs the mend takes off, a bigger loose
piece, its size against its words, a tree's species look (not a fault), graphics memory (the hybrid lane), which way is
up, colours, other. It measures nothing again, so it is quick.

## How to use it

Through the connector: `mend.sort`, then `mend.loose` (`dry_run` first: it says piece by piece what it would do), then
`mend.up {id}` and `mend.up_accept {id}`. Every change is signed with who pressed it.

## Settings

`forge.json → threed.mend`: `mend_crumb_share` (0.01), `mend_crumbs_max_share` (0.03), `mend_near_gap` (0.04),
`mend_near_max_share` (0.25), `mend_near_drop_share` (0.02). The code is `forge/threed/mend.py`; its tests `tests/test_build131_mend.py`.

## Four smaller fixes (BUILD 131 Part 1, a–d)

**a. Orange in a check picture is a highlight, not a colour.** The loose-pieces check paints separate pieces orange in
`checks.png`. A thing modelled by hand (a shelf pick, a drawn house) is made of separate parts on purpose, so for these
the parts are never held: the line reads "a modelled thing's own parts, as its maker made them; not held", and parts
standing well apart are pointed out for a glance. Every check picture's caption now says
"orange = loose piece (not a colour)" and "cyan = blank glass".

**b. A thing made from another thing gets a check picture too.** A broken or thrown version of a finished model
(made by rule from the original plus damage) now runs the level, loose-pieces and glass checks, and its Review entry
carries the check picture and the lines like everything else.

**c. Where a hand prop is held.** Every hand prop gets `<model>.hold.json` beside its model: the grip point, the
direction it points (a gun: down the barrel; a tool: towards its head), its up, its length and how sure the rule is,
with `hold.png` (grip in red, direction in blue) to check by eye. A gun is held at its pistol grip, or a third of the
way in from the butt when it has none (a shotgun, a crossbow). A prop over 2 m long is said not to be at a hand
prop's real size. An entry's own `"hold": {"grip": [...], "points": [...]}` wins. It is worked out as each hand
prop goes to Review, and `hold.write` does it for those already made.

**d. A body made turned round is turned back, not made again.** Image-to-3D sometimes stands a person facing their
side. Each body is read before its checks and skeleton: the shoulders are wider than the chest is deep (across), and
the toes and nose stick out in front (which way). A turned body is turned back by that rule and baked into the file;
the body as made is kept as `__as_made.glb` and the checks say "turned back by rule … not made again". When the coat
is as deep as it is wide, or the feet are hidden, or the feet and face disagree, it is left as made and the log says
why. `body.facing {id}` reads one body; `body.turn_back {id}` turns one already sent back and has the queue use it again.
