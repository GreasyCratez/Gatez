// gate_engine.h - Gatez DSP: a stereo digital reverb with the 80s gated shapes, modelled on the behaviour of the
// RV-2 Digital Reverb pedal (Room, Hall x2, Plate, Delay, Gate) plus the "nonlinear" gated programs of the rack units.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (per sample):
//   in -> pre-delay -> PRE EQ (a tilt: dark .. bright) -> 3 allpass diffusers per side
//      -> 8-line feedback delay network (Householder matrix, per-line damping, slowly modulated lines), the line
//         lengths set by MODE (Room short .. Hall 2 long), the feedback gains by TIME (RT60 in seconds)
//      -> WIDTH (mid / side) -> LO CUT -> GATE (Gate mode only: the shape of the burst) -> E.LEVEL
//   Delay mode skips the network: a stereo ping-pong delay (TIME = 10 ms .. 1 s) feeds the same WIDTH / LO CUT / E.LEVEL.
//   out = dry + wet, then the output trim (LEVEL), then the pedal switch (crossfaded; bit-exact dry once it is off).
// The GATE section: an envelope follower on the dry signal fires it. Four shapes in Gate mode:
//   Gate     open while the input is above THRESHOLD, then HOLD of the gate time flat, a gentle fade, then the cut
//   Nonlin   a transient fires a burst of fixed length, flat and then cut, whatever the input does after
//   Reverse  a transient fires a swell that rises for the gate time and then cuts
//   Duck     the reverb is ducked by the dry sound and blooms back over the gate time
// BENT: six bends + a gate-counter chip, all gated by the Bend master, with their own random generator, so the stock
// path is bit-identical while Bend is Off (and with Bend On and every bend at zero).
//
// Realtime: nothing is allocated in process(); the buffers are sized once in the constructor for up to 96 kHz.
// No transcendental functions per sample: pow / exp / tan are per 16-sample control block or on a change.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace gtz {

constexpr float kPi = 3.14159265358979f;
constexpr int kBlk = 16;
constexpr int kLines = 8;
constexpr int kLineLen = 1 << 14;          // 16384: Hall 2's longest line at 96 kHz is about 12300
constexpr int kLineMask = kLineLen - 1;
constexpr int kDlyLen = 1 << 17;           // 131072: 1 s at 96 kHz, plus the pre-delay
constexpr int kDlyMask = kDlyLen - 1;
constexpr int kAp = 3;
constexpr int kApLen = 1 << 10;
constexpr int kApMask = kApLen - 1;

enum Mode { kRoom, kHall1, kHall2, kPlate, kDelay, kGate, kNumModes };
enum Shape { kShGate, kShNonlin, kShReverse, kShDuck, kNumShapes };

inline float clamp127(float v) { return v < 0.0f ? 0.0f : (v > 127.0f ? 127.0f : v); }
inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

