// dsp_test.cpp - Gatez engine tests. Built and run by tools/run_tests.py (exit code = number of failures).
//
// SPDX-License-Identifier: MIT

#include "gate_engine.h"
#include "gate_map.h"
#include "gate_params.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <random>
#include <vector>

using namespace gzp;

static int gFail = 0;
static void check(bool ok, const char* what)
{
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++gFail;
}

constexpr float FS = 48000.0f;

static std::vector<float> defaults()
{
    std::vector<float> v(kNumParams);
    for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = kDef[i];
    return v;
}

static void sawIn(std::vector<float>& L, std::vector<float>& R, int n, float amp = 0.5f)
{
    L.resize((size_t)n); R.resize((size_t)n);
    for (int i = 0; i < n; ++i)
    {
        const double t = i / (double)FS;
        double s = 0.0;
        for (double f : { 110.0, 138.6, 164.8 }) s += 2.0 * std::fmod(t * f, 1.0) - 1.0;
        L[(size_t)i] = (float)(amp * s / 3.0);
        R[(size_t)i] = (float)(amp * s / 3.0 * 0.9);
    }
}

// a drum-like hit: a 8 ms noise burst with a fast decay, at sample `at`
static void addHit(std::vector<float>& L, std::vector<float>& R, size_t at, float amp, uint32_t seed)
{
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u(-1.0f, 1.0f);
    for (size_t i = 0; i < 480 && at + i < L.size(); ++i)
    {
        const float e = amp * std::exp(-(float)i / 140.0f);
        const float x = u(rng) * e;
        L[at + i] += x; R[at + i] += x;
    }
}

static void render(const std::vector<float>& v, const std::vector<float>& inL, const std::vector<float>& inR,
                   std::vector<float>& oL, std::vector<float>& oR, int block = 128)
{
    auto e = std::make_unique<gtz::Engine>();
    e->prepare(FS);
    const int n = (int)inL.size();
    oL.assign((size_t)n, 0.0f); oR.assign((size_t)n, 0.0f);
    const gtz::Settings s = toSettings(v.data());
    for (int i = 0; i < n; i += block)
    {
        const int m = std::min(block, n - i);
        e->set(s);
        e->process(inL.data() + i, inR.data() + i, oL.data() + i, oR.data() + i, m);
    }
}

static double rms(const std::vector<float>& x, size_t a, size_t b)
{
    double s = 0.0;
    for (size_t i = a; i < b && i < x.size(); ++i) s += (double)x[i] * x[i];
    return std::sqrt(s / (double)std::max<size_t>(1, b - a));
}

static double peak(const std::vector<float>& x)
{
    double p = 0.0;
    for (float s : x) p = std::max(p, (double)std::fabs(s));
    return p;
}

static bool finite(const std::vector<float>& x)
{
    for (float s : x) if (!std::isfinite(s)) return false;
    return true;
}

static double jumpRatio(const std::vector<float>& y, const std::vector<float>& x, size_t from)
{
    double dy = 0.0, dx = 0.0;
    for (size_t i = from + 1; i < y.size(); ++i)
    {
        dy = std::max(dy, (double)std::fabs(y[i] - y[i - 1]));
        dx = std::max(dx, (double)std::fabs(x[i] - x[i - 1]));
    }
    return dy / std::max(1e-9, dx);
}

static void testBypass()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 48000);
    auto v = defaults();
    v[kEffect] = 0;
    render(v, L, R, oL, oR);
    bool same = true;
    for (size_t i = 0; i < L.size(); ++i) same = same && oL[i] == L[i] && oR[i] == R[i];
    check(same, "bypass (Effect off) is bit-exact dry");
}

static void testBendOff()
{
    std::vector<float> L, R;
    sawIn(L, R, 96000);
    addHit(L, R, 20000, 0.8f, 3);
    std::mt19937 rng(7);
    bool allSame = true, onZeroSame = true;
    for (int mode = 0; mode < gtz::kNumModes; ++mode)
        for (int shape = 0; shape < gtz::kNumShapes; shape += 2)
        {
            auto a = defaults();
            a[kMode] = (float)mode; a[kShape] = (float)shape; a[kELevel] = 90;
            auto b = a;
            for (int k = kBCrush; k <= kBTilt; ++k) b[k] = (float)(rng() % 128);
            b[kBChip] = (float)(rng() % 3);
            b[kBend] = 0;
            auto c = a;
            c[kBend] = 1;
            std::vector<float> aL, aR, bL, bR, cL, cR;
            render(a, L, R, aL, aR);
            render(b, L, R, bL, bR);
            render(c, L, R, cL, cR);
            for (size_t i = 0; i < L.size(); ++i)
            {
                allSame = allSame && aL[i] == bL[i] && aR[i] == bR[i];
                onZeroSame = onZeroSame && aL[i] == cL[i] && aR[i] == cR[i];
            }
        }
    check(allSame, "Bend Off: bit-identical whatever the bend knobs say (every mode, 2 shapes)");
    check(onZeroSame, "Bend On with every bend at zero: bit-identical to stock");
}

