# Animals in the world queue

An entry with `"rig_kind": "animal"` is painted with the thing words (one subject alone, no people), made into a body by
the image-to-3D step, checked as a thing is (level, loose pieces, glass, thin parts, colours by one gain), sized to its
`real_size_m` and stood on the floor — never the person's picture gate, checks, skeleton or motions (BUILD 84 part 3).
Then (BUILD 102) an animal of a kind the animal pack has gets that kind's skeleton and motions.

## The pack and the table (`forge/threed/animal_library.py`)

The pack is a folder of `.gltf` animals with bones named alike: the first is Quaternius, *Ultimate Animated Animals*
(July 2021, CC0 1.0; credit line "Animal motions: Quaternius (CC0)"), kept at `local/libraries/quaternius_animals/`
(`threed.animal_library` in forge.json moves it). `python -m forge.threed.animal_library read <folder>` writes its sheet
(`library_sheet.json`: bone chains, rest measurements, clips). Twelve animals: Alpaca, Bull, Cow, Deer, Donkey, Fox,
Horse, Horse_White, Husky, ShibaInu, Stag, Wolf.

Which pack animal stands in for an entry goes by KIND, never by a game's id: `"animal_kind": "cat"`, or
`"motion_source": "Fox"` to force one; with neither, the kind is read from the id and name first, then the words (a
Jersey cow's words may mention deer eyes). An animal whose kind cannot be told is held with that reason. Dogs → Husky
(small dogs → ShibaInu), wolf / coyote / feral dog → Wolf, fox and cat → Fox, cow → Cow, bull / steer → Bull (the same
skeleton and clips as the cow), deer → Deer, stag → Stag, horse → Horse, mule / donkey → Donkey, alpaca → Alpaca. A pig,
a bear, a bird and a snake have no source in this pack: they keep the still figure and say so.

What ships from the pack's skeleton: its deforming bones. The pole targets (no weights) never ship. **The pack's foot
bones (`IKFrontLeg`, `FF`, `IKBackLeg`, `FFB`) are IK helpers in the pack but they carry the paws and hooves** (measured:
they hold weights, and in every clip they keep a constant offset from the lower leg), so they ship renamed and
re-parented — `FrontFoot` under `FrontLowerLeg`, `FrontToe` under `FrontFoot`, `BackFoot`, `BackToe` the same. The root
(`Body`) carries the clips' travel and never skin.

## The route (route A — the pack's own skeleton fitted into the body)

`forge/threed/blender/animal_rig.py` (Blender, the processor only; `--weights heat` is the default):

1. **Landmarks from shape** (`blender/animal_shape.py`, numpy): four floor contacts (refused unless they are four
   separate places, two pairs well apart along the body), each leg followed up at two heights, shoulder, hip, back,
   belly, nose, head, neck, rump, tail tip — on our body and on the pack animal alike.
2. **Warp and refine**: a thin-plate warp between the landmarks, then a few rounds of nearest-surface pulls with the
   displacements smoothed; every pack joint moves with the surface around it; left and right are made to agree.
3. **Weld** the body where its file split vertices for texture seams (otherwise each seam opens as a crack in motion).
4. **Bind**: bone heat on a closed (voxel) copy of the body, weighed 20× larger (bone heat finds no solution on a
   quarter-metre cat), smoothed there, carried to the body, smoothed again (12 rounds), four bones a vertex. A thin
   piece tied to a far bone is cut loose (the gate). The pack's own painted weights carried across (`--weights pack`)
   measured worse on two of three test animals.
5. **The clips**: each bone turns from its rest as the pack's bone turns from its own; the body's travel and every
   foot's path are scaled by the legs' length (not the shoulder height: a Labrador's legs are shorter for its height
   than a husky's); each foot is placed by a two-bone reach so it lands where the pack's foot would; for the walk and the
   run a planted foot is laid on a straight line at the shared ground speed (feet that do not skate), with the paw
   clearing the ground by at least 7% of the shoulder height. `--tail 0.4` calms the tail (a tail grown onto a leg).
6. Exported as a `.glb` with the game's clip names: stand, stand_2, head_low, eat, walk, run, jump, strike, strike_2,
   hit, hit_2, fall, land.

**Route B (UniRig's `articulationxl` skeleton, motions moved chain by chain) was not tried in BUILD 102**: it needs the
rigging ComfyUI on the card, and the session had neither the card nor UniRig. It is not in the code. If it is ever
tried, measure it with the same check against route A's numbers in `_b102_validation/REPORT.md`.

## The measure (`forge/threed/animal_check.py`, numpy, read from the very file the game loads)

`python -m forge.threed.animal_check <moves.glb> [--body body.glb] [--baseline pack.json] [--strip out.png]`.
`forge/threed/skinned.py` plays a skinned glTF exactly as glTF says (no Blender, no Godot).

- **Feet** — stands and eating: no foot rises more than 2% of the shoulder height above where it stands in the body as
  made, or slides more than 2%. Walk and run (played in place): a foot is planted while it moves back and is low; it
  must move back at the one ground speed every planted foot shares, sliding less than 5% of a stride. The ground speed
  is written to the motion sheet, so the game moves the animal at the speed its feet need.
- **Skin** — the share of edges past 1.6× their rest length AND longer by more than half a percent of the shoulder
  height (fur slivers a tenth of a millimetre long are not counted), plus every texture seam that opens wider than that
  (an open seam is a crack). Limit 1% of the edges.
- **Shape** — the outline at rest matches the body as made (0.0% on every animal so far).
- **Against the pack's own clip**: every number is also measured on the pack animal itself
  (`blender/animal_pack_baseline.py`), and a clip's limit is the plain limit or what the pack's own clip already does,
  with a little slack — the pack cow lifts a hoof in its idle on purpose; a fitted animal is never asked to be steadier
  than the motion it was given.

The five every animal must carry: stand, walk, run, strike, fall. An animal whose five pass is sent to Review & approve
with every other clip that passes (failing clips are left out and named in its sheet, `<id>_moves.json`); one whose five
do not all pass keeps its still figure and gets `motion_hold` with the numbers and its strip — the daily redo treats it
as held, never as a loop.

## Commands

- `python -m forge world-fix animals-move <id> …` — animals already made, given motions from the body on disk (no new
  picture, no new body, no card). Moving animals go to Review & approve beside their still figure.
- New animals made by the world queue go through the route by themselves (forge.json `threed.animal_motions: false`
  turns it off).
- A still animal (made before any of this) approves and delivers as its one model file; its card says "a still figure:
  no skeleton yet". An animal straightened or let through stays an animal (checked as a thing, still).

## Rest moves, the cat, tails and ears (BUILD 116)

`forge/threed/blender/animal_rest.py` (Blender, the processor only) keys what the pack does not have on the fitted
skeleton, on the pack's own bone names; `forge/threed/animal_moves.py` drives it, measures the result and puts into the
moves file only what passes. The animal route does this by itself after a fit passes (`threed.animal_rest_moves: false`
in forge.json turns it off); `python -m forge.threed.animal_moves <moves.glb> --kind dog|cat|cow|deer|horse --id <id>`
does it by hand.

- **sit** (dogs, cats) and **lie** (dogs: forelegs forward, `sphinx`; cats: the paws tucked, a `loaf`; cattle and
  deer: the legs folded under, `tuck`), each with `_down` from the stand and `_up` back to it, the held pose breathing
  (the chest rises; the legs that carry it stay put). **graze_step** (cattle, deer, horses and mules): eat, one slow step
  forward with each foot in turn (the body travels a quarter stride: root motion), eat.
- **The knee direction.** Legs are placed by a two-bone reach told which way each joint folds: a front elbow back, a
  hind stifle forward, a hind hock back. (Last time the reach kept "the side the knee was on", which flips on a leg that
  stands nearly straight - that is where the paws through the floor came from.)
- **The floor, every frame.** The rump and haunches come down until they rest on the floor (the sit's angle is found by
  measuring the deformed body, not guessed); the belly the same for the lie (93% of the way: a hair above the floor, so
  the folded legs are not crushed into the body). Then each paw and each folded leg is measured in the held pose and its
  target moved: a paw that would go through is lifted, one that floats is lowered, a forearm lying flat pitches the paw
  down onto the floor. Anything still through on any frame raises the whole animal.
- **The cat** (`--cat on`, on the fox's bones): its stand and stand_2 carry the head lower and the tail up with a soft
  hook at the tip; its walk has the tail up; its sit wraps the tail round; its lie is a loaf; **groom** is sitting with a
  front paw brought up to the mouth and the head coming down to it, licking.
- **Tails and ears alive at rest**: a slow sway down the tail (each bone a little behind the one before) and one ear
  flick, laid over stand, stand_2, head_low and eat; seeded from the animal's id, so two dogs side by side do not move as
  one. A re-keyed pack clip goes in only when it measures as well as the pack's own did.
- **The measure** (`forge/threed/animal_floor.py`, numpy, from the file the game loads): on every frame of a rest move no
  vertex is below the floor by more than 1% of the shoulder height; in the held pose each paw that carries it is within
  3% of the floor (the tucked front paws of a loaf or a cattle lie are not asked to touch); and the skin measure of the
  clips (1% of edges). A move goes in with its way down and up, or not at all; what was left out is named in the sheet
  (`rest_left_out`) with its numbers.
- **Animal Animator** (the add-on in the animals profile) was tried first: its sit, lie and sleep on the Labrador put the
  front paws 43%, 25% and 41% of the shoulder height through the floor (its poses are joint angles with no floor), so
  the forge keys its own and keeps the add-on for William's hand work.

## The hen (BUILD 116)

`forge/threed/blender/animal_bird.py` makes a two-legged skeleton from the body's shape (the feet, each leg followed up
until it meets the body, the head end, the neck, the tail, a wing each side): Body, Back, Neck1-3, Head, Tail, Wing.L/R,
and UpperLeg / LowerLeg / Foot / Toe each side. Bone heat as for the four-legged ones. Keyed: **stand** (breathing, the
head held still and snapped to a new look), **peck**, **walk** (in place, at one ground speed; the head holds still in
space while the body goes on, then snaps forward), **run** (the wings out and beating), **fall**. The animal route sends
a bird there by itself (`animal_route.bird_one`); it is measured with two feet and the floor measure, and held with
numbers like any other.

## Not built yet

- **The rattlesnake, the hog and the bear have no bodies** (they are still "wanted" on the world list), so the snake's
  three poses and the hog (Cow skeleton) and bear (Wolf skeleton) trials wait for their bodies.
- Lie stretches the skin past the 1% limit on most bodies whose own walk and run already stretch (see the letter's
  numbers); the fix is in the binding of those bodies, not in the pose.
- Tests: `tests/test_build102_animals.py`, `tests/test_build116_animals.py`.