// --- parameter maps (shared by the plugin's value text and the tests) -------------------------------------------------
inline float levelDb(float v) { v = clamp127(v); return v <= 64.0f ? (v - 64.0f) / 64.0f * 12.0f : (v - 64.0f) / 63.0f * 12.0f; }
inline float levelGain(float v) { return std::pow(10.0f, levelDb(v) / 20.0f); }
inline float wetGain(float e) { const float u = clamp127(e) / 127.0f; return 1.45f * u * u; }              // E.LEVEL: 0 .. +3 dB
inline float tiltAmt(float v) { return (clamp127(v) - 64.0f) / 64.0f; }                                   // -1 dark .. +1 bright
inline float rtSeconds(int mode, float t)                                                                  // TIME in the reverb modes
{
    static const float lo[4] = { 0.2f, 0.4f, 0.6f, 0.3f }, hi[4] = { 3.0f, 6.0f, 10.0f, 6.0f };
    const int m = std::clamp(mode, 0, 3);
    return lo[m] * std::pow(hi[m] / lo[m], clamp127(t) / 127.0f);
}
inline float gateMs(float t) { return 80.0f * std::pow(10.0f, clamp127(t) / 127.0f); }                     // Gate mode: 80 .. 800 ms
inline float delayMs(float t) { return 10.0f * std::pow(100.0f, clamp127(t) / 127.0f); }                   // Delay mode: 10 ms .. 1 s
inline float holdFrac(float h) { return 0.10f + 0.90f * clamp127(h) / 127.0f; }                            // flat share of the gate time
inline float threshDb(float v) { return -54.0f + 48.0f * clamp127(v) / 127.0f; }
inline float snapMs(float v) { return std::pow(60.0f, clamp127(v) / 127.0f); }                             // 1 .. 60 ms
inline float preDelayMs(float v) { return 150.0f * clamp127(v) / 127.0f; }
inline float widthAmt(float v) { return 2.0f * clamp127(v) / 127.0f; }
inline float loCutHz(float v) { return 20.0f * std::pow(30.0f, clamp127(v) / 127.0f); }
inline const char* modeName(int i) { static const char* n[kNumModes] = { "Room", "Hall 1", "Hall 2", "Plate", "Delay", "Gate" }; return n[std::clamp(i, 0, kNumModes - 1)]; }
inline const char* shapeName(int i) { static const char* n[kNumShapes] = { "Gate", "Nonlin", "Reverse", "Duck" }; return n[std::clamp(i, 0, kNumShapes - 1)]; }

struct Settings
{
    float level = 64.0f, eLevel = 64.0f, preEq = 64.0f, time = 64.0f;
    int mode = kHall1;
    bool effect = true;
    int shape = kShGate;
    float hold = 100.0f, thresh = 60.0f, snap = 40.0f, preDelay = 0.0f, width = 64.0f, loCut = 0.0f;
    bool bend = false;
    float bCrush = 0.0f, bDrift = 0.0f, bFeed = 0.0f, bLeak = 0.0f, bChatter = 0.0f, bTilt = 0.0f;
    int bChip = 0;
};

struct Ramp
{
    float v = 0.0f, tgt = 0.0f, step = 0.0f;
    int n = 0;
    void snap(float x) { v = tgt = x; step = 0.0f; n = 0; }
    void to(float x, int samples)
    {
        if (x == tgt) return;
        tgt = x;
        if (samples < 1) { v = x; n = 0; return; }
        step = (x - v) / (float)samples; n = samples;
    }
    float tick() { if (n > 0) { v += step; if (--n == 0) v = tgt; } return v; }
};

class Engine
{
public:
    Engine()
        : lines_((size_t)kLines * kLineLen, 0.0f), dly_(2 * (size_t)kDlyLen, 0.0f), pd_(2 * (size_t)kDlyLen, 0.0f),
          ap_((size_t)2 * kAp * kApLen, 0.0f)
    {
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = fs > 8000.0f ? (fs > 96000.0f ? 96000.0f : fs) : 48000.0f;
        clearBuffers();
        wp_ = 0; dw_ = 0; pw_ = 0;
        for (int i = 0; i < 2 * kAp; ++i) apW_[i] = 0;
        reset();
        cacheMode_ = -1; cacheKey_ = -1.0f;
    }

    void reset()
    {
        clearBuffers();
        lpIn_[0] = lpIn_[1] = 0.0f;
        for (int i = 0; i < kLines; ++i) { damp_[i] = 0.0f; }
        hpS_[0] = hpS_[1] = hpX_[0] = hpX_[1] = 0.0f;
        tiltS_[0] = tiltS_[1] = 0.0f;
        dlyLp_[0] = dlyLp_[1] = 0.0f;
        env_ = 0.0f; armed_ = true; sinceTrig_ = 1 << 30; tGate_ = 1 << 30; gate_ = 0.0f; duck_ = 0.0f;
        killScale_ = 1.0f; closedRun_ = 0; pdCur_ = pdTgt_;
        dlyCur_ = dlyTgt_;
        crushHold_[0] = crushHold_[1] = 0.0f; crushCnt_ = 0;
        first_ = true;
    }

    void set(const Settings& s)
    {
        s_ = s;
        s_.mode = std::clamp(s_.mode, 0, kNumModes - 1);
        s_.shape = std::clamp(s_.shape, 0, kNumShapes - 1);
    }

