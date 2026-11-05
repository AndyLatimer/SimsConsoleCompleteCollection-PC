// Game speed in a two-player game (common/gameplay.h).
//
// sub_00142FF0 is the per-frame game-speed handler (called from 0x142B2D). Its entry:
//
//   00143000  mov eax, [0x35AB54]          the game-mode object, built on first use
//   00143024  cmp dword ptr [eax+8], 1     two-player? (the same test sub_00045E40 makes)
//   00143028  je  0x14324E                 yes: return, the triggers are never read
//   0014302E  mov al, [0x35A76D]           the rest of the checks, then both pads
//
// Past that exit the handler already reads player one's triggers from [edi+0xF0] and, when
// sub_00045E40 says the game is two-player, player two's from [edi+0xF4] (bits 4 and 8 of
// [edi+0xED]), and either right trigger toggles or holds fast forward - code the exit makes dead.
// The hook below jumps over the exit when the setting is on, so two players get exactly the speed
// control the game wrote for them.
#include "common/gameplay.h"
#include "core/log.h"
#include "cpu/x86_ops.h"

// [[hook]] at 0x143024, before: true jumps to 0x14302E, past the two-player return
bool UrbzTwoPlayerSpeed(X86Context&, uint8_t*) {
    if (!gameplay::g_two_player_speed) return false;
    LOG_FIRST(1, "two-player: game speed enabled past the original two-player exit");
    return true;
}
