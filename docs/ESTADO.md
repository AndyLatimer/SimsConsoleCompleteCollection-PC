# Los Sims 2 (PSP) — port nativo: estado

Copia de trabajo de [tokenbroker/sims2-psp-recomp](https://github.com/tokenbroker/sims2-psp-recomp)
(MIT, remoto `upstream`, base v0.4.9 `3c74497`). Rama propia: `definitive-es`.
Objetivo: edición europea ULES-00211 en castellano, DualSense y entrada
"Los Sims 2 (PSP)" en The Sims Console Complete Collection.

## Arquitectura (heredada, verificada en código)

- Recompilación estática Allegrex → C++ con PSPRecomp; host propio (HLE de kernel,
  GE → D3D11/Vulkan, audio SDL3, FFmpeg para PMF/Atrac, ImGui F1). Sin intérprete
  ni PPSSPP en tiempo de ejecución.
- La ISO del usuario se valida (identity.json: SHA-256 del BOOT.BIN EU
  `0823aadf…`); el código generado y el exe NO se versionan (`out/`, `.gitignore`).
- Idiomas EU: PSP system param (1 EN, 2 FR, 3 ES, 4 DE, 5 IT), textos originales
  del disco. Ajustes EU en `%LOCALAPPDATA%/Sims2PSPRecomp/settings-europe.ini`.
- Timing: el motor usa periodo nativo 0,016683 s (59,94 Hz). "Native" = 60 Hz de
  simulación si el PC lo sostiene; 120/240 Hz experimentales con hook de timestep.

## Entorno de compilación (este PC)

- MSVC Build Tools 2022 14.44 + SDK 10.0.26100 (vswhere no lo lista; usar
  `VsDevCmd.bat`). CMake del propio Build Tools. venv: `.venv` (Python 3.12).
- `out/build_core.bat` → framework (3/3 tests OK).
- `out/build_hosttests.bat` → tests de host EU/D3D11 sin disco (`out/ht-eu`).
  `HT_EXTRA=--clean-first` para recompilar limpio. Logs en `out/logs/`.
- Juego completo: `.venv\Scripts\python.exe build.py <ISO> [--graphics D3D11|VULKAN|BOTH]`
  → `out/sims2-from-iso/install`. **Pendiente: falta la ISO** (el usuario dirá dónde está).

## Hecho en `definitive-es`

1. DualSense / mando moderno (commit bb294ed):
   - L2/R2 (punto de pulsación ajustable) y clic del panel táctil asignables;
     asignación secundaria por acción (`padalt_N`).
   - Perfil Moderno por defecto (stick derecho = cámara, L2/R2 = L1/R1, panel = Select);
     botón "Classic PSP".
   - Etiquetas automáticas (PlayStation con DualSense/DS4), barra de luz verde plumbob,
     pulso de vibración al conectar (opcionales). Hotplug ya existía.
   - Steam Input: varios mandos se fusionan por OR → sin dobles pulsaciones.
2. EU arranca en castellano por defecto (USA sigue en inglés).
3. Menú F1 en castellano (commit 9d9a348): `tools/i18n/f1_es.py` (tabla) +
   `gen_f1_i18n.py` (envuelve literales en `tr()`, genera `settings_i18n.hpp`;
   idempotente). Fuente Segoe UI en Windows. Al añadir texto al F1: añadir la
   traducción a la tabla y volver a ejecutar el generador.
4. `sims2.exe` sin argumentos (commit 8defff7): usa `game/PSP_GAME/SYSDIR/BOOT.BIN`
   y la ISO de `game/disc.path` o el primer `.iso` de `game/` o de la carpeta del exe.
   Compila; sin probar hasta tener la ISO.
5. Tests de host: 52/52 OK (EU, D3D11), incluidos los nuevos de mando y traducción.

Ojo: la herramienta Bash se come las barras invertidas en heredocs; escribir los
scripts con backslashes con Write, no con `cat <<EOF`.

## Pendiente (orden)

1. ISO ULES-00211 → `build.py` (D3D11 primero), arranque, vídeos, castellano.
2. Medir 60 FPS reales con F2 en Native; comprobar reloj de juego/animaciones.
3. Prueba con DualSense real (USB y BT) — necesita al usuario.
4. Integración en el launcher Godot (`TheSimsConsoleCompleteCollection/Launcher`):
   manifiesto nuevo `sims2psp.json`, sin tocar los otros cinco juegos.
5. Pack de texturas HD: estudiar el formato de Grip-hearttin (no redistribuir).
6. Matriz de pruebas de campaña (ver `docs/PRUEBAS.md` cuando exista).

## Reglas

- No tocar los ports hermanos (Syphon, Coded Arms, Sims 1/BO/Urbz/Sims2 consola, Náufragos).
- Nada propietario en commits: ISO, BOOT.BIN, código generado, partidas.