    // ---- processing ------------------------------------------------------------------------------------------------
    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const float lvl = levelGain(s_.level);
        if (first_)
        {
            engage_.snap(s_.effect ? 1.0f : 0.0f);
            lvl_.snap(lvl);
            wetGn_.snap(wetGain(s_.eLevel));
            modeGain_.snap(1.0f);
            curMode_ = s_.mode;
            first_ = false;
        }
        for (int off = 0; off < n; off += kBlk)
        {
            const int m = std::min(kBlk, n - off);
            control();
            engage_.to(s_.effect ? 1.0f : 0.0f, (int)(0.004f * fs_));
            lvl_.to(lvl, (int)(0.010f * fs_));
            wetGn_.to(wetGain(s_.eLevel), (int)(0.010f * fs_));
            for (int i = 0; i < m; ++i)
                tick(inL[off + i], inR[off + i], outL[off + i], outR[off + i]);
        }
    }

private:
    // ---- control rate ----------------------------------------------------------------------------------------------
    void clearBuffers()
    {
        std::fill(lines_.begin(), lines_.end(), 0.0f);
        std::fill(dly_.begin(), dly_.end(), 0.0f);
        std::fill(pd_.begin(), pd_.end(), 0.0f);
        std::fill(ap_.begin(), ap_.end(), 0.0f);
    }

    static const int* baseLens()
    {
        static const int l[kLines] = { 1031, 1327, 1523, 1801, 2053, 2399, 2719, 3067 };   // at 48 kHz, scaled by mode
        return l;
    }

    void control()
    {
        // a mode change fades the wet out, swaps the network while it is silent, fades back in (no clicks, no stale tail)
        if (s_.mode != curMode_)
        {
            modeGain_.to(0.0f, (int)(0.006f * fs_));
            if (modeGain_.n == 0 && modeGain_.v <= 0.0f)
            {
                curMode_ = s_.mode;
                clearBuffers();
                std::fill(damp_, damp_ + kLines, 0.0f);
                cacheMode_ = -1;
                gate_ = 0.0f; duck_ = 0.0f; tGate_ = 1 << 30;
                modeGain_.to(1.0f, (int)(0.008f * fs_));
            }
        }
        else modeGain_.to(1.0f, (int)(0.008f * fs_));

        const int mode = curMode_;
        const float key = s_.time + 1000.0f * (float)mode + 7919.0f * (s_.bend ? s_.bFeed : 0.0f);
        if (mode != cacheMode_)
        {
            static const float scale[kNumModes] = { 0.62f, 1.30f, 2.00f, 1.00f, 1.0f, 0.70f };
            static const float dampHz[kNumModes] = { 5200.0f, 4200.0f, 3300.0f, 9500.0f, 6000.0f, 8500.0f };
            static const float modDepth[kNumModes] = { 1.5f, 5.0f, 7.0f, 3.5f, 0.0f, 2.0f };
            const float sr = fs_ / 48000.0f;
            for (int i = 0; i < kLines; ++i)
            {
                int len = (int)(baseLens()[i] * scale[mode] * sr);
                len = std::clamp(len, 64, kLineLen - 64);
                len_[i] = (float)len;
            }
            damp_c_ = 1.0f - std::exp(-2.0f * kPi * dampHz[mode] / fs_);
            depth_ = modDepth[mode] * sr;
            cacheMode_ = mode; cacheKey_ = -1.0f;
        }
        if (key != cacheKey_)
        {
            float rt;
            if (mode == kGate) rt = 0.4f + gateMs(s_.time) * 0.004f;
            else if (mode == kDelay) rt = 1.0f;
            else rt = rtSeconds(mode, s_.time);
            const float fb = s_.bend ? s_.bFeed / 127.0f : 0.0f;
            for (int i = 0; i < kLines; ++i)
            {
                float g = std::pow(10.0f, -3.0f * len_[i] / (fs_ * rt));
                if (fb > 0.0f) g = std::min(g * (1.0f + 0.10f * fb), 1.04f);
                gain_[i] = g;
            }
            cacheKey_ = key;
        }
        // pre-delay, tilt, hi-pass, delay time
        pdTgt_ = preDelayMs(s_.preDelay) * 0.001f * fs_;
        const float t = tiltAmt(s_.preEq);
        gl_ = 1.0f - 0.55f * t; gh_ = 1.0f + 0.55f * t;
        tiltA_ = 1.0f - std::exp(-2.0f * kPi * 1500.0f / fs_);
        hpA_ = std::exp(-2.0f * kPi * loCutHz(s_.loCut) / fs_);
        dlyTgt_ = delayMs(s_.time) * 0.001f * fs_;
        wid_ = widthAmt(s_.width);
        // the gate
        gateSamp_ = gateMs(s_.time) * 0.001f * fs_;
        compRate_ = 1.0f * 6.91f / ((0.4f + gateMs(s_.time) * 0.004f) * fs_);   // makes the plateau flat: undoes the whole of of the reverb's own decay
        thr_ = std::pow(10.0f, threshDb(s_.thresh) / 20.0f);
        snapSamp_ = std::max(8.0f, snapMs(s_.snap) * 0.001f * fs_);
        holdF_ = holdFrac(s_.hold);
        envA_ = 1.0f - std::exp(-1.0f / (0.001f * fs_));
        envR_ = 1.0f - std::exp(-1.0f / (0.025f * fs_));
        gateSm_ = 1.0f - std::exp(-1.0f / (0.0003f * fs_));
        duckRel_ = 1.0f - std::exp(-1.0f / (std::max(0.02f, gateMs(s_.time) * 0.0004f) * fs_));
        duckAtt_ = 1.0f - std::exp(-1.0f / (std::max(0.001f, snapMs(s_.snap) * 0.001f) * fs_));
        // bends
        const bool b = s_.bend;
        crush_ = b ? s_.bCrush / 127.0f : 0.0f;
        drift_ = b ? s_.bDrift / 127.0f : 0.0f;
        leak_ = b ? s_.bLeak / 127.0f : 0.0f;
        chatter_ = b ? s_.bChatter / 127.0f : 0.0f;
        btilt_ = b ? s_.bTilt / 127.0f : 0.0f;
        feedB_ = b ? s_.bFeed / 127.0f : 0.0f;
        chip_ = b ? s_.bChip : 0;
        if (btilt_ > 0.0f) btA_ = 1.0f - std::exp(-2.0f * kPi * (12000.0f * std::pow(0.1f, btilt_)) / fs_);
        // while a closed gate has nothing to say, let the network's tail die quickly
        killScale_ = (mode == kGate && closedRun_ > (int)(0.004f * fs_) && s_.shape != kShDuck) ? 0.80f : 1.0f;
    }

    // ---- helpers ---------------------------------------------------------------------------------------------------
    inline float rng()
    {
        rngS_ ^= rngS_ << 13; rngS_ ^= rngS_ >> 17; rngS_ ^= rngS_ << 5;
        return (float)(rngS_ & 0xFFFFFF) / 16777216.0f;
    }

    inline float readLine(int li, float delay) const
    {
        const float* b = &lines_[(size_t)li * kLineLen];
        const float pos = (float)wp_ - delay;
        const int i0 = (int)std::floor(pos);
        const float fr = pos - (float)i0;
        return b[i0 & kLineMask] * (1.0f - fr) + b[(i0 + 1) & kLineMask] * fr;
    }

    inline float readBuf(const float* b, int w, float delay) const
    {
        const float pos = (float)w - delay;
        const int i0 = (int)std::floor(pos);
        const float fr = pos - (float)i0;
        return b[i0 & kDlyMask] * (1.0f - fr) + b[(i0 + 1) & kDlyMask] * fr;
    }

    inline float allpass(int idx, int len, float x, float g)
    {
        float* b = &ap_[(size_t)idx * kApLen];
        const int r = (apW_[idx] - len) & kApMask;
        const float d = b[r];
        const float v = x + g * d;
        b[apW_[idx] & kApMask] = v;
        apW_[idx] = (apW_[idx] + 1) & kApMask;
        return d - g * v;
    }

    // ---- one sample ------------------------------------------------------------------------------------------------
    void tick(float xl, float xr, float& oL, float& oR)
    {
        const float e = engage_.tick();
        const float lg = lvl_.tick();
        const float wg = wetGn_.tick() * modeGain_.tick();
        const float inM = 0.5f * (xl + xr);
        const int mode = curMode_;

        // --- the detector (always follows the dry, so the gate is ready the moment Gate mode is chosen)
        const float a = std::fabs(inM);
        env_ += (a > env_ ? envA_ : envR_) * (a - env_);
        if (env_ < thr_ * 0.5f) armed_ = true;
        ++sinceTrig_;
        bool trig = false;
        if (armed_ && env_ >= thr_ && sinceTrig_ > (int)(0.03f * fs_)) { trig = true; armed_ = false; sinceTrig_ = 0; }

        float wl = 0.0f, wr = 0.0f;
        if (e > 0.0f || engage_.tgt > 0.0f)
        {
            // pre-delay, then the tilt
            const int pw = pw_;
            pd_[(size_t)(pw & kDlyMask)] = xl; pd_[(size_t)kDlyLen + (size_t)(pw & kDlyMask)] = xr;
            pdCur_ += 0.0015f * (pdTgt_ - pdCur_);
            float pl = xl, pr = xr;
            if (pdCur_ > 0.5f && mode != kDelay)
            {
                pl = readBuf(pd_.data(), pw, pdCur_); pr = readBuf(pd_.data() + kDlyLen, pw, pdCur_);
            }
            pw_ = (pw + 1) & kDlyMask;
            tiltS_[0] += tiltA_ * (pl - tiltS_[0]); tiltS_[1] += tiltA_ * (pr - tiltS_[1]);
            const float tl = tiltS_[0] * gl_ + (pl - tiltS_[0]) * gh_;
            const float tr = tiltS_[1] * gl_ + (pr - tiltS_[1]) * gh_;
            float leakIn = 0.0f;
            if (leak_ > 0.0f) leakIn = leak_ * 0.5f * (rng() - 0.5f);   // the VCA's bridge leaks hiss into the input

            if (mode == kDelay)
            {
                dlyCur_ += 0.0006f * (dlyTgt_ - dlyCur_);
                const int w = dw_;
                float* bl = dly_.data(); float* br = dly_.data() + kDlyLen;
                const float rl = readBuf(bl, w, dlyCur_), rr = readBuf(br, w, dlyCur_);
                dlyLp_[0] += 0.45f * (rl - dlyLp_[0]); dlyLp_[1] += 0.45f * (rr - dlyLp_[1]);
                const float fbk = 0.46f * (1.0f + 0.45f * feedB_);
                bl[w & kDlyMask] = 0.5f * (tl + tr) + leakIn + fbk * dlyLp_[1];
                br[w & kDlyMask] = fbk * dlyLp_[0];
                dw_ = (w + 1) & kDlyMask;
                wl = rl; wr = rr;
            }
            else
            {
                // diffusion
                float dl = allpass(0, 113, tl + leakIn, 0.62f); dl = allpass(1, 337, dl, 0.62f); dl = allpass(2, 461, dl, 0.55f);
                float dr = allpass(3, 151, tr + leakIn, 0.62f); dr = allpass(4, 307, dr, 0.62f); dr = allpass(5, 503, dr, 0.55f);
                // the network
                float d[kLines];
                float sum = 0.0f;
                for (int i = 0; i < kLines; ++i)
                {
                    lfo_[i] += lfoInc_[i];
                    if (lfo_[i] >= 1.0f) lfo_[i] -= 1.0f;
                    const float tri = 4.0f * std::fabs(lfo_[i] - 0.5f) - 1.0f;
                    float md = depth_ * (1.0f + 6.0f * drift_) * tri;
                    d[i] = readLine(i, len_[i] + md + (depth_ > 0.0f || drift_ > 0.0f ? 2.0f : 0.0f));
                    damp_[i] += damp_c_ * (d[i] - damp_[i]);
                    d[i] = damp_[i];
                    sum += d[i];
                }
                sum *= 0.25f;
                for (int i = 0; i < kLines; ++i)
                {
                    float f = (d[i] - sum) * gain_[i] * killScale_;
                    if (feedB_ > 0.0f) f = f / (1.0f + 0.35f * std::fabs(f));   // the bodge cap: the loop saturates instead of exploding
                    const float inj = (i & 1) ? dr : dl;
                    const float sg = (i & 2) ? -1.0f : 1.0f;
                    lines_[(size_t)i * kLineLen + (size_t)(wp_ & kLineMask)] = f + 0.34f * sg * inj;
                }
                wp_ = (wp_ + 1) & kLineMask;
                wl = (d[0] - d[2] + d[4] - d[6]) * 0.5f;
                wr = (d[1] - d[3] + d[5] - d[7]) * 0.5f;
            }

            // width (mid / side), then the lo cut
            const float mid = 0.5f * (wl + wr), side = 0.5f * (wl - wr) * wid_;
            wl = mid + side; wr = mid - side;
            { const float y = wl - hpX_[0] + hpA_ * hpS_[0]; hpX_[0] = wl; hpS_[0] = y; wl = y; }
            { const float y = wr - hpX_[1] + hpA_ * hpS_[1]; hpX_[1] = wr; hpS_[1] = y; wr = y; }

            // --- the gate
            float g = 1.0f;
            if (mode == kGate)
            {
                g = gateStep(trig);
                closedRun_ = g < 0.02f ? std::min(closedRun_ + 1, 1 << 20) : 0;
            }
            else closedRun_ = 0;
            wl *= g; wr *= g;

            // --- BENT on the wet
            if (btilt_ > 0.0f) { btS_[0] += btA_ * (wl - btS_[0]); btS_[1] += btA_ * (wr - btS_[1]); wl = btS_[0]; wr = btS_[1]; }
            if (crush_ > 0.0f)
            {
                const int hold = 1 + (int)(crush_ * 5.0f);
                if (++crushCnt_ >= hold) { crushCnt_ = 0; crushHold_[0] = wl; crushHold_[1] = wr; }
                const float lv = std::pow(2.0f, 15.0f - 11.0f * crush_);
                wl = std::round(crushHold_[0] * lv) / lv; wr = std::round(crushHold_[1] * lv) / lv;
            }
            wl *= wg; wr *= wg;
        }
        else { wl = wr = 0.0f; }

        if (e <= 0.0f && engage_.n == 0) { oL = xl; oR = xr; return; }
        const float pl = (xl + wl) * lg, pr = (xr + wr) * lg;
        oL = xl * (1.0f - e) + pl * e;
        oR = xr * (1.0f - e) + pr * e;
    }

    // the gate gain for this sample (smoothed): 0 closed .. 1 open
    float gateStep(bool trig)
    {
        const float T = gateSamp_;
        float target = 0.0f;
        const int shape = s_.shape;
        if (shape == kShDuck)
        {
            const float want = env_ >= thr_ ? 1.0f : 0.0f;
            duck_ += (want > duck_ ? duckAtt_ : duckRel_) * (want - duck_);
            const float depth = 0.5f + 0.5f * (holdF_ - 0.1f) / 0.9f;
            target = 1.0f - depth * duck_;
        }
        else
        {
            if (shape == kShGate) { if (env_ >= thr_ * 0.7f) tGate_ = 0; else if (tGate_ < (1 << 30)) ++tGate_; }
            else { if (trig) tGate_ = 0; else if (tGate_ < (1 << 30)) ++tGate_; }
            if (trig && chip_ == 2) diceK_ = 0.35f + 1.3f * rng();
            const float k = chip_ == 2 ? diceK_ : 1.0f;
            const float Tg = T * k;
            const float th = Tg * holdF_;
            const float snap = std::min(snapSamp_, Tg * 0.5f);
            const float tc = std::max(th, Tg - snap);
            const float t = (float)tGate_;
            if (shape == kShReverse)
            {
                const float Tr = std::max(th, 1.0f);
                if (t < Tr) { const float u = t / Tr; target = u * u; }
                else if (t < Tr + snap) target = 1.0f - (t - Tr) / snap;
                else target = 0.0f;
            }
            else
            {
                if (t < th) target = 1.0f;
                else if (t < tc) target = 1.0f - 0.6f * (t - th) / std::max(1.0f, tc - th);
                else if (t < tc + snap) target = 0.4f * (1.0f - (t - tc) / snap);
                else target = 0.0f;
                if (tc <= th) { if (t < th) target = 1.0f; else if (t < th + snap) target = 1.0f - (t - th) / snap; else target = 0.0f; }
            }
            if (shape != kShReverse) target *= std::min(4.0f, std::exp(compRate_ * std::min(t, tc)));
            if (chip_ == 1) target = 1.0f - target;                           // the counter counts backwards: the gate flips
        }
        if (leak_ > 0.0f) target = std::max(target, 0.6f * leak_);            // the VCA never shuts all the way
        if (chatter_ > 0.0f)
        {
            if (--chatCnt_ <= 0) { chatCnt_ = (int)((0.004f + 0.03f * rng()) * fs_); chatOn_ = rng() < chatter_ ? 0.0f : 1.0f; }
            target *= 1.0f - chatter_ * (1.0f - chatOn_);                     // a stuck bit makes the gate chatter
        }
        gate_ += gateSm_ * (target - gate_);
        return gate_;
    }

