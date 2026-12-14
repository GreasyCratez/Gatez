// Gatez.cpp - Gatez: a digital reverb with the 80s gated shapes (Room, Hall x2, Plate, Delay, Gate; Gate / Nonlin /
// Reverse / Duck) insert effect for standalone MPCs, modelled on the RV-2 Digital Reverb pedal.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/gate_engine.h (signal flow in its header), the parameter list in src/gate_params.h, the
// defaults / settings map / factory programs in src/gate_map.h (shared with the tests). This file feeds the engine and
// formats the values for the screen.
//
// Threads (the MoodRing 0.1.3 way): Gatez never calls the host, never writes its own parameters and starts no threads.
// prepare() / reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag and
// the engine is reset at the start of the next block, on the audio thread. The CHECK lamp is drawn by the skin
// straight from the Effect parameter.
//
// MIDI: effects get none on the MPC, and Gatez wants none.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "gate_engine.h"
#include "gate_map.h"
#include "gate_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace gzp;

class Gatez : public mpc::Plugin
{
public:
    Gatez() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        knob("level", "Level", kLevel);
        // the pedal face
        knob("e_level", "E.Level", kELevel);
        knob("pre_eq", "Pre EQ", kPreEq);
        knob("time", "Time", kTime);
        addParam(choiceParam("mode", "Mode", { "Room", "Hall 1", "Hall 2", "Plate", "Delay", "Gate" }, (int)kDef[kMode]));
        addParam(boolParam("effect", "Effect On", kDef[kEffect] >= 0.5f));
        // ours, on the deck
        addParam(choiceParam("shape", "Shape", { "Gate", "Nonlin", "Reverse", "Duck" }, (int)kDef[kShape]));
        knob("hold", "Hold", kHold);
        knob("thresh", "Threshold", kThresh);
        knob("snap", "Snap", kSnap);
        knob("pre_delay", "Pre-Delay", kPreDelay);
        knob("width", "Width", kWidth);
        knob("lo_cut", "Lo Cut", kLoCut);
        // BENT page: circuit bends on the reverb's board. Plugin-only; inert while Bend is down.
        knob("b_crush", "Crush", kBCrush);       // kapton over the DAC's low bits: the wet goes grainy
        knob("b_drift", "Drift", kBDrift);       // a pot on the clock: the delay lines wander
        knob("b_feed", "Feed", kBFeed);          // a bodge cap on the feedback: the loop grows and saturates
        knob("b_leak", "Leak", kBLeak);          // a resistor bridging the VCA: the gate never shuts, hiss leaks in
        knob("b_chatter", "Chatter", kBChatter); // a stuck bit on the gate counter: the gate chatters
        knob("b_tilt", "Tilt", kBTilt);          // a fat cap in the filter bank: the wet goes dark
        addParam(choiceParam("b_chip", "Chip", { "Stock", "Flip", "Dice" }, 0));   // the gate counter's firmware
        addParam(boolParam("b_bend", "Bend", false));                              // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Gatez: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(false); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        engine_.set(toSettings(v));

        const int n = ctx.numFrames;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        auto ms = [&](float x) {
            if (x >= 1000.0f) std::snprintf(buf, sizeof buf, "%.2f s", (double)x / 1000.0);
            else if (x >= 100.0f) std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(x));
            else std::snprintf(buf, sizeof buf, "%.1f ms", (double)x);
            return std::string(buf);
        };
        switch (index)
        {
            case kLevel:
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)gtz::levelDb(v)); out = buf; return true;
            case kELevel:
                out = iv <= 0 ? "Min" : (iv >= 127 ? "Max" : pct(v)); return true;
            case kPreEq:
            {
                const int t = (int)std::lround(gtz::tiltAmt(v) * 100.0f);
                if (t == 0) out = "Flat";
                else { std::snprintf(buf, sizeof buf, t < 0 ? "Dark %d" : "Bright %d", std::abs(t)); out = buf; }
                return true;
            }
            case kTime:
            {
                const int mode = (int)std::lround(param(kMode).toPlain(getNormalised(kMode)));
                if (mode == gtz::kGate) out = ms(gtz::gateMs(v));
                else if (mode == gtz::kDelay) out = ms(gtz::delayMs(v));
                else { const float rt = gtz::rtSeconds(mode, v); std::snprintf(buf, sizeof buf, "%.2f s", (double)rt); out = buf; }
                return true;
            }
            case kHold:
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(gtz::holdFrac(v) * 100.0f)); out = buf; return true;
            case kThresh:
                std::snprintf(buf, sizeof buf, "%d dB", (int)std::lround(gtz::threshDb(v))); out = buf; return true;
            case kSnap: out = ms(gtz::snapMs(v)); return true;
            case kPreDelay: out = ms(gtz::preDelayMs(v)); return true;
            case kWidth:
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(gtz::widthAmt(v) * 100.0f)); out = buf; return true;
            case kLoCut:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d Hz", (int)std::lround(gtz::loCutHz(v))); out = buf; return true;
            case kBCrush: case kBDrift: case kBFeed: case kBLeak: case kBChatter: case kBTilt:
                out = iv <= 0 ? "Off" : pct(v); return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Gatez";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('G', 'a', 't', 'z');   // == "uid" in plugin.json
        i.version = 1020;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    gtz::Engine engine_;
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Gatez)
