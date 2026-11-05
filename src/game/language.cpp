// The game's language, from the settings file (app::XboxLanguage) instead of always English.
//
// The USA disc carries every language the European one does: DATA/ is byte for byte the same on
// both (datasets.arc and quickdat.arc hold the English, French, German, Italian and Spanish text
// tables in UTF-16, movies/ has ea_games_sp.xmv and the rest), and only default.xbe differs.
//
// The USA image also keeps all the code that picks by language: the global at 0x36BF44 is read at
// 0x117E4, 0x14004, 0x453C0 (string tables), 0x45450 (the EA logo movie: 5 gives ea_games_sp) and
// 0x454E0, 0x12E024. What it lacks is the one place that sets it. The European image's start-up
// function stores GetGameLanguage() there (PAL 0x11962: mov [0x36D604], esi, esi from 0x118B0,
// which maps XGetLanguage's XC_LANGUAGE to the game's own numbering), where the USA image's twin
// stores zero (0x11911: mov [0x36BF44], ebx with ebx = 0).
//
// This hook runs after that store and writes what the European function would have returned. Zero
// stays zero for English, exactly as the USA image always had it; the European image's 1 for
// English is not copied, so an English run is the stock run.
#include <cstdint>

#include "app/app.h"
#include "core/log.h"
#include "cpu/x86_ops.h"
#include "kernel/kernel.h"

namespace {

constexpr uint32_t kGameLanguage = 0x36BF44;

// the European GetGameLanguage (PAL 0x118B0): XC_LANGUAGE in, the game's language out
uint32_t GameLanguage(uint32_t xc) {
    switch (xc) {
        case 3: return 3;  // XC_LANGUAGE_GERMAN
        case 4: return 2;  // XC_LANGUAGE_FRENCH
        case 5: return 5;  // XC_LANGUAGE_SPANISH
        case 6: return 4;  // XC_LANGUAGE_ITALIAN
        default: return 0; // English, and every language the disc has no text for
    }
}

}  // namespace

// [[hook]] at 0x11911, after: the start-up store of the game language
void UrbzSetLanguage(X86Context&, uint8_t*) {
    const uint32_t xc = app::XboxLanguage();
    const uint32_t lang = GameLanguage(xc);
    kernel::W32(kGameLanguage, lang);
    LOGR("language: console %u -> game %u (%s)", xc, lang, app::Get().language.c_str());
}