public:
    void seed(uint32_t s) { rngS_ = s ? s : 2463534242u; }

private:
    Settings s_;
    float fs_ = 48000.0f;
    std::vector<float> lines_, dly_, pd_, ap_;
    int wp_ = 0, dw_ = 0, pw_ = 0;
    int apW_[2 * kAp] = {};
    float len_[kLines] = {}, gain_[kLines] = {}, damp_[kLines] = {};
    float lfo_[kLines] = { 0.0f, 0.13f, 0.27f, 0.41f, 0.55f, 0.69f, 0.83f, 0.97f };
    float lfoInc_[kLines] = { 0.00001f, 0.000013f, 0.000017f, 0.000011f, 0.000014f, 0.000019f, 0.000012f, 0.000016f };
    float damp_c_ = 0.3f, depth_ = 0.0f;
    float lpIn_[2] = {}, tiltS_[2] = {}, hpS_[2] = {}, hpX_[2] = {}, dlyLp_[2] = {}, btS_[2] = {};
    float gl_ = 1.0f, gh_ = 1.0f, tiltA_ = 0.1f, hpA_ = 0.99f, wid_ = 1.0f, btA_ = 0.5f;
    float pdCur_ = 0.0f, pdTgt_ = 0.0f, dlyCur_ = 4800.0f, dlyTgt_ = 4800.0f;
    float compRate_ = 0.0f, gateSamp_ = 9600.0f, thr_ = 0.03f, snapSamp_ = 200.0f, holdF_ = 0.9f;
    float envA_ = 0.02f, envR_ = 0.001f, gateSm_ = 0.06f, duckRel_ = 0.001f, duckAtt_ = 0.01f;
    float env_ = 0.0f, gate_ = 0.0f, duck_ = 0.0f, diceK_ = 1.0f;
    bool armed_ = true;
    int sinceTrig_ = 1 << 30, tGate_ = 1 << 30, closedRun_ = 0;
    float killScale_ = 1.0f;
    float crush_ = 0.0f, drift_ = 0.0f, leak_ = 0.0f, chatter_ = 0.0f, btilt_ = 0.0f, feedB_ = 0.0f;
    float crushHold_[2] = {}, chatOn_ = 1.0f;
    int crushCnt_ = 0, chatCnt_ = 0, chip_ = 0;
    int cacheMode_ = -1, curMode_ = kHall1;
    float cacheKey_ = -1.0f;
    uint32_t rngS_ = 2463534242u;
    bool first_ = true;
    Ramp engage_, lvl_, wetGn_, modeGain_;
};

}  // namespace gtz
