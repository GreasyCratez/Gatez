# Gatez: design notes

## What it recreates

The RV-2 Digital Reverb (1987), the first digital reverb in a compact pedal: E.LEVEL, PRE EQ, TIME, a six-position MODE
(1 Room, 2 / 3 Hall, 4 Plate, 5 Delay, 6 Gate), a CHECK lamp, OUTPUT B / OUTPUT A (MONO) / INPUT. Sources: the maker's
support spec page and reviews (read as text, 2026-12-10), and one front photo (`briefs/Gatez-ref/photo_front.jpg`,
CC BY-SA, reference only, never shipped). Nothing was copied: no firmware, no text, no artwork. Every number the
sources do not give is "our reading" below.

## Engine (src/gate_engine.h)

- Reverb modes: 8 delay lines (base lengths 1031 .. 3067 samples at 48 kHz, scaled Room 0.62, Hall 1 1.30, Hall 2 2.00,
  Plate 1.00, Gate 0.70), a Householder feedback matrix, per-line one-pole damping (Room 5.2 kHz, Hall 1 4.2, Hall 2 3.3,
  Plate 9.5, Gate 8.5: our reading), slow triangle modulation of the read points (1.5 .. 7 samples, our reading). Input:
  pre-delay, PRE EQ tilt (+-55 % either side of 1.5 kHz), three allpass diffusers per side. Output: four lines per side
  with alternating signs, WIDTH (mid / side), LO CUT.
- Reverb time: g_line = 10^(-3 len / (fs RT)). Ranges (our reading): Room 0.2 .. 3 s, Hall 1 0.4 .. 6, Hall 2 0.6 .. 10,
  Plate 0.3 .. 6 (the brief's 0.2 .. 10 s overall). The measured RT60 is about 12 % under the set time.
- Delay: a stereo ping-pong (input to the left line, each line feeds the other, feedback 0.46, 6 kHz-ish damping in the
  loop), TIME 10 ms .. 1 s (our reading).
- Gate mode: a detector on the dry mono sum (1 ms attack, 25 ms release); a hit fires when it crosses THRESHOLD (re-arms
  below half of it, 30 ms dead time). Gate time 80 .. 800 ms from TIME. Shapes: Gate (held open while the dry is above
  0.7 x THRESHOLD, then flat for HOLD of the gate time, fade to 0.4, cut over SNAP), Nonlin (the same curve but fired by
  the hit and free running), Reverse (squared rise, then the cut), Duck (the wet is ducked by the dry, blooms back over
  about 0.4 x the gate time). While open the gate multiplies by exp(+decay rate x t) (capped 4x) so the plateau stays
  flat against the reverb's own decay: this is what makes it the "nonlinear" gated sound. When the gate has been shut
  for 4 ms the network's feedback is cut to 0.8 so the next hit meets a clean room. The reverb time in Gate mode is
  0.4 s + 4 ms per ms of gate time, so the room is much longer than the gate.
- A mode change fades the wet out in 6 ms, clears the lines and fades back in, so no click and no stale tail.
- Bypass is bit-exact; Bend Off is bit-identical (the bends only run when BEND is up, with their own random generator).
- No transcendental functions per sample: pow / exp are per 16-sample block.

## The face (tools/make_skin.py)

Reference: the front photo. Placed from the photo's own coordinates (body x 210 .. 1050, y 150 .. 1600 of a 1280 x 1707
photo), so the proportions follow it.

| Real pedal | Ours |
|---|---|
| Gunmetal grey paint, fine sparkle, lighter bevels | Same, sampled from the photo, softly lit from the left |
| Upper housing narrower than the body (about 85 %) | Same, with the body's lit top edge over its foot |
| Black panel with four cream knobs, black line pointer, black knurled skirt | Same: cream cap sitting up-left of the skirt, black line, 127 frames for the three knobs |
| MODE knob, numbered boxes 2 3 4 5 6 over it, a leader down to a 1 | Same; the knob has six frames pointing at its numbers |
| MIN MAX / LO HI / S L under the knobs with dots | Same |
| CHECK lamp, red | Film strip bound to Effect On: dark when off, red with a halo when on (led_glow.py) |
| OUTPUT B + boxed B, mode legend box lower right | Same (legend 12 px, the box in two columns as on the pedal) |
| OUTPUT A (MONO), INPUT, cream arrows | Same |
| "Digital Reverb" in two lines + the model code | "Gated" over "Gatez" and "GZ-2" in the same cream, Montserrat (OFL) as the rounded face |
| Rubber pad with the maker's logo moulded in | Our crate and GREASYCRATEZ moulded there |
| Jack on the upper housing's left, shell screws on the body's sides | Same |
| Thumbscrew under the pad | Same |

