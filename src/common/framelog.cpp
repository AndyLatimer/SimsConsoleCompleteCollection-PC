// Per-frame timing for benchmarks: URBZ_FRAMELOG=<file> writes one CSV row per presented frame,
// the time since the run started and the time since the previous frame, both in milliseconds.
//
// XBE_PERF's per-second averages cannot give a 1% low or a 99th percentile; this can. It is called
// from the UI hook, which the renderer runs once per present (gpu/d3d12.cpp, gpu/vulkan.cpp), and
// it only reads the clock: without the variable it does nothing at all.
#include "common/framelog.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>

namespace framelog {

namespace {
using Clock = std::chrono::steady_clock;
FILE* g_file = nullptr;
bool g_checked = false;
Clock::time_point g_start, g_last;
unsigned g_rows = 0;
}  // namespace

void Tick() {
    if (!g_checked) {
        g_checked = true;
        const char* path = std::getenv("URBZ_FRAMELOG");
        if (!path || !*path) return;
        g_file = std::fopen(path, "w");
        if (!g_file) return;
        std::fputs("t_ms,frame_ms\n", g_file);
        g_start = g_last = Clock::now();
        return;
    }
    if (!g_file) return;
    const Clock::time_point now = Clock::now();
    const double t = std::chrono::duration<double, std::milli>(now - g_start).count();
    const double dt = std::chrono::duration<double, std::milli>(now - g_last).count();
    g_last = now;
    std::fprintf(g_file, "%.3f,%.3f\n", t, dt);
    if (++g_rows % 240 == 0) std::fflush(g_file);
}

}  // namespace framelog
