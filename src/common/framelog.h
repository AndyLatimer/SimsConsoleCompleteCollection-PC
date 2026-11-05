#pragma once

// URBZ_FRAMELOG=<file>: one CSV row per presented frame (framelog.cpp)
namespace framelog {
void Tick();  // once per present, from the UI hook
}