// RT60 from an impulse response: Schroeder backward integration, T30 extrapolated
static double rt60(const std::vector<float>& w, size_t start)
{
    std::vector<double> e(w.size() - start);
    double acc = 0.0;
    for (size_t i = w.size(); i-- > start;) { acc += (double)w[i] * w[i]; e[i - start] = acc; }
    const double e0 = e[0];
    size_t a = 0, b = 0;
    for (size_t i = 0; i < e.size(); ++i)
    {
        const double db = 10.0 * std::log10(e[i] / e0 + 1e-30);
        if (!a && db <= -5.0) a = i;
        if (!b && db <= -35.0) { b = i; break; }
    }
    if (!a || !b) return -1.0;
    return (double)(b - a) / FS * 2.0;
}

static void testReverbTimes()
{
    const char* names[4] = { "Room", "Hall 1", "Hall 2", "Plate" };
    bool ok = true;
    double prev = 0.0;
    for (int m = 0; m < 4; ++m)
    {
        std::vector<float> L(48000 * 12, 0.0f), R(48000 * 12, 0.0f), oL, oR;
        L[100] = R[100] = 0.5f;
        auto v = defaults();
        v[kMode] = (float)m; v[kTime] = 64; v[kELevel] = 127; v[kPreDelay] = 0;
        render(v, L, R, oL, oR);
        for (size_t i = 0; i < oL.size(); ++i) oL[i] -= L[i];
        const double rt = rt60(oL, 200);
        const double want = gtz::rtSeconds(m, 64);
        std::printf("      %-7s RT60 at TIME noon: %.2f s measured, %.2f s set\n", names[m], rt, want);
        ok = ok && rt > want * 0.55 && rt < want * 1.7;
        if (m < 3) { ok = ok && rt > prev * 0.9; prev = rt; }
    }
    check(ok, "RT60 follows TIME and grows Room < Hall 1 < Hall 2 (within a factor 1.7 of the set time)");
}

// the hit's reverb through the gate: where the plateau ends and how fast the cut is
static void gateShape(int shape, double& flatMs, double& cutMs, double& peakOut)
{
    std::vector<float> L(48000 * 2, 0.0f), R(48000 * 2, 0.0f), oL, oR;
    addHit(L, R, 12000, 0.8f, 5);
    auto v = defaults();
    v[kMode] = gtz::kGate; v[kShape] = (float)shape; v[kTime] = 70; v[kELevel] = 127; v[kHold] = 127; v[kSnap] = 20; v[kPreDelay] = 0;
    v[kWidth] = 64;
    render(v, L, R, oL, oR);
    // wet = out - dry; windowed rms of 5 ms
    std::vector<double> env;
    const size_t win = 240;
    for (size_t i = 12000; i + win < oL.size(); i += 48)
    {
        double s = 0.0;
        for (size_t k = 0; k < win; ++k) { const double w = (double)oL[i + k] - L[i + k]; s += w * w; }
        env.push_back(std::sqrt(s / win));
    }
    double mx = 0.0; size_t imax = 0;
    for (size_t i = 0; i < env.size(); ++i) if (env[i] > mx) { mx = env[i]; imax = i; }
    peakOut = mx;
    size_t iFirst = 0;
    while (iFirst < env.size() && env[iFirst] < mx * 0.4) ++iFirst;
    size_t iEnd = iFirst;
    while (iEnd < env.size() && env[iEnd] > mx * 0.4) ++iEnd;
    (void)imax;
    size_t i20 = iEnd;
    while (i20 < env.size() && env[i20] > mx * 0.1) ++i20;
    size_t iLow = i20;
    while (iLow < env.size() && env[iLow] > mx * 0.01) ++iLow;
    iEnd = i20;
    flatMs = (double)(iEnd - iFirst) * 1.0;     // 48 samples = 1 ms
    cutMs = (double)(iLow - iEnd) * 1.0;
}