Spin: the pad's logo and the wordmark. What still differs: the print is larger than the real print (15 px minimum on the
MPC screen, 12 to 14 px for the legend and number boxes, which are not read while playing); the body has none of the
photo's wear and the housing has no worn rim; the real wordmark face is Boss's own rounded face, ours is Montserrat; the
real "BOSS" pad logo is a raised block mark with a light top edge, ours is a stamped crate and a heavy outlined wordmark
with a similar edge light; the lamp glows (the 2026-12-10 LED rule) where the real one is a pin-prick.

## The deck

The pedal's four knobs sit in one row, so the face is touch only (as Slicez) and the deck carries three Q-Link columns:
A REVERB (E.Level, Time, Mode, Pre EQ: what you play most), B GATE (Shape, Hold, Threshold, Snap), C SPACE (Pre-Delay,
Width, Lo Cut, Level). THE ENVELOPE picture is two film strips: one bound to Mode (Room .. Delay; the Gate frame is
clear) and one bound to Shape, enabled only while Mode is Gate. Time axes: the reverbs span 1.5 x their RT at noon
(Room 1.2 s, Hall 1 2.4 s, Hall 2 3.8 s, Plate 2.0 s), the gate shapes 400 ms. The level axis is 0 to -48 dB. The big key
is a second touch toggle of Effect On (the face pad is the first). No SYNC switch (no room: a fourth column is not
allowed): the Delay time is free.

## Reskin 2026-12-10 (0.1.1, skin only)

A second designer's pass over the 0.1.0 face, against the same photo and with Slicez (`plugins/Slicez`) as the quality
bar. No parameter, index, Q-Link or DSP change: `skins/Q-Links.json` is byte-identical to 0.1.0's, `src/` is untouched.

| Part | Real pedal (photo) | 0.1.0 | 0.1.1 |
|---|---|---|---|
| Place on the page | - | The housing touched the page top (y 4) | 12 px of air above it; pedal 334 x 580 at (34, 12) |
| Enclosure paint | Dark gunmetal, fine sparkle, lit edges, a darker right side | Flat gradient, a hard 1 px edge line | A lit height map (`relief`, `gun_slab`): rolled edges lit from the top left, a darker right and bottom, finer flake (bright and dark flecks, softened) |
| Upper housing | About 85 % of the body's width; the knobs overhang it in perspective | 85 %; the MODE knob stuck out past the housing | 88 %, so all four knobs and their print sit inside the panel; the panel is set into the rim (shadow line, light on its far edge) |
| Shoulders | The body's top edge is a lit roll in front of the housing's foot, a dark gap above it | A 2 px line | The body casts a shadow on the housing; lit top edge plus a soft shoulder band |
| Knobs | Cream cap, flat-ended black line, black knurled wall showing under the cap | Cap offset up-left on a round skirt, knurl too fine to read | Cap straight over the knob, the knurled wall under it as upright lit ridges (reads at 1x), flat-ended line; the deck's knobs are the same knob seen from above |
| MODE | Six detents, numbers in boxes, leaders | Angles guessed, boxes crowded against TIME | Detents 30 degrees apart (1 at eight o'clock .. 6 at one o'clock); 4 5 6 over the dial, 2 3 beside them with leaders down between the knobs, 1 under them |
| Panel print | Bold, wide grotesque | Barlow Semi Condensed | Montserrat Bold (OFL) at a narrower set width (`narrow`): 15 px labels with 20 px or more between neighbours, 12 px end marks, a 12 px legend box 7 px inside the panel's edges; nothing overlaps (the legend box used to touch S / L) |
| Jack legends | Bold, wide; thick arrows | Condensed | Montserrat Bold 21 px on the body, 19 px on the panel |
| Wordmark | The maker's own monoline face: squarish round bowls, a light small line over a very heavy one, slit counters | Montserrat (double-storey a, round bowls) | Our own letters drawn in code in that style (`glyph`, `wordmark_mask`): G, a, t, e, d, z as strokes on rounded-square bowls; "Gated" light, "Gatez" heavy with slit counters; GZ-2 in Jura Bold (OFL), thickened |
| Pad | Rubber with a raised lip; the logo stands proud of it | Flat pad, the logo as a grey outline | A lit moulding (`pad_art`): lip, a field set lower, our crate and GREASYCRATEZ raised with lit and shaded edges and lighter tops |
| Wear | Chips right of the wordmark, rubbed edges | None | A few small primer-grey chips right of the wordmark and on two edges, one rubbed housing corner (kept small: "not noisy") |
| THE ENVELOPE | - | REVERB and LEFT ECHO shared one legend colour | The delay's left echoes are cream, so the four legend swatches are four colours |
| EFFECT key | - | Bright pink frame and glow | The same key, the frame and glow toned down |
| BENT mascot | - | Eight thin bars over a slotted shell at 0.74: did not read at board size, and three traces ran through it | Redrawn bold at full size: a heavy beam, four fat spiked bars and two rails stabbing a snare's head, each spike in its own cut so the gold outline separates gate from drum, impact lines off the rim. One trace rerouted, one shortened into the gate's chain and one dropped, so nothing crosses it; the "stick the counter" and "fat filter cap" notes and the 10n cap moved clear (the fat-cap note used to touch the red BENT tag) |

