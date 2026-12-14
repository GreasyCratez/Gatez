// gate_params.h - Gatez parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The real pedal's face, left to right: E.LEVEL, PRE EQ, TIME, MODE (1 Room, 2 and 3 Hall, 4 Plate, 5 Delay, 6 Gate),
// the CHECK lamp and the pedal switch. Everything after the switch is ours (on the deck). Knobs are 0..127 like the
// rest of the family.

#pragma once

namespace gzp {

enum P
{
    kLevel,                                     // output trim, +-12 dB. Parameter 0 is nudged by the host on load.
    // --- the pedal face ------------------------------------------------------------------------------------------
    kELevel,                                    // E.LEVEL: the reverb level (the dry sound always passes untouched)
    kPreEq,                                     // PRE EQ: a tilt on the reverb input, dark .. bright
    kTime,                                      // TIME: reverb time (gate time in Gate, delay time in Delay)
    kMode,                                      // MODE: Room, Hall 1, Hall 2, Plate, Delay, Gate
    kEffect,                                    // the pedal switch: effect on / off
    // --- ours, on the deck ----------------------------------------------------------------------------------------
    kShape,                                     // how the gate behaves in Gate mode: Gate, Nonlin, Reverse, Duck
    kHold,                                      // how much of the gate time stays flat before the fade
    kThresh,                                    // the level at which the dry sound opens the gate
    kSnap,                                      // how fast the gate closes (the cut)
    kPreDelay,                                  // 0..150 ms before the reverb starts
    kWidth,                                     // stereo width of the reverb, 0..200 %
    kLoCut,                                     // high-pass on the reverb, 20..600 Hz
    // --- BENT page: circuit bends, all inert while Bend is down ----------------------------------------------------------
    kBCrush, kBDrift, kBFeed, kBLeak, kBChatter, kBTilt, kBChip, kBend,
    kNumParams
};

}  // namespace gzp