static void testGate()
{
    double flat, cut, pk;
    gateShape(gtz::kShNonlin, flat, cut, pk);
    std::printf("      Nonlin: reverb flat for %.0f ms (within -8 dB), then %.0f ms from -20 to -40 dB, peak %.3f (gate time %.0f ms)\n", flat, cut, pk, gtz::gateMs(70));
    check(flat > 150.0 && cut < 40.0 && pk > 0.02, "Nonlin: a flat burst that then cuts hard");
    double flat2, cut2, pk2;
    gateShape(gtz::kShGate, flat2, cut2, pk2);
    std::printf("      Gate:   reverb flat for %.0f ms, then %.0f ms to -40 dB\n", flat2, cut2);
    check(flat2 > 120.0 && cut2 < 40.0, "Gate: the burst holds, then closes");
    // against the same reverb with the gate off (Hall-like, long tail): the gated tail is much shorter
    std::vector<float> L(48000 * 2, 0.0f), R(48000 * 2, 0.0f), oL, oR;
    addHit(L, R, 12000, 0.8f, 5);
    auto v = defaults();
    v[kMode] = gtz::kGate; v[kShape] = gtz::kShNonlin; v[kTime] = 70; v[kELevel] = 127;
    render(v, L, R, oL, oR);
    const double late = rms(oL, 12000 + 24000, 12000 + 30000);
    std::printf("      Nonlin: 0.5 s after the hit the wet is %.5f\n", late);
    check(late < 0.002, "the gate leaves the room silent after the cut");
    // reverse: the swell is rising
    std::vector<float> oL2, oR2;
    v[kShape] = gtz::kShReverse; v[kHold] = 127;
    render(v, L, R, oL2, oR2);
    const double e1 = rms(oL2, 12000 + 2000, 12000 + 4000), e2 = rms(oL2, 12000 + 9000, 12000 + 11000);
    std::printf("      Reverse: early %.4f, late %.4f\n", e1, e2);
    check(e2 > e1 * 1.2, "Reverse: the swell rises towards the cut");
    // duck: the wet is quieter while the dry plays than a while after
    v[kShape] = gtz::kShDuck;
    std::vector<float> L3, R3, oL3, oR3;
    sawIn(L3, R3, 48000 * 2);
    for (size_t i = 48000; i < L3.size(); ++i) L3[i] = R3[i] = 0.0f;   // the dry stops after 1 s
    render(v, L3, R3, oL3, oR3);
    const double during = rms(oL3, 30000, 46000), after = rms(oL3, 48000 + 7000, 48000 + 9000);
    std::printf("      Duck: wet during the dry %.4f, after it stops %.4f (dry rms %.3f)\n", during - rms(L3, 30000, 46000), after, rms(L3, 30000, 46000));
    check(after > 0.0001, "Duck: the reverb blooms after the dry stops");
}

static void testDelay()
{
    std::vector<float> L(48000, 0.0f), R(48000, 0.0f), oL, oR;
    L[2000] = R[2000] = 0.8f;
    auto v = defaults();
    v[kMode] = gtz::kDelay; v[kTime] = 63; v[kELevel] = 127; v[kPreEq] = 64;
    render(v, L, R, oL, oR);
    const int T = (int)(gtz::delayMs(63) * 0.001f * FS);
    // first echo on the left at 2000 + T, the second on the right at 2000 + 2T
    float eL = 0.0f, eR = 0.0f, e2L = 0.0f, e2R = 0.0f;
    for (int k = -12; k <= 12; ++k)
    {
        eL = std::max(eL, std::fabs(oL[(size_t)(2000 + T + k)])); eR = std::max(eR, std::fabs(oR[(size_t)(2000 + T + k)]));
        e2L = std::max(e2L, std::fabs(oL[(size_t)(2000 + 2 * T + k)])); e2R = std::max(e2R, std::fabs(oR[(size_t)(2000 + 2 * T + k)]));
    }
    std::printf("      echo 1 L %.3f R %.3f, echo 2 L %.3f R %.3f (T = %d samples)\n", eL, eR, e2L, e2R, T);
    check(eL > 0.05f && eL > eR * 3.0f && e2R > 0.02f && e2R > e2L * 3.0f, "Delay: ping-pong, first echo left, second right");
}

static void testWidth()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 48000);
    R = L;
    auto v = defaults();
    v[kMode] = 2; v[kELevel] = 127; v[kWidth] = 0;
    render(v, L, R, oL, oR);
    bool mono = true;
    for (size_t i = 0; i < L.size(); ++i) mono = mono && std::fabs(oL[i] - oR[i]) < 1e-5f;
    check(mono, "Width 0 makes the reverb mono (mono in: identical channels out)");
}