What still differs from the photo, and why:
- The print is larger than the real print (15 px rule on the MPC screen), so labels stand over the knobs rather than
  half behind them, and the legend box is wider than the real one.
- The knobs are a little smaller than the photo's (46 px caps where the photo scales to about 53): the photo's knobs
  overhang the housing in perspective, ours stay on the panel.
- The upper housing is 88 % of the body's width (photo 85 %), for the same reason.
- The paint is darker and calmer than the sunlit photo (the house rule: satin, not loud), and the wear is a hint only.
- The wordmark's letters are ours, in the real mark's style: no letter is traced, and "a", "d", "t", "z" do not occur
  in the heavy line of the real mark, so they are our reading of that style.
- The pad's mark is twelve letters where the real one is four, so its letters are smaller and lighter in weight.
- The lamp glows (LED rule of 2026-12-10); the real one is a pin-prick.
- The MODE leaders are a reading of lines that are half hidden behind the knobs in the photo.

## Reviews

2026-12-10: five look-and-fix rounds against `briefs/Gatez-ref/compare.png` (body colour, wordmark size and position,
number boxes and legend box, arrows, cap geometry, pad logo, lamp and label placement). Not reviewed by a second agent yet.

2026-12-10, reskin (0.1.1): five more look-and-fix rounds against `compare.png` and `compare-crop.png` (paint and
relief; panel rows and chips; wordmark and mascot; jack legends and pad logo; panel print and key). The clean, framed
and BENT previews were opened after the last edit. Drawn by one agent; the central review is still to come.

2026-12-10, central review of 0.1.1, five points sent back and fixed (skin only): the panel labels set narrower
(E.LEVEL / PRE EQ / TIME now 21 and 29 px apart, were 8); the mode legend lifted 7 px inside the panel's edges with
12 px lettering; on BENT the cap's value moved beside it as "C9 470u", the delay RAM's designator moved clear of its
outline (top right, U2), and "wobble the clock" moved clear of Y1. Rebuilt; framed PEDAL, BENT and compare.png reopened.

## 3D face (0.2.0, 2026-12-18, skin only)

The same face, made 3D by the route of Slicez 0.2.0 with the butcher-block desk and margins of Prismz 0.1.1 (handbook
`pedal-3d-process.md`, `desk-and-margins.md`). The sections above still describe the layout and the spin; where they
speak of the 2D paint, relief and pad drawing, the Blender plate has replaced it.

- `tools/face_geom.py` positions, `face_paint.py` the flat print and the pad's height map, `render_pedal.py` the model
  (enamel box, lower control housing, four knurled knobs with cream caps, lamp dome, moulded pad, jack, pivot screws,
  thumbscrew). `tools/chassis/` holds the baked results; `build_all.py` never runs Blender.
- To bake again: `python tools/face_paint.py`, `python tools/desk_wood.py --out build/desk`, then
  `blender -b -P tools/render_pedal.py -- --desk` and `blender -b -P tools/render_pedal.py` (`--draft`, `--dry`,
  `--cpu` to iterate or when the GPU is busy).
- Film strips hold only the knobs' black lines, in the plate's perspective. The deck is the old one (same controls, same
  Q-Link columns, `Q-Links.json` identical), laid on the desk with 26 px of wood round it.
- Changed for the checks: deck value text 19 to 22 px; BENT's Chip keys have 48 px touch cells (same picture).
- Differs from 0.1.3: the knobs sit 11 px lower so they do not hide their labels.
- Checked offline only. Not installed, not seen on an MPC screen.
