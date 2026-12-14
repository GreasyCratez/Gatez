# Gatez

A digital reverb for Akai MPC standalones with the 80s gated sound as its hero: Room, two Halls, Plate, a ping-pong
Delay and Gate, with four gate shapes (Gate, Nonlin, Reverse, Duck) on the deck. Modelled on the RV-2 Digital Reverb pedal
(a GreasyCratez recreation: our own code and our own face, no brand, logo or text of the original anywhere in the
plugin). It adds hold / threshold / snap for the gate, pre-delay, stereo width, a lo cut and a BENT page of circuit bends.

- uid `Gatz`, version 0.1.2, effect (stereo in / stereo out), BENT rev GC-68 (fuchsia board, a portcullis slamming down on
  a snare drum in the copper).
- Needs MPC OS 3.10.1 or later with External Plugin Support on (Preferences > Enhancements (Beta)). On the MPC Sample it
  runs as Knob FX (see below). Effects only: there is no MIDI in or out.
- **Status: built and tested offline 2026-12-10; not installed on any MPC; not heard on hardware.** 0.1.1 is a skin-only
  pass over 0.1.0 (the face, the deck's small print and the BENT mascot were redrawn; no parameter, Q-Link or sound
  change): built and tested offline, not installed, not seen on the MPC screen.
  0.1.2 (2026-12-13): the knobs follow a preset pick; built and checked offline 2026-12-14 (build_all clean, host_sim PASS, preset report PASS); no device test recorded for this version.

## Controls

The pedal's own (on the face, all touchable):

- **E.LEVEL** the reverb level. The dry sound always passes untouched (as on the pedal).
- **PRE EQ** a tilt on the reverb input: dark on the left, bright on the right.
- **TIME** the reverb time (0.2 to 3 s in Room, 0.4 to 6 s in Hall 1, 0.6 to 10 s in Hall 2, 0.3 to 6 s in Plate); the
  gate time in Gate (80 to 800 ms); the delay time in Delay (10 ms to 1 s). The value box says which.
- **MODE** 1 Room, 2 and 3 Hall (Hall 1, Hall 2), 4 Plate, 5 Delay, 6 Gate.
- **The pedal pad** (touch it, or the EFFECT key on the deck) turns the effect on and off; the CHECK lamp is lit when on
  (true bypass, bit-exact dry).

The deck (ours, not on the pedal): **SHAPE** how Gate mode behaves (Gate: opens while the dry is above THRESHOLD, holds,
fades, cuts; Nonlin: a transient fires a fixed burst that is flat and then cut; Reverse: a swell that rises and cuts;
Duck: the reverb is ducked by the dry and blooms after it); **HOLD** the flat share of the gate time; **THRESHOLD**
-54 to -6 dB; **SNAP** the length of the cut, 1 to 60 ms; **PRE-DELAY** 0 to 150 ms; **WIDTH** 0 to 200 % of the reverb's
stereo image; **LO CUT** 20 to 600 Hz on the reverb; **LEVEL** +-12 dB (parameter 0, unity at noon).

Pages: PEDAL (the pedal, the GATE DECK with its three Q-Link columns, THE ENVELOPE picture, a TIME readout and the
EFFECT key), BENT.

| Q-Link column | Controls (top to bottom) |
|---|---|
| A REVERB | E.Level, Time, Mode, Pre EQ |
| B GATE | Shape, Hold, Threshold, Snap |
| C SPACE | Pre-Delay, Width, Lo Cut, Level |
| BENT left | Feed, Tilt, Chatter, Drift |
| BENT right | Crush, Leak, Chip, Bend |

The face is touch only (no Q-Links on it); every face control also lives on the deck.

## BENT

Bend toggle down = the stock pedal, bit-identical. Up: **Feed** a bodge cap on the RAM's loop (the tail grows and
saturates), **Tilt** a fat cap in the filter bank (the wet goes dark), **Chatter** a stuck bit on the gate counter (the
gate chatters), **Drift** a pot on the clock (the delay lines wander), **Crush** kapton over the DAC's low bits, **Leak**
a resistor across the VCA (the gate never shuts, hiss leaks in), **Chip** the counter's firmware: Stock / Flip (the gate
inverts) / Dice (a random gate length per hit).