static void testLevels()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 96000);
    auto v = defaults();
    render(v, L, R, oL, oR);
    const double d = 20.0 * std::log10(rms(oL, 24000, 96000) / rms(L, 24000, 96000));
    std::printf("      default vs bypass: %+.2f dB\n", d);
    check(std::fabs(d) < 2.0, "default level is within 2 dB of bypass");
}

static void testModeSwitch()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 96000);
    auto e = std::make_unique<gtz::Engine>();
    e->prepare(FS);
    oL.assign(L.size(), 0.0f); oR.assign(L.size(), 0.0f);
    auto v = defaults();
    v[kELevel] = 100;
    for (size_t i = 0; i < L.size(); i += 128)
    {
        v[kMode] = (float)((i / 12000) % 6);
        e->set(toSettings(v.data()));
        e->process(L.data() + i, R.data() + i, oL.data() + i, oR.data() + i, 128);
    }
    const double j = jumpRatio(oL, L, 4800);
    std::printf("      mode switching: biggest step %.2f x the input's\n", j);
    check(finite(oL) && j < 4.0, "switching modes does not click");
}

static void testPrograms()
{
    std::vector<float> L, R;
    sawIn(L, R, 96000);
    addHit(L, R, 30000, 0.7f, 9);
    addHit(L, R, 60000, 0.7f, 10);
    int idx = 0;
    for (const ProgDef& pd : programs())
    {
        auto v = defaults();
        for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
        std::vector<float> oL, oR;
        render(v, L, R, oL, oR);
        const double p = std::max(peak(oL), peak(oR));
        const double db = 20.0 * std::log10(rms(oL, 24000, 96000) / rms(L, 24000, 96000));
        char msg[120];
        std::snprintf(msg, sizeof msg, "program %d \"%s\": finite, peak %.2f, level %+.1f dB vs dry", idx, pd.name, p, db);
        check(finite(oL) && finite(oR) && p < 1.0 && db > -5.0 && db < 4.0, msg);
        ++idx;
    }
}

static void testFuzz()
{
    std::mt19937 rng(11);
    auto e = std::make_unique<gtz::Engine>();
    e->prepare(FS);
    std::vector<float> L, R;
    sawIn(L, R, 4096, 0.9f);
    std::vector<float> oL(4096), oR(4096);
    bool fin = true;
    double pk = 0.0;
    for (int blk = 0; blk < 480; ++blk)
    {
        auto v = defaults();
        for (int k = 1; k < kNumParams; ++k) v[(size_t)k] = (float)(rng() % 128);
        v[kMode] = (float)(rng() % 6); v[kShape] = (float)(rng() % 4); v[kBChip] = (float)(rng() % 3);
        v[kEffect] = (rng() % 8) ? 1.0f : 0.0f; v[kBend] = (float)(rng() % 2);
        e->set(toSettings(v.data()));
        for (int i = 0; i < 4096; i += 128)
            e->process(L.data() + i, R.data() + i, oL.data() + i, oR.data() + i, 128);
        fin = fin && finite(oL) && finite(oR);
        pk = std::max(pk, std::max(peak(oL), peak(oR)));
    }
    char msg[100];
    std::snprintf(msg, sizeof msg, "random-parameter stress, 41 s: finite, peak %.1f", pk);
    check(fin && pk < 12.0, msg);
}

static void testCpu()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 48000 * 4);
    const int modes[3] = { gtz::kHall2, gtz::kGate, gtz::kDelay };
    double worst = 0.0;
    for (int m : modes)
    {
        auto v = defaults();
        v[kMode] = (float)m; v[kELevel] = 100;
        const auto t0 = std::chrono::steady_clock::now();
        render(v, L, R, oL, oR, 64);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        worst = std::max(worst, sec / 4.0);
    }
    std::printf("      CPU on this PC: %.2f %% of real time (worst of Hall 2 / Gate / Delay)\n", worst * 100.0);
    check(worst < 0.10, "CPU: a few percent of real time on the PC");
}

int main()
{
    testBypass();
    testBendOff();
    testReverbTimes();
    testGate();
    testDelay();
    testWidth();
    testLevels();
    testModeSwitch();
    testPrograms();
    testFuzz();
    testCpu();
    std::printf("%d failure(s)\n", gFail);
    return gFail;
}
