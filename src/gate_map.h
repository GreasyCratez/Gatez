// gate_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "gate_engine.h"
#include "gate_params.h"

#include <cmath>
#include <initializer_list>

namespace gzp {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1).
constexpr float kDef[kNumParams] = {
    64,                       // Level: 0 dB
    64, 64, 64, 1, 1,         // E.Level noon, Pre EQ flat, Time noon, Mode Hall 1, Effect on
    0, 100, 60, 40, 10, 64, 10,   // Shape Gate, Hold, Threshold, Snap, Pre-delay ~12 ms, Width 100 %, Lo Cut ~26 Hz
    0, 0, 0, 0, 0, 0, 0, 0,   // BENT
};

inline gtz::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    gtz::Settings s;
    s.level = v[kLevel]; s.eLevel = v[kELevel]; s.preEq = v[kPreEq]; s.time = v[kTime];
    s.mode = std::clamp(i(kMode), 0, gtz::kNumModes - 1);
    s.effect = b(kEffect);
    s.shape = std::clamp(i(kShape), 0, gtz::kNumShapes - 1);
    s.hold = v[kHold]; s.thresh = v[kThresh]; s.snap = v[kSnap]; s.preDelay = v[kPreDelay]; s.width = v[kWidth]; s.loCut = v[kLoCut];
    s.bend = b(kBend);
    s.bCrush = v[kBCrush]; s.bDrift = v[kBDrift]; s.bFeed = v[kBFeed]; s.bLeak = v[kBLeak]; s.bChatter = v[kBChatter]; s.bTilt = v[kBTilt];
    s.bChip = std::clamp(i(kBChip), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Factory programs, each built around a different mode or shape. The last four carry bends.
// Mode: 0 Room, 1 Hall 1, 2 Hall 2, 3 Plate, 4 Delay, 5 Gate. Shape: 0 Gate, 1 Nonlin, 2 Reverse, 3 Duck.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Small Booth", { { kMode, 0 }, { kTime, 34 }, { kELevel, 62 }, { kPreDelay, 0 } } },
        { "Wooden Hall", { { kMode, 1 }, { kTime, 84 }, { kELevel, 56 }, { kPreDelay, 14 } } },
        { "Cathedral Wash", { { kMode, 2 }, { kTime, 112 }, { kELevel, 48 }, { kPreEq, 40 }, { kLoCut, 30 }, { kPreDelay, 24 } } },
        { "Bright Plate", { { kMode, 3 }, { kTime, 70 }, { kELevel, 58 }, { kPreEq, 100 }, { kLoCut, 24 } } },
        { "Slapback Pong", { { kMode, 4 }, { kTime, 62 }, { kELevel, 56 }, { kPreEq, 54 } } },
        { "Dotted Pong", { { kMode, 4 }, { kTime, 84 }, { kELevel, 52 }, { kWidth, 110 } } },
        { "Snare Gate", { { kMode, 5 }, { kShape, 0 }, { kTime, 50 }, { kELevel, 92 }, { kThresh, 70 }, { kHold, 110 }, { kSnap, 24 }, { kPreEq, 80 } } },
        { "Nonlinear Burst", { { kMode, 5 }, { kShape, 1 }, { kTime, 70 }, { kELevel, 84 }, { kThresh, 66 }, { kHold, 120 }, { kSnap, 10 }, { kPreEq, 84 } } },
        { "Reverse Swell", { { kMode, 5 }, { kShape, 2 }, { kTime, 76 }, { kELevel, 86 }, { kThresh, 64 }, { kHold, 127 }, { kSnap, 34 } } },
        { "Duck Bloom", { { kMode, 5 }, { kShape, 3 }, { kTime, 92 }, { kELevel, 80 }, { kThresh, 56 }, { kHold, 110 }, { kSnap, 20 } } },
        { "Long Gate Crash", { { kMode, 5 }, { kShape, 0 }, { kTime, 104 }, { kELevel, 84 }, { kThresh, 74 }, { kHold, 70 }, { kSnap, 70 }, { kWidth, 120 } } },
        { "Wide Void", { { kMode, 2 }, { kTime, 100 }, { kELevel, 50 }, { kWidth, 127 }, { kPreEq, 56 }, { kPreDelay, 40 }, { kLoCut, 40 } } },
        { "Bent: Crushed Hall", { { kBend, 1 }, { kBCrush, 80 }, { kBTilt, 40 }, { kMode, 1 }, { kTime, 90 }, { kELevel, 58 } } },
        { "Bent: Leaky Gate", { { kBend, 1 }, { kBLeak, 70 }, { kBChatter, 40 }, { kMode, 5 }, { kShape, 0 }, { kTime, 60 }, { kELevel, 88 }, { kThresh, 70 }, { kHold, 100 }, { kSnap, 24 } } },
        { "Bent: Stuck Counter", { { kBend, 1 }, { kBChatter, 80 }, { kBChip, 2 }, { kMode, 5 }, { kShape, 1 }, { kTime, 70 }, { kELevel, 90 }, { kThresh, 68 }, { kHold, 110 }, { kSnap, 12 } } },
        { "Bent: Backwards Counter", { { kBend, 1 }, { kBChip, 1 }, { kBDrift, 60 }, { kBFeed, 40 }, { kMode, 5 }, { kShape, 0 }, { kTime, 66 }, { kELevel, 80 }, { kThresh, 70 }, { kHold, 100 }, { kSnap, 24 } } },
    };
    return p;
}

}  // namespace gzp