## Programs

Init (Hall 1 at classic settings, engaged), Small Booth, Wooden Hall, Cathedral Wash, Bright Plate, Slapback Pong,
Dotted Pong, Snare Gate, Nonlinear Burst, Reverse Swell, Duck Bloom, Long Gate Crash, Wide Void, and four bent ones:
Bent: Crushed Hall, Bent: Leaky Gate, Bent: Stuck Counter, Bent: Backwards Counter.

## MPC Sample (Knob FX)

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Time | Pre EQ |
| 2 | Mode | Shape |
| 3 | E.Level | Hold |

Program 0 on the MPC Sample: Hall 1, engaged, E.Level at noon, Time noon (about 1.6 s), pre-delay 12 ms. It is a working
reverb with no touch. Mode on a knob reaches Gate; the gate then runs with program 0's threshold, snap and width
(everything else stays at program 0 on that device), and Shape / Hold are on the SHIFT knobs.

## Measured (offline, 48 kHz)

- RT60 at TIME noon (Schroeder, extrapolated from the -5 to -35 dB slope): Room 0.69 s (set 0.78), Hall 1 1.37 s (1.57),
  Hall 2 2.14 s (2.48), Plate 1.19 s (1.36): about 12 % short of the set time, because of the damping in the loop.
- Gate mode, TIME 70 (gate time 285 ms), hit = an 8 ms noise burst: Nonlin holds the reverb within -8 dB of its peak
  for 264 ms and closes (-20 to -40 dB) in about 2 ms; Gate holds 338 ms; half a second after the hit the room is silent.
- Delay: the first echo lands left at T, the second right at 2T (ping-pong).
- Default level against bypass +0.1 dB on the test saw; every program between -0.3 and +2.2 dB on pluck and pad.
- CPU: about 0.5 to 0.7 % of real time on this PC for Hall 2, Gate and Delay (the PC number; the MPC is slower:
  not measured there).
- Memory: about 1.8 MB per instance (fixed buffers sized in the constructor for up to 96 kHz).

## What is ours, what is not implemented

- The reverb algorithm (8-line feedback delay network with a Householder matrix, 3 allpass diffusers a side, per-line
  damping, slowly modulated lines) is our own work from published textbook methods; the RV-2's real algorithm is not
  known and not copied. Room sizes, reverb-time ranges and the delay range are our reading (the maker's page gives the
  ranges 0.2 to 10 s only in outline).
- The four gate shapes, the Nonlin burst, the plateau flattening (the gate undoes the reverb's own decay while open) are
  our reading of the "gated" and "nonlinear" sounds of 80s rack reverbs.
- The gate follows the dry signal (threshold), not MIDI, and the MPC gives effects no MIDI.
- No tempo sync on the Delay time (a free 10 ms to 1 s). Delay and reverb tails are not tempo aware.
- Not heard on hardware; CPU on the MPC not measured.

## Build

`python tools/build_all.py` (DSP tests, native + arm32 + arm64 build, skin, validator, host_sim, zip). Look at
`docs/skin-preview/*.png`. See `docs/DESIGN.md` for the face study.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Barlow Semi Condensed, Barlow Black Italic,
Montserrat, Jura and Sedgwick Ave (OFL) are used for the skin art (licences in tools/fonts); the wordmark's letters are
drawn in code.

## Changes

* **0.1.3** (2026-12-14): Skin only: the pedal pad now carries the Greasy.wtf mark in place of the old crate icon and GREASYCRATEZ lettering. No parameter, Q-Link or sound change.
* **0.1.2** (2026-12-13): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.1** (2026-12-10): Skin only: the face, the deck's small print and the BENT mascot redrawn. No parameter, Q-Link or sound change.
* **0.1.0** (2026-12-10): First build.
