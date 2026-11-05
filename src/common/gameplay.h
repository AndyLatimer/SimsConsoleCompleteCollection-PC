#pragma once

// Gameplay switches the host adds to the original rules, kept in settings.toml through kGame.options.
namespace gameplay {

// Game speed (the triggers) in a two-player game. The original turns it off there: the speed
// handler sub_142FF0 returns at 0x143028 when the game is two-player, before it reads either pad,
// although the code that follows already reads both players' triggers. On: either player's right
// trigger speeds time up and left trigger works as in one-player (src/game/twoplayer.cpp).
extern bool g_two_player_speed;

}  // namespace gameplay
